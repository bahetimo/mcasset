"""`diff` 用例：两版本比较与工作区比较。

两版本模式只读两份清单；工作区模式读状态、扫描磁盘，再与目标清单比较。
两条路径共用版本 / 实例 / 索引 / 清单解析和范围参数处理。差异不是错误，
命令完成即退出 0。
"""

from __future__ import annotations

import os
import time
from dataclasses import replace

from .. import manifest, paths, settings, workspace
from .. import repo as repo_mod
from ..errors import EXIT_INDEX_MISSING, EXIT_USAGE, McassetError
from ..workspace import compare as workspace_compare
from ..workspace import ranges
from . import Aborted, Event, steps, warn
from .diff_hints import rename_hints
from .diff_model import DiffResult, Request
from .source import obtain_manifest, parse_scope_arg


def run(request: Request) -> DiffResult:
    """跑完整条流水线；中途失败时把已产生的事件一并带出。"""
    events: list[Event] = []
    try:
        return _run(request, events)
    except McassetError as err:
        if events:
            raise Aborted(events, err) from err
        raise


def _run(request: Request, events: list[Event]) -> DiffResult:
    started = time.perf_counter()
    _validate(request)
    cfg = settings.load_config()
    root = paths.normalize(os.getcwd())
    if request.version_b is not None:
        result = _versions(request, cfg.repo, events)
    else:
        result = _workspace(request, cfg.repo, root, events)
    result.elapsed = time.perf_counter() - started
    result.events = events
    return result


def _validate(request: Request) -> None:
    if request.version_b is not None:
        if request.instance is not None:
            raise McassetError(
                EXIT_USAGE,
                "比较两个版本时不接受 --instance。",
                "请改用 --instance-a / --instance-b 分别指定 A、B 的实例。",
            )
        return
    if request.instance_a is not None or request.instance_b is not None:
        raise McassetError(
            EXIT_USAGE,
            "比较工作区时只接受 --instance。",
            "请去掉 --instance-a / --instance-b，改用 --instance 指定目标版本的实例。",
        )


def _versions(request: Request, repo_root: str, events: list[Event]) -> DiffResult:
    scan = repo_mod.load_scan()
    version_a = steps.resolve_version(request.version_a, request.show_all, scan)
    version_b = steps.resolve_version(request.version_b or "", request.show_all, scan)
    if version_a == version_b:
        raise McassetError(
            EXIT_USAGE,
            f"两个版本相同（{version_a}），没有可比较的差异。",
            f"如需查看当前工作区与 {version_a} 的差异，请只给一个版本：mcasset diff {version_a}。",
        )

    record_a = scan.versions[version_a]
    record_b = scan.versions[version_b]
    instance_a = steps.pick_instance(request.instance_a, version_a, record_a, flag="--instance-a")
    instance_b = steps.pick_instance(request.instance_b, version_b, record_b, flag="--instance-b")
    jar_a = _jar_rel(record_a, instance_a)
    jar_b = _jar_rel(record_b, instance_b)
    index_a = _index(repo_root, jar_a, version_a)
    index_b = _index(repo_root, jar_b, version_b)
    steps.note_index_drift(events, record_a, version_a, index_a, action="比较")
    steps.note_index_drift(events, record_b, version_b, index_b, action="比较")

    source_a = _manifest(events, repo_root, version_a, index_a, instance_a, jar_a, request.rebuild)
    source_b = _manifest(events, repo_root, version_b, index_b, instance_b, jar_b, request.rebuild)

    only = parse_scope_arg(list(request.only), "--only")
    exclude = parse_scope_arg(list(request.exclude), "--exclude")
    scope = manifest.Scope(only, exclude)
    for pattern in scope.unmatched({**source_a.files, **source_b.files}):
        events.append(warn(f'范围 "{pattern}" 未匹配任何文件。'))

    diff = manifest.compare(
        replace(source_a, files=scope.select(source_a.files)),
        replace(source_b, files=scope.select(source_b.files)),
    )
    return DiffResult(
        mode="versions",
        left=version_a,
        right=version_b,
        left_index=index_a,
        right_index=index_b,
        only_left=diff.only_a,
        only_right=diff.only_b,
        changed=diff.changed,
        same=diff.same,
        elapsed=0.0,
        show_all=request.show_all,
        scope_only=tuple(only),
        scope_exclude=tuple(exclude),
        same_index=index_a == index_b,
        rename_notes=rename_hints(diff.only_a, diff.only_b, diff.changed),
    )


