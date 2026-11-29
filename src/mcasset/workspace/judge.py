"""目录状态与单个文件的物理现状判定。

改动判定用 `stat` 短路 + 按需哈希：纯哈希会突破增量的时间上限，纯覆盖会丢用户改动。
读取失败不能当成「已改动」——那会让被占用的文件永久跳过且不给提示，因此按部分失败报出。
"""

from __future__ import annotations

import os

from .. import paths
from ..errors import EXIT_PARTIAL, McassetError
from .model import DirStatus, Record, State
from .store import STATE_DIR

MTIME_TOLERANCE = 2_000_000_000

Physical = str  # "missing" | "unchanged" | "modified"


def same_repo(left: str, right: str) -> bool:
    """路径比较忽略大小写：Windows 上 `D:/Games` 与 `d:/games` 是同一个目录。"""
    return os.path.normcase(paths.normalize(left)) == os.path.normcase(paths.normalize(right))


def content_count(root: str) -> int:
    """目录里除 `.mcasset/` 之外的直接子项数。"""
    return sum(1 for name in paths.listdir(root) if name != STATE_DIR)


def classify(root: str, repo_root: str, state: State | None) -> DirStatus:
    """目录状态的判定：有状态记录看仓库是否一致，无状态看占用标记与内容。

    状态由调用方传入，避免同一次检出读两遍。
    """
    if state is not None:
        return (
            DirStatus.INCREMENTAL if same_repo(state.repo, repo_root) else DirStatus.REPO_MISMATCH
        )
    if paths.is_dir(paths.join(root, STATE_DIR)):
        return DirStatus.FULL
    return DirStatus.FOREIGN if content_count(root) else DirStatus.FULL


def physical(root: str, path: str, record: Record) -> tuple[Physical, Record]:
    """`stat` 短路 + 按需哈希，返回物理现状与（可能被回写的）记录。

    读取失败不能当成「已改动」：那会让被占用的文件永久跳过，且不给任何提示。
    这里按部分失败报出，由命令层中止并给出路径。
    """
    info = paths.stat_ns(paths.join(root, path))
    if info is None:
        return "missing", record
    size, mtime_ns = info

    if (
        record.size is not None
        and record.mtime_ns is not None
        and size == record.size
        and abs(mtime_ns - record.mtime_ns) <= MTIME_TOLERANCE
    ):
        return "unchanged", record

    try:
        digest = paths.sha1_file(paths.join(root, path))
    except OSError as exc:
        reason = getattr(exc, "strerror", None) or str(exc) or type(exc).__name__
        raise McassetError(
            EXIT_PARTIAL,
            f"读取 {path} 时失败：{reason}。",
            "该文件可能被其他程序占用；关闭后重新执行即可，状态记录未被修改。",
        ) from exc

    if digest == record.hash:
        # 只改了元数据：就地刷新 size / mtime_ns，不产生文件写入
        return "unchanged", Record(record.hash, size, mtime_ns)
    return "modified", record
