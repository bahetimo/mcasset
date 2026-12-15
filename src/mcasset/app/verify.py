"""`verify` 用例：只读缓存清单，核对 objects 与 jar 条目。

三种形态的仓库来源不同：给出版本用配置仓库，省略版本用状态记录的仓库，
`--total` 用配置仓库。任何形态都不生成、不重建清单。
"""

from __future__ import annotations

import os

from .. import manifest, paths, progress, repo, settings, workspace
from ..errors import (
    EXIT_CORRUPT,
    EXIT_NOT_CONFIGURED,
    EXIT_OK,
    EXIT_PARTIAL,
    EXIT_REFERENCE_MISSING,
    EXIT_SCHEMA_TOO_NEW,
    EXIT_USAGE,
    EXIT_VERSION_NOT_FOUND,
    McassetError,
)
from ..manifest.verify import verify as verify_references
from ..order import natural_key
from . import steps
from .verify_model import Report, Request, Result, Unreadable

_NO_STATE = (
    "当前目录没有可用的工作区状态，无法确定要校验的版本。",
    "请给出要校验的版本（mcasset verify <版本>），或先完成 mcasset checkout <版本>。",
)


def run(request: Request, *, on_progress: progress.ProgressCallback | None = None) -> Result:
    if request.total and request.version is not None:
        raise McassetError(
            EXIT_USAGE,
            "--total 不能与版本同时给出。",
            "请去掉版本（mcasset verify --total），或去掉 --total 只校验一个版本。",
        )
    if request.total:
        return _total(request.show_all, on_progress)
    if request.version is not None:
        return _version(request.version, request.show_all, on_progress)
    return _workspace(request.show_all, on_progress)


def _check_repo(repo_root: str, *, snapshot: bool) -> None:
    if paths.is_dir(repo_root):
        return
    if snapshot:
        raise McassetError(
            EXIT_NOT_CONFIGURED,
            f"快照记录的仓库路径不存在或不是目录：{paths.display(repo_root)}。",
            "该快照无法再对照仓库校验；请把仓库恢复到该路径，或重新检出。",
        )
    raise McassetError(
        EXIT_NOT_CONFIGURED,
        f"仓库路径不存在或不是目录：{paths.display(repo_root)}。",
        "请重新执行 mcasset cfg 指向有效的 .minecraft 根目录。",
    )


def _load_cached(version: str) -> manifest.Manifest:
    cached = manifest.load(manifest.cache_path(version))
    if cached is None:
        raise McassetError(
            EXIT_USAGE,
            f"版本 {version} 没有清单缓存，无法校验引用。",
            f"请先执行 mcasset checkout {version} 或 mcasset export {version} 生成清单；"
            "verify 只校验已有清单，不重新生成。",
        )
    if cached.version != version:
        raise McassetError(
            EXIT_CORRUPT,
            f"清单缓存与请求的版本不一致（请求 {version}，文件记录 {cached.version}）。",
            "该缓存可能已被替换；请删除该清单文件后重新检出。",
        )
    return cached


def _index_warnings(built: manifest.Manifest, repo_root: str) -> list[str]:
    version = built.version
    try:
        current, tried = repo.resolve_index_of(repo_root, repo.instance_jar_rel(built.jar_source))
    except McassetError as err:
        if err.exit_code != EXIT_VERSION_NOT_FOUND:
            raise
        detail = err.message.rstrip("。")
        return [f"版本 {version} 无法解析当前索引（{detail}）；清单仍可校验。"]

    if current is None:
        detail = "、".join(tried) if tried else "没有可尝试的索引候选"
        return [f"版本 {version} 无法解析当前索引（已尝试 {detail}）；清单仍可校验。"]
    if current != built.index:
        return [f"版本 {version} 的索引与清单不一致（清单 {built.index}，当前 {current}）。"]
    return []


