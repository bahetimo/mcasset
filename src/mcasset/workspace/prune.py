"""空目录清理：父链候选、遗留扫描与删除错误分类。

父链清理只看本次计划删掉的路径，不扫描目录树；一次性遗留扫描只在升级后的
第一次检出用于清掉旧版本留下的空目录骨架。两条路径都只删确认变空的真实目录，
不跟随符号链接与 Windows reparse point。
"""

from __future__ import annotations

import errno
from collections.abc import Iterable

from .. import paths, pathsafety, walk
from ..errors import EXIT_PARTIAL, McassetError

_HINT = "已写入和已删除的文件与目录保留现状，状态记录未更新；处理后重新执行会补齐差异。"
_BASE = "assets/minecraft"


def prune_vacated(root: str, removed: Iterable[str], dropped: Iterable[str]) -> None:
    """沿本次移除与清理记录的父链尝试删除空目录。"""
    _remove_empty(root, _ancestors([*removed, *dropped]))


def sweep_legacy(root: str) -> None:
    """一次性扫描 `assets/minecraft/` 子树并自底向上删除空目录。"""
    assets = paths.join(root, "assets")
    base = paths.join(root, _BASE)
    if paths.is_link(assets) or paths.is_link(base) or not paths.is_dir(base):
        return
    guard = pathsafety.Guard(root)
    if guard.escapes(base, follow_target=False) is not None:
        return
    relatives = [f"{_BASE}/{rel}" if rel else _BASE for rel in walk.iter_dirs(base)]
    if not relatives:
        return
    relatives.append("assets")
    _remove_empty(root, relatives)


def _ancestors(sources: Iterable[str]) -> list[str]:
    found: dict[str, str] = {}
    for source in sources:
        parts = source.split("/")
        for index in range(1, len(parts)):
            relative = "/".join(parts[:index])
            found.setdefault(paths.match_key(relative), relative)
    return sorted(found.values(), key=lambda item: (-item.count("/"), item))


def _remove_empty(root: str, relatives: Iterable[str]) -> None:
    for relative in relatives:
        target = paths.join(root, relative)
        if paths.is_link(target) or not paths.is_dir(target):
            continue
        try:
            paths.remove_dir(target)
        except OSError as exc:
            if _keep_on_error(exc):
                continue
            raise McassetError(
                EXIT_PARTIAL,
                f"删除 {relative} 时失败：{_reason(exc)}。",
                _HINT,
            ) from exc


def _keep_on_error(exc: OSError) -> bool:
    if isinstance(exc, (FileNotFoundError, NotADirectoryError)):
        return True
    if getattr(exc, "winerror", None) == 145:
        return True
    return exc.errno in (errno.ENOTEMPTY, errno.EEXIST)


def _reason(exc: BaseException) -> str:
    return getattr(exc, "strerror", None) or str(exc) or type(exc).__name__
