"""`export` 用例：仓库导出与工作区导出。

给出版本时从仓库读资源，产物可复现；省略版本时以当前目录的状态记录为源，
导出工作区当前内容。两条路径共用清单获取、范围解析与 ZIP 执行，差别只在
「文件集从哪来、内容从哪读」。
"""

from __future__ import annotations

import os
import time
import zipfile
from contextlib import ExitStack

from .. import manifest, materialize, paths, progress, settings, workspace
from .. import repo as repo_mod
from ..errors import EXIT_INDEX_MISSING, EXIT_PARTIAL, EXIT_USAGE, McassetError
from . import Aborted, Event, export_paths, steps, warn
from .export_model import Request, Result
from .source import obtain_manifest, parse_scope_arg


def run(request: Request, *, on_progress: progress.ProgressCallback | None = None) -> Result:
    """跑完整条导出流水线；中途失败时把已产生的事件一并带出。"""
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
    if request.version is None:
        result = _workspace(request, events, on_progress)
    else:
        result = _repo(request, request.version, events, on_progress)
    result.elapsed = time.perf_counter() - started
    result.events = events
    return result


def _repo(
    request: Request,
    version: str,
    events: list[Event],
    on_progress: progress.ProgressCallback | None,
) -> Result:
    cfg = settings.load_config()
    scan = repo_mod.load_scan()
    root = paths.normalize(os.getcwd())

    version = steps.resolve_version(version, request.show_all, scan)
    record = scan.versions[version]
    instance = steps.pick_instance(request.instance, version, record)
    jar_rel = (
        record.jar_path if instance == record.selected else repo_mod.instance_jar_rel(instance)
    )
    jar_abs = paths.join(cfg.repo, jar_rel)

    output = export_paths.output_path(request.output, root, version)
    export_paths.check_output(output, version, request.force, repo_root=cfg.repo)

    index, tried = repo_mod.resolve_index_of(cfg.repo, jar_rel)
    if index is None:
        raise McassetError(
            EXIT_INDEX_MISSING,
            f"版本 {version} 找不到资源索引，已尝试 {'、'.join(tried) or '（无候选）'}。",
            "请确认仓库完整，或在启动器中启动一次游戏补全索引。",
        )
    steps.note_index_drift(events, record, version, index, action="导出")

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

    scope = manifest.Scope(
        parse_scope_arg(request.only, "--only"),
        parse_scope_arg(request.exclude, "--exclude"),
    )
    target = scope.select(cached.files)
    for pattern in scope.unmatched(cached.files):
        events.append(warn(f'范围 "{pattern}" 未匹配任何文件。'))

    export_paths.check_safe_paths(target)
    export_paths.check_output_overlap(output, target, root)
    sizes = {path: entry.size for path, entry in target.items()}
    export_paths.check_space(sizes, output, request.compress)

    archive_bytes = 0
    if not request.dry_run:
        stack, opener = _repo_opener(cfg.repo, jar_abs, target)
        try:
            archive_bytes = materialize.export_zip(
                sizes, opener, output, compress=request.compress, on_progress=on_progress
            )
        finally:
            stack.close()

    return Result(
        mode="repo",
        version=version,
        index=index,
        scan=scan,
        scope=scope,
        target_count=len(target),
        sizes=sizes,
        output=output,
        content_bytes=sum(sizes.values()),
        archive_bytes=archive_bytes,
        dry_run=request.dry_run,
        compress=request.compress,
        show_all=request.show_all,
    )


def _workspace(
    request: Request,
    events: list[Event],
    on_progress: progress.ProgressCallback | None,
) -> Result:
    if request.instance is not None or request.rebuild:
        raise McassetError(
            EXIT_USAGE,
            "省略版本时以当前工作区为源，不接受 --instance 或 --rebuild。",
            "请给出要导出的版本，或去掉该参数。",
        )

    root = paths.normalize(os.getcwd())
    state = workspace.load_state(root)
    if state is None:
        raise McassetError(
            EXIT_USAGE,
            "当前目录不是已检出的工作区，无法确定要导出的版本。",
            "请给出要导出的版本（mcasset export <版本>），或在已检出的工作区中执行。",
        )

    output = export_paths.output_path(request.output, root, state.version)
    export_paths.check_output(output, state.version, request.force)
    export_paths.check_output_not_in_state(output, state.files, root)

    scope = manifest.Scope(
        parse_scope_arg(request.only, "--only"),
        parse_scope_arg(request.exclude, "--exclude"),
    )
    planned = scope.select(state.files)
    for pattern in scope.unmatched(state.files):
        events.append(warn(f'范围 "{pattern}" 未匹配任何文件。'))

    sizes: dict[str, int] = {}
    modified: list[str] = []
    missing: list[str] = []
    for path, record in planned.items():
        status, _ = workspace.physical(root, path, record)
        info = paths.stat_ns(paths.join(root, path)) if status != "missing" else None
        if info is None:
            missing.append(path)
            continue
        sizes[path] = info[0]
        if status == "modified":
            modified.append(path)

    export_paths.check_safe_paths(sizes)
    export_paths.check_space(sizes, output, request.compress)

    archive_bytes = 0
    if not request.dry_run:
        archive_bytes = materialize.export_zip(
            sizes,
            lambda path: paths.open_binary(paths.join(root, path)),
            output,
            compress=request.compress,
            on_progress=on_progress,
        )

    return Result(
        mode="workspace",
        version=state.version,
        index=state.index,
        scan=None,
        scope=scope,
        target_count=len(planned),
        sizes=sizes,
        output=output,
        content_bytes=sum(sizes.values()),
        archive_bytes=archive_bytes,
        dry_run=request.dry_run,
        compress=request.compress,
        show_all=request.show_all,
        modified=modified,
        missing=missing,
    )


def _repo_opener(
    repo_root: str,
    jar_abs: str,
    target: dict[str, manifest.Entry],
):
    stack = ExitStack()
    jar: zipfile.ZipFile | None = None
    members: dict[str, zipfile.ZipInfo] = {}
    if any(entry.source == "jar" for entry in target.values()):
        jar = stack.enter_context(repo_mod.open_jar(jar_abs))
        members = {
            repo_mod.member_name(info.filename): info
            for info in jar.infolist()
            if not info.is_dir()
        }

    def open_source(path: str):
        entry = target[path]
        if entry.source == "jar":
            info = members.get(path)
            if info is None or jar is None:
                raise McassetError(
                    EXIT_PARTIAL,
                    f"jar 中找不到条目 {path}。",
                    "清单可能与仓库不一致，请加 --rebuild 重新生成后重试。",
                )
            return jar.open(info)
        return paths.open_binary(repo_mod.object_path(repo_root, entry.hash))

    return stack, open_source