def _report(
    built: manifest.Manifest,
    repo_root: str,
    on_progress: progress.ProgressCallback | None,
) -> Report:
    reference = verify_references(built, repo_root, on_progress=on_progress)
    warnings: list[str] = []
    if reference.jar_meta == "size":
        info = paths.stat_ns(reference.jar_abs)
        new_size = info[0] if info is not None else 0
        warnings.append(
            f"版本 {built.version} 的清单与仓库的 jar 不一致"
            f"（体积 {built.jar_size} → {new_size}），清单可能已过期；检出时会重建。"
        )
    elif reference.jar_meta == "mtime":
        warnings.append(
            f"版本 {built.version} 的清单与仓库的 jar 不一致（mtime 已变化），"
            "清单可能已过期；检出时会重建。"
        )
    warnings.extend(_index_warnings(built, repo_root))
    return Report(
        version=built.version,
        index=built.index,
        jar_source=built.jar_source,
        reference=reference,
        warnings=tuple(warnings),
    )


def _single(
    version: str,
    repo_root: str,
    show_all: bool,
    on_progress: progress.ProgressCallback | None,
) -> Result:
    built = _load_cached(version)
    report = _report(built, repo_root, on_progress)
    code = EXIT_REFERENCE_MISSING if report.has_issues else EXIT_OK
    return Result("single", report, (), show_all, code, repo_root)


def _version(wanted: str, show_all: bool, on_progress: progress.ProgressCallback | None) -> Result:
    config = settings.load_config()
    scan = repo.load_scan()
    version = steps.resolve_version(wanted, show_all, scan)
    _check_repo(config.repo, snapshot=False)
    return _single(version, config.repo, show_all, on_progress)


def _workspace(show_all: bool, on_progress: progress.ProgressCallback | None) -> Result:
    root = paths.normalize(os.getcwd())
    state = workspace.load_state(root)
    if state is None:
        raise McassetError(EXIT_USAGE, *_NO_STATE)
    _check_repo(state.repo, snapshot=True)
    return _single(state.version, state.repo, show_all, on_progress)


def _total(show_all: bool, on_progress: progress.ProgressCallback | None) -> Result:
    config = settings.load_config()
    _check_repo(config.repo, snapshot=False)

    items: list[Report | Unreadable] = []
    directory = manifest.manifest_dir()
    if paths.is_dir(directory):
        for name in paths.listdir(directory):
            if name.startswith(".tmp-") or not name.endswith(".json"):
                continue
            path = paths.join(directory, name)
            if not paths.is_file(path):
                continue
            label = name[:-5]
            try:
                built = manifest.load(path)
            except McassetError as err:
                if err.exit_code not in (EXIT_SCHEMA_TOO_NEW, EXIT_CORRUPT):
                    raise
                items.append(Unreadable(label, err.message.rstrip("。"), err.exit_code))
                continue
            if built is None:
                items.append(Unreadable(label, "清单文件在扫描后消失", EXIT_CORRUPT))
                continue
            try:
                items.append(_report(built, config.repo, on_progress))
            except McassetError as err:
                if err.exit_code != EXIT_PARTIAL:
                    raise
                items.append(Unreadable(label, err.message.rstrip("。"), EXIT_PARTIAL))

    readable = sorted(
        (item for item in items if isinstance(item, Report)),
        key=lambda item: (natural_key(item.version), item.version),
    )
    unreadable = sorted(
        (item for item in items if isinstance(item, Unreadable)),
        key=lambda item: item.label,
    )
    combined: list[Report | Unreadable] = [*readable, *unreadable]
    return Result(
        "total", None, tuple(combined), show_all, _total_exit(readable, unreadable), config.repo
    )


def _total_exit(readable: list[Report], unreadable: list[Unreadable]) -> int:
    codes = {item.exit_code for item in unreadable}
    if EXIT_SCHEMA_TOO_NEW in codes:
        return EXIT_SCHEMA_TOO_NEW
    if EXIT_CORRUPT in codes:
        return EXIT_CORRUPT
    if EXIT_PARTIAL in codes:
        return EXIT_PARTIAL
    if any(item.has_issues for item in readable):
        return EXIT_REFERENCE_MISSING
    return EXIT_OK
