"""工作区的数据模型：状态记录、计划与目录状态。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum
from typing import Protocol

from .. import pathsafety


class TargetEntry(Protocol):
    """目标集合里的条目所需的结构：三者都是清单条目的字段。

    声明成只读属性：清单条目是不可变的，可写属性会让 frozen dataclass
    不满足这个协议。
    """

    @property
    def hash(self) -> str: ...

    @property
    def size(self) -> int: ...

    @property
    def source(self) -> str: ...


class DirStatus(Enum):
    """当前目录相对本次检出的状态。"""

    FULL = "full"
    INCREMENTAL = "incremental"
    REPO_MISMATCH = "repo_mismatch"
    FOREIGN = "foreign"


@dataclass(frozen=True)
class Record:
    """一条状态记录。`size` / `mtime_ns` 缺失表示旧格式只记了哈希。"""

    hash: str
    size: int | None = None
    mtime_ns: int | None = None


def invalid_paths(files: Mapping[str, Record]) -> list[str]:
    """返回不能安全拼接的路径，按码位升序；空表示全部合法。"""
    return pathsafety.unsafe_paths(files)


@dataclass(frozen=True)
class ScopeSpec:
    """状态里记录的规范化检出范围；两个元组按 Unicode 码位升序且去重。"""

    only: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "only", tuple(sorted(set(self.only))))
        object.__setattr__(self, "exclude", tuple(sorted(set(self.exclude))))


@dataclass
class State:
    repo: str
    version: str
    index: str
    checked_out_at: str
    files: dict[str, Record] = field(default_factory=dict)
    scope: ScopeSpec | None = None
    empty_dirs_pruned: bool = False


@dataclass(frozen=True)
class Write:
    path: str
    entry: TargetEntry
    kind: str  # "add" | "update"


@dataclass
class Plan:
    """一次检出的完整计划。计数口径见契约的检出模型。"""

    writes: list[Write] = field(default_factory=list)
    removes: list[str] = field(default_factory=list)
    skips: list[str] = field(default_factory=list)
    kept: dict[str, Record] = field(default_factory=dict)
    drops: list[str] = field(default_factory=list)
    added: int = 0
    updated: int = 0
    removed: int = 0
    skipped: int = 0

    @property
    def required_bytes(self) -> int:
        return sum(write.entry.size for write in self.writes)

    @property
    def empty(self) -> bool:
        return not (self.added or self.updated or self.removed or self.skipped)
