"""`checkout` 用例：一条固定顺序的流水线。

判定顺序「配置 → 版本 → 实例 → 目录 → 索引 → 清单 → 范围 → 计划 → 空间 → 执行」
是契约要求：目录冲突必须排在清单生成之前，否则会白算几秒才报错；范围参数的
报错排在清单之后，与「先算出能检出什么，再判断参数」一致。
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field

from .. import clock, manifest, materialize, paths, pathsafety, progress, settings, workspace
from .. import repo as repo_mod
from ..errors import EXIT_CORRUPT, EXIT_INDEX_MISSING, EXIT_PARTIAL, McassetError
from ..repo import RepoScan
from . import Aborted, Event, steps, warn
from .source import obtain_manifest, parse_scope_arg


@dataclass
class Request:
    version: str
    instance: str | None = None
    only: list[str] = field(default_factory=list)
    exclude: list[str] = field(default_factory=list)
    force: bool = False
    adopt: bool = False
    dry_run: bool = False
    rebuild: bool = False
    show_all: bool = False


@dataclass
class Result:
    state: workspace.State | None
    version: str
    index: str
    scan: RepoScan
    scope: manifest.Scope
    target: dict[str, manifest.Entry]
    plan: workspace.Plan
    covered: int
    dry_run: bool
    show_all: bool
    elapsed: float
    events: list[Event] = field(default_factory=list)


def run(request: Request, *, on_progress: progress.ProgressCallback | None = None) -> Result:
    """跑完整条流水线；中途失败时把已产生的事件一并带出。"""
    events: list[Event] = []
    try:
        return _run(request, events, on_progress)
    except McassetError as err:
        if events:
            raise Aborted(events, err) from err
        raise


def _run(
    request: Request,
    events: list[Event],
    on_progress: progress.ProgressCallback | None,
) -> Result:
    started = time.perf_counter()
    cfg = settings.load_config()
    scan = repo_mod.load_scan()
    root = paths.normalize(os.getcwd())

    version = steps.resolve_version(request.version, request.show_all, scan)
    record = scan.versions[version]
    instance = steps.pick_instance(request.instance, version, record)
    # 默认实例走扫描记录的真实路径；--instance 指定其他实例时按命名约定拼接
    jar_rel = (
        record.jar_path if instance == record.selected else repo_mod.instance_jar_rel(instance)
    )
    jar_abs = paths.join(cfg.repo, jar_rel)

    state = workspace.load_state(root)
    if state is not None:
        bad = workspace.invalid_paths(state.files)
        if bad:
            raise McassetError(
                EXIT_CORRUPT,
                f"状态记录的路径 {bad[0]} 不在工作区内。",
                "状态文件可能已损坏；本次未写入任何文件。"
                "删除 .mcasset/ 后重新检出（必要时加 --adopt）。",
            )
    steps.guard_dir(request.adopt, workspace.classify(root, cfg.repo, state), state, root)

    index, tried = repo_mod.resolve_index_of(cfg.repo, jar_rel)
    if index is None:
        raise McassetError(
            EXIT_INDEX_MISSING,
            f"版本 {version} 找不到资源索引，已尝试 {'、'.join(tried) or '（无候选）'}。",
            "请确认仓库完整，或在启动器中启动一次游戏补全索引。",
        )
    steps.note_index_drift(events, record, version, index)

    jar_size, jar_mtime_ns = paths.stat_ns(jar_abs) or (0, 0)
    cached = obtain_manifest(
        events,
        version=version,
        index=index,
        instance=instance,
        jar_abs=jar_abs,
        repo_root=cfg.repo,
        jar_size=jar_size,
        jar_mtime_ns=jar_mtime_ns,
        rebuild=request.rebuild,
        dry_run=request.dry_run,
    )

    only = parse_scope_arg(request.only, "--only")
    exclude = parse_scope_arg(request.exclude, "--exclude")
    scope = manifest.Scope(only, exclude)
    stored_scope = workspace.ScopeSpec(tuple(only), tuple(exclude))
    target = scope.select(cached.files)
    bad = pathsafety.unsafe_manifest_paths(target)
    if bad:
        raise McassetError(
            EXIT_PARTIAL,
            f"清单中的路径不合法：{bad[0]}。",
            "该路径可能逃出工作区；请加 --rebuild 重新生成清单，或删除该清单文件后重试。"
            "若仍出现，请检查仓库的索引或 jar 是否被篡改。",
        )
    for pattern in scope.unmatched(cached.files):
        events.append(warn(f'范围 "{pattern}" 未匹配任何文件。'))

    plan = workspace.plan(target, state, root, force=request.force)
    materialize.check_containment(plan, root)
    materialize.check_space(plan, root)

    covered = 0
    if request.adopt and state is None:
        covered = sum(1 for write in plan.writes if paths.is_file(paths.join(root, write.path)))

    legacy_sweep = _needs_legacy_sweep(state, request.adopt, root)
    if not request.dry_run:
        _apply(
            plan,
            state,
            root,
            cfg.repo,
            jar_abs,
            version,
            index,
            stored_scope,
            legacy_sweep,
            on_progress,
        )

    return Result(
        state=state,
        version=version,
        index=index,
        scan=scan,
        scope=scope,
        target=target,
        plan=plan,
        covered=covered,
        dry_run=request.dry_run,
        show_all=request.show_all,
        elapsed=time.perf_counter() - started,
        events=events,
    )


def _apply(
    plan: workspace.Plan,
    state: workspace.State | None,
    root: str,
    repo_root: str,
    jar_abs: str,
    version: str,
    index: str,
    stored_scope: workspace.ScopeSpec,
    legacy_sweep: bool,
    on_progress: progress.ProgressCallback | None,
) -> None:
    """写入 → 删除 → 删空目录 → 状态，状态最后写；中断后重跑按差异补齐。"""
    materialize.touch_marker(root)
    stats = materialize.apply(plan, repo_root, jar_abs, root, on_progress=on_progress)
    if legacy_sweep:
        workspace.prune.sweep_legacy(root)
    fresh = workspace.next_state(
        state,
        plan,
        stats,
        repo=repo_root,
        version=version,
        index=index,
        checked_out_at=clock.now_iso(),
        scope=stored_scope,
    )
    if workspace.differs(state, fresh):
        workspace.save_state(root, fresh)


def _needs_legacy_sweep(state: workspace.State | None, adopt: bool, root: str) -> bool:
    """判定是否执行一次性遗留扫描：旧状态缺标记、中断残留或接管非空目录。"""
    if state is not None:
        return not state.empty_dirs_pruned
    if paths.is_dir(paths.join(root, workspace.STATE_DIR)):
        return True
    return adopt and workspace.content_count(root) > 0
