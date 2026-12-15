"""执行层：空间检查与「写入 → 删除」两阶段物化。

唯一同时依赖 `repo`（读源）与 `workspace`（读计划）的模块：命令层只做解析与
渲染、工作区层不接触仓库、仓库层只读仓库，三者之间没有别的落点。

写入顺序固定为「文件 → 删除」，状态由命令层在最后一步写，任何阶段失败都不
更新状态——中断后重跑会按差异补齐。
"""

from __future__ import annotations

import os
import zipfile
from collections.abc import Callable, Iterable, Mapping
from contextlib import AbstractContextManager, ExitStack, suppress
from typing import IO

from . import paths, pathsafety, progress, repo
from .errors import EXIT_NO_SPACE, EXIT_PARTIAL, McassetError
from .workspace import STATE_DIR, STATE_NAME, Plan, TargetEntry, prune, state_path

CHUNK_SIZE = 1 << 18

_STATE_HINT = "已写入的文件保留，状态记录未更新；处理后重新执行会补齐差异。"


def check_space(plan: Plan, root: str) -> None:
    """写入前核对剩余空间。不足则一个文件都不写，`.mcasset/` 也不创建。

    删除释放的空间不计入可用量：删除可能失败，按可用算会高估。
    """
    need = plan.required_bytes
    free = paths.free_bytes(root)
    if need > free:
        raise McassetError(
            EXIT_NO_SPACE,
            "目标卷剩余空间不足。",
            f"需要 {need} 字节，可用 {free} 字节；请清理磁盘，或加 --only 缩小范围后重试。",
        )


def check_containment(plan: Plan, root: str) -> None:
    """写入/删除前检查标记路径与计划路径是否仍在工作区内。"""
    guard = pathsafety.Guard(root)
    marker = state_path(root)
    escaped = guard.escapes(marker, follow_target=False)
    if escaped:
        raise McassetError(
            EXIT_PARTIAL,
            f"路径 {STATE_DIR}/{STATE_NAME} 经链接指向工作区之外：{escaped}。",
            "请移除该链接或换一个工作区；本次未写入或删除任何文件。",
        )
    for write in plan.writes:
        target = paths.join(root, write.path)
        escaped = guard.escapes(target, follow_target=True)
        if escaped:
            raise McassetError(
                EXIT_PARTIAL,
                f"路径 {write.path} 经链接指向工作区之外：{escaped}。",
                "请移除该链接或换一个工作区；本次未写入或删除任何文件。",
            )
    for relative in plan.removes:
        target = paths.join(root, relative)
        escaped = guard.escapes(target, follow_target=False)
        if escaped:
            raise McassetError(
                EXIT_PARTIAL,
                f"路径 {relative} 经链接指向工作区之外：{escaped}。",
                "请移除该链接或换一个工作区；本次未写入或删除任何文件。",
            )


def _chunks(handle: IO[bytes]) -> Iterable[bytes]:
    return iter(lambda: handle.read(CHUNK_SIZE), b"")


def _reason(exc: BaseException) -> str:
    return getattr(exc, "strerror", None) or str(exc) or type(exc).__name__


def _write_one(
    write_path: str,
    entry: TargetEntry,
    members: Mapping[str, zipfile.ZipInfo],
    archive: zipfile.ZipFile | None,
    repo_root: str,
    root: str,
) -> tuple[int, int]:
    target = paths.join(root, write_path)
    try:
        if entry.source == "jar":
            info = members.get(write_path)
            if info is None or archive is None:
                raise McassetError(
                    EXIT_PARTIAL,
                    f"jar 中找不到条目 {write_path}。",
                    "清单可能与仓库不一致，请加 --rebuild 重新生成后重试。",
                )
            with archive.open(info) as source:
                return paths.write_stream(target, _chunks(source))
        with paths.open_binary(repo.object_path(repo_root, entry.hash)) as source:
            return paths.write_stream(target, _chunks(source))
    except McassetError:
        raise
    except (OSError, zipfile.BadZipFile, EOFError) as exc:
        raise McassetError(
            EXIT_PARTIAL,
            f"写入 {write_path} 时失败：{_reason(exc)}。",
            _STATE_HINT,
        ) from exc


