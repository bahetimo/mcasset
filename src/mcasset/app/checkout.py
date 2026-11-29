"""`checkout` 用例：一条固定顺序的流水线。

判定顺序「配置 → 版本 → 实例 → 目录 → 索引 → 清单 → 范围 → 计划 → 空间 → 执行」
是契约要求：目录冲突必须排在清单生成之前，否则会白算几秒才报错；范围参数的
报错排在清单之后，与「先算出能检出什么，再判断参数」一致。
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field

from .. import clock, manifest, materialize, paths, settings, workspace
from .. import repo as repo_mod
from ..errors import EXIT_INDEX_MISSING, EXIT_USAGE, McassetError
from ..repo import RepoScan
from . import Aborted, Event, info, steps, warn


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


def run(request: Request) -> Result:
    """跑完整条流水线；中途失败时把已产生的事件一并带出。"""
    events: list[Event] = []
    try:
        return _run(request, events)
    except McassetError as err:
        if events:
            raise Aborted(events, err) from err
        raise


def _run(request: Request, events: list[Event]) -> Result:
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
    cached = _obtain_manifest(
        request, events, version, index, instance, jar_abs, cfg.repo, jar_size, jar_mtime_ns
    )

    only = _scope_arg(request.only, "--only")
    exclude = _scope_arg(request.exclude, "--exclude")
    scope = manifest.Scope(only, exclude)
    target = scope.select(cached.files)
    for pattern in scope.unmatched(cached.files):
        events.append(warn(f'范围 "{pattern}" 未匹配任何文件。'))

    plan = workspace.plan(target, state, root, force=request.force)
    materialize.check_space(plan, root)

    covered = 0
    if request.adopt and state is None:
        covered = sum(1 for write in plan.writes if paths.is_file(paths.join(root, write.path)))

    if not request.dry_run:
        _apply(plan, state, root, cfg.repo, jar_abs, version, index)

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
) -> None:
    """写入 → 删除 → 状态，状态最后写；中断后重跑按差异补齐。"""
    materialize.touch_marker(root)
    stats = materialize.apply(plan, repo_root, jar_abs, root)
    fresh = workspace.next_state(
        state,
        plan,
        stats,
        repo=repo_root,
        version=version,
        index=index,
        checked_out_at=clock.now_iso(),
    )
    if workspace.differs(state, fresh):
        workspace.save_state(root, fresh)


def _scope_arg(values: list[str], flag: str) -> list[str]:
    """解析范围参数。

    只认英文逗号：cmd 与 PowerShell 会把英文逗号当参数分隔符，全角逗号虽然能
    原样到达，却不会被切分——静默变成一个匹配不到任何文件的前缀，反而更危险。
    """
    parsed: list[str] = []
    for text in values:
        if "，" in text or "、" in text:
            raise McassetError(
                EXIT_USAGE,
                f'{flag} 的取值含全角逗号或顿号："{text}"。',
                f"请改用英文逗号（{flag} textures,lang），"
                f"或重复给出（{flag} textures {flag} lang）。",
            )
        items = manifest.parse_scope(text)
        if not items:
            raise McassetError(
                EXIT_USAGE,
                f"{flag} 的取值为空。",
                "请给出范围前缀，如 textures 或 textures,sounds。",
            )
        for item in items:
            if item not in parsed:
                parsed.append(item)
    return parsed


def _obtain_manifest(
    request: Request,
    events: list[Event],
    version: str,
    index: str,
    instance: str,
    jar_abs: str,
    repo_root: str,
    jar_size: int,
    jar_mtime_ns: int,
) -> manifest.Manifest:
    path = manifest.cache_path(version)
    exists = paths.is_file(path)
    cached = manifest.load(path) if exists and not request.rebuild else None

    if cached is not None and not manifest.is_stale(
        cached, version, index, instance, jar_size, jar_mtime_ns
    ):
        events.append(
            info(f"复用清单：{version}（索引 {index}，来源 {instance}，{len(cached.files)} 条）")
        )
        return cached

    label = f"{version}（索引 {index}，来源 {instance}）"
    events.append(info(f"清单已过期，正在重建：{label}" if exists else f"正在生成清单：{label}"))
    built, warnings = manifest.build(repo_root, version, index, instance, jar_abs)
    events.extend(warn(item) for item in warnings)
    if not request.dry_run:
        manifest.save(path, built)
    return built