def _workspace(request: Request, repo_root: str, root: str, events: list[Event]) -> DiffResult:
    state = workspace.load_state(root)
    if state is None:
        raise McassetError(
            EXIT_USAGE,
            "当前目录不是已检出的工作区，无法比较。",
            "请先执行 mcasset checkout <版本>，或给出两个版本进行比较"
            "（mcasset diff <版本A> <版本B>）。",
        )
    steps.guard_dir(False, workspace.classify(root, repo_root, state), state, root)

    scan = repo_mod.load_scan()
    version = steps.resolve_version(request.version_a, request.show_all, scan)
    record = scan.versions[version]
    instance = steps.pick_instance(request.instance, version, record, flag="--instance")
    jar_rel = _jar_rel(record, instance)
    index = _index(repo_root, jar_rel, version)
    steps.note_index_drift(events, record, version, index, action="比较")
    target_manifest = _manifest(
        events, repo_root, version, index, instance, jar_rel, request.rebuild
    )

    only = parse_scope_arg(list(request.only), "--only")
    exclude = parse_scope_arg(list(request.exclude), "--exclude")
    disk = ranges.scan_disk(root)
    scope = manifest.Scope(only, exclude)

    if only or exclude:
        target = scope.select(target_manifest.files)
        records = scope.select(state.files)
        all_disk = disk
        disk = {path: actual for path, actual in disk.items() if scope.matches(path)}
        for pattern in scope.unmatched({**target_manifest.files, **state.files, **all_disk}):
            events.append(warn(f'范围 "{pattern}" 未匹配任何文件。'))
        inferred: tuple[str, ...] = ()
        covers_all = True
        fallback_full = False
    else:
        selection = ranges.infer_subpackages(state.files)
        if selection.empty:
            target = target_manifest.files
            inferred = ()
            covers_all = True
            fallback_full = True
        else:
            target = selection.clip_target(target_manifest.files, disk)
            inferred = selection.ranges
            covers_all = selection.covers_all(target_manifest.files)
            fallback_full = False
        records = state.files

    diff = workspace_compare.compare(target, records, disk, root)
    return DiffResult(
        mode="workspace",
        left=f"当前工作区（{state.version}，索引 {state.index}）",
        right=version,
        left_index=state.index,
        right_index=index,
        only_left=diff.only_workspace,
        only_right=diff.only_target,
        changed=diff.changed,
        same=diff.same,
        elapsed=0.0,
        show_all=request.show_all,
        scope_only=tuple(only),
        scope_exclude=tuple(exclude),
        inferred_ranges=inferred,
        covers_all=covers_all,
        fallback_full=fallback_full,
        stats=diff.stats,
        rename_notes=rename_hints(diff.only_workspace, diff.only_target, diff.changed),
    )


def _jar_rel(record: repo_mod.VersionRecord, instance: str) -> str:
    if instance == record.selected:
        return record.jar_path
    return repo_mod.instance_jar_rel(instance)


def _index(repo_root: str, jar_rel: str, version: str) -> str:
    index, tried = repo_mod.resolve_index_of(repo_root, jar_rel)
    if index is None:
        raise McassetError(
            EXIT_INDEX_MISSING,
            f"版本 {version} 找不到资源索引，已尝试 {'、'.join(tried) or '（无候选）'}。",
            "请确认仓库完整，或在启动器中启动一次游戏补全索引。",
        )
    return index


def _manifest(
    events: list[Event],
    repo_root: str,
    version: str,
    index: str,
    instance: str,
    jar_rel: str,
    rebuild: bool,
) -> manifest.Manifest:
    jar_abs = paths.join(repo_root, jar_rel)
    jar_size, jar_mtime_ns = paths.stat_ns(jar_abs) or (0, 0)
    return obtain_manifest(
        events,
        version=version,
        index=index,
        instance=instance,
        jar_abs=jar_abs,
        repo_root=repo_root,
        jar_size=jar_size,
        jar_mtime_ns=jar_mtime_ns,
        rebuild=rebuild,
        dry_run=False,
    )