def apply(
    plan: Plan,
    repo_root: str,
    jar_abs: str,
    root: str,
    *,
    on_progress: progress.ProgressCallback | None = None,
) -> dict[str, tuple[int, int]]:
    """按计划写入与删除，返回每个写入文件的 `(size, mtime_ns)`。

    返回值必须是写入并关闭后取得的元数据：状态记录依赖它判断「未改动」。
    """
    stats: dict[str, tuple[int, int]] = {}
    archive: zipfile.ZipFile | None = None
    members: dict[str, zipfile.ZipInfo] = {}

    with ExitStack() as stack:
        if any(write.entry.source == "jar" for write in plan.writes):
            archive = stack.enter_context(repo.open_jar(jar_abs))
            members = {
                repo.member_name(info.filename): info
                for info in archive.infolist()
                if not info.is_dir()
            }
        write_sizes = {write.path: write.entry.size for write in plan.writes}
        writes = progress.Tracker(
            on_progress,
            label=progress.STAGE_WRITE,
            action=progress.ACTION_WRITE,
            total=len(plan.writes),
            bytes_total=sum(write_sizes.values()),
        )
        writes.start()
        for write in plan.writes:
            stats[write.path] = _write_one(
                write.path, write.entry, members, archive, repo_root, root
            )
            writes.item(write.path, write_sizes[write.path])
        writes.finish()

    remove_sizes: dict[str, int] = {}
    for path in plan.removes:
        info = paths.stat_ns(paths.join(root, path))
        remove_sizes[path] = 0 if info is None else info[0]
    removes = progress.Tracker(
        on_progress,
        label=progress.STAGE_DELETE,
        action=progress.ACTION_DELETE,
        total=len(plan.removes),
        bytes_total=sum(remove_sizes.values()),
    )
    removes.start()
    for path in plan.removes:
        try:
            paths.remove(paths.join(root, path))
        except OSError as exc:
            raise McassetError(
                EXIT_PARTIAL,
                f"删除 {path} 时失败：{_reason(exc)}。",
                _STATE_HINT,
            ) from exc
        removes.item(path, remove_sizes[path])
    removes.finish()

    prune.prune_vacated(root, plan.removes, plan.drops)
    return stats


def touch_marker(root: str) -> None:
    """创建 `.mcasset/` 占用标记。

    它让被终止的首次检出在重跑时不被判为陌生目录：有标记即视为本工具占用，
    按全量重跑，既有同路径文件归「新增」被覆盖，其余文件不动。
    """
    paths.makedirs(paths.join(root, STATE_DIR))


def _discard(path: str) -> None:
    """删除临时文件；不存在或删不掉都不再抛，避免掩盖原始失败。"""
    with suppress(OSError):
        paths.remove(path)


def export_zip(
    entries: Mapping[str, int],
    open_source: Callable[[str], AbstractContextManager[IO[bytes]]],
    output: str,
    *,
    compress: bool,
    on_progress: progress.ProgressCallback | None = None,
) -> int:
    """把条目写成 ZIP，返回产物字节数。

    先写同目录 `<output>.part`，成功后原子替换：失败时目标文件保持原样，不会
    出现「存在但不完整」的包。条目按路径字典序、时间戳固定，产物可逐字节比对。
    """
    part = output + ".part"
    method = zipfile.ZIP_DEFLATED if compress else zipfile.ZIP_STORED
    try:
        with zipfile.ZipFile(part, "w", compression=method, allowZip64=True) as archive:
            ordered = sorted(entries)
            tracker = progress.Tracker(
                on_progress,
                label=progress.STAGE_EXPORT,
                action=progress.ACTION_PACKAGE,
                total=len(ordered),
                bytes_total=sum(entries[path] for path in ordered),
            )
            tracker.start()
            for path in ordered:
                info = zipfile.ZipInfo(path, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = method
                # ZipInfo 默认按平台取 create_system（Windows 0、其他 3），
                # 会让同一输入的 ZIP 字节随平台变化；固定为 FAT。
                info.create_system = 0
                with archive.open(info, "w") as sink, open_source(path) as source:
                    for chunk in _chunks(source):
                        sink.write(chunk)
                tracker.item(path, entries[path])
            tracker.finish()
        os.replace(part, output)
    except McassetError:
        _discard(part)
        raise
    except (OSError, zipfile.BadZipFile, EOFError) as exc:
        _discard(part)
        raise McassetError(
            EXIT_PARTIAL,
            f"写入 {output} 时失败：{_reason(exc)}。",
            "目标文件未改动；请确认输出路径可写、磁盘空间充足后重试。",
        ) from exc
    return os.stat(output).st_size
