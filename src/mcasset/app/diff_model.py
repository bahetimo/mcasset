"""`diff` 的请求与结果模型。

用例层只返回数据；渲染层不导入清单或工作区类型，因此这里的字段都是普通
字符串、元组与计数。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from ..workspace.compare import WorkspaceStats
from . import Event

Mode = Literal["versions", "workspace"]


@dataclass(frozen=True)
class Request:
    """命令层翻译后的请求；版本名尚未解析。"""

    version_a: str
    version_b: str | None = None
    instance: str | None = None
    instance_a: str | None = None
    instance_b: str | None = None
    only: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()
    rebuild: bool = False
    show_all: bool = False


@dataclass
class DiffResult:
    """比较结果；列表均已按路径排序。"""

    mode: Mode
    left: str
    right: str
    left_index: str
    right_index: str
    only_left: tuple[str, ...]
    only_right: tuple[str, ...]
    changed: tuple[str, ...]
    same: int
    elapsed: float
    show_all: bool
    scope_only: tuple[str, ...] = ()
    scope_exclude: tuple[str, ...] = ()
    inferred_ranges: tuple[str, ...] = ()
    covers_all: bool = True
    fallback_full: bool = False
    stats: WorkspaceStats | None = None
    same_index: bool = False
    rename_notes: tuple[str, ...] = ()
    events: list[Event] = field(default_factory=list)
