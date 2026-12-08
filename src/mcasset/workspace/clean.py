"""快照清理：路径校验、四类判定与执行。

`audit` 只回答「记录里的文件现在怎样」，不碰磁盘；这里把判定落实成删除。
顺序有讲究：状态记录最后删——它是「哪些文件是工具写的」唯一凭据，
中途失败后重跑还能接着清。
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

from .. import paths
from ..errors import EXIT_PARTIAL, McassetError
from .judge import physical
from .model import Record, State
from .store import STATE_DIR, STATE_NAME, state_path

_SEPARATOR = re.compile(r"[\\/]")
_DRIVE = re.compile(r"[A-Za-z]:")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")

_HINT = "已删除的文件保持删除结果；.mcasset/ 未删除，处理占用后重新执行会接着清理。"


@dataclass(frozen=True)
class Cleaning:
    """一次清理的判定结果。四类互斥，列表按路径升序。"""

    root: str
    deleted: tuple[str, ...] = ()
    forced: tuple[str, ...] = ()
    skipped: tuple[str, ...] = ()
    missing: tuple[str, ...] = ()
    size: int = 0

    @property
    def total(self) -> int:
        """状态记录条目数：四类之和，每条恰好归入一类。"""
        return len(self.deleted) + len(self.forced) + len(self.skipped) + len(self.missing)

    @property
    def empty(self) -> bool:
        return self.total == 0

    @property
    def removed(self) -> tuple[str, ...]:
        """真正要删的路径，按路径升序。"""
        return tuple(sorted(self.deleted + self.forced))


@dataclass(frozen=True)
class MarkerOutcome:
    """`.mcasset/` 的处置结果，供渲染决定说哪一句。"""

    state_removed: bool
    marker_removed: bool


def invalid_paths(files: Mapping[str, Record]) -> list[str]:
    """返回不能安全拼接的路径，按码位升序；空表示全部合法。"""
    return sorted(path for path in files if not _safe(path))


def _safe(relative: str) -> bool:
    """字面检查：不解析链接，只看记录里的字符串拼上去是否还在工作区内。"""
    if not relative or _CONTROL.search(relative):
        return False
    parts = _SEPARATOR.split(relative)
    if any(not part or part in (".", "..") for part in parts):
        return False
    return not _DRIVE.match(parts[0])


def classify(root: str, state: State, *, force: bool = False) -> Cleaning:
    """逐条走「存在 → 是目录 → 改动判定」并归类；读取失败沿退出码 8 抛出。"""
    deleted: list[str] = []
    forced: list[str] = []
    skipped: list[str] = []
    missing: list[str] = []
    total = 0

    for path in sorted(state.files):
        target = paths.join(root, path)
        if not paths.exists(target):
            missing.append(path)
            continue
        if paths.is_dir(target):
            # 记录里是文件、磁盘上已换成目录：既不算未改动，也不该被 --force 删掉
            skipped.append(path)
            continue
        status, _ = physical(root, path, state.files[path])
        if status == "missing":
            missing.append(path)
        elif status == "unchanged":
            deleted.append(path)
            total += _size(target)
        elif force:
            forced.append(path)
            total += _size(target)
        else:
            skipped.append(path)

    return Cleaning(root, tuple(deleted), tuple(forced), tuple(skipped), tuple(missing), total)


def _size(target: str) -> int:
    """删除前的实际体积：`--force` 删的文件可能早已不是记录里的体积。"""
    info = paths.stat_ns(target)
    return 0 if info is None else info[0]


def execute(cleaning: Cleaning) -> None:
    """删文件，再沿被删文件的父链删空目录；任何一步失败都中止。"""
    root = cleaning.root
    for path in cleaning.removed:
        _unlink(paths.join(root, path), path)
    for relative in _vacated(cleaning.removed):
        target = paths.join(root, relative)
        if not paths.is_dir(target) or paths.listdir(target):
            continue
        try:
            paths.remove_dir(target)
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise McassetError(
                EXIT_PARTIAL,
                f"删除 {relative} 时失败：{_reason(exc)}。",
                _HINT,
            ) from exc


def _unlink(target: str, relative: str) -> None:
    """删单个文件；已被别的进程删掉不算失败。"""
    try:
        paths.remove(target)
    except FileNotFoundError:
        return
    except OSError as exc:
        raise McassetError(
            EXIT_PARTIAL,
            f"删除 {relative} 时失败：{_reason(exc)}。",
            _HINT,
        ) from exc


def _vacated(removed: tuple[str, ...]) -> list[str]:
    """被删文件的全部祖先（不含根），按段数降序、同段数按路径升序。"""
    candidates: set[str] = set()
    for path in removed:
        parts = _SEPARATOR.split(path)
        for index in range(1, len(parts)):
            candidates.add("/".join(parts[:index]))
    return sorted(candidates, key=lambda item: (-item.count("/"), item))


def remove_marker(root: str, *, dry_run: bool = False) -> MarkerOutcome | None:
    """删状态记录与空的 `.mcasset/`；目录非空时只删记录。

    `dry_run` 只预测结局，不动磁盘——预演要与真实执行同格式，也得知道目录会不会被删。
    目录不存在时返回 `None`：没有标记可谈。
    """
    directory = paths.join(root, STATE_DIR)
    if not paths.is_dir(directory):
        return None

    record = state_path(root)
    state_removed = False
    if paths.is_file(record):
        if not dry_run:
            try:
                paths.remove(record)
            except FileNotFoundError:
                pass
            except OSError as exc:
                raise McassetError(
                    EXIT_PARTIAL,
                    f"删除 {STATE_DIR}/{STATE_NAME} 时失败：{_reason(exc)}。",
                    _HINT,
                ) from exc
        state_removed = True

    names = paths.listdir(directory)
    if state_removed:
        names = [name for name in names if name != STATE_NAME]
    if names:
        return MarkerOutcome(state_removed, False)
    if dry_run:
        return MarkerOutcome(state_removed, True)
    try:
        paths.remove_dir(directory)
    except FileNotFoundError:
        return MarkerOutcome(state_removed, True)
    except OSError as exc:
        raise McassetError(
            EXIT_PARTIAL,
            f"删除 {STATE_DIR}/ 时失败：{_reason(exc)}。",
            _HINT,
        ) from exc
    return MarkerOutcome(state_removed, True)


def _reason(exc: BaseException) -> str:
    return getattr(exc, "strerror", None) or str(exc) or type(exc).__name__
