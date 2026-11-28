"""展示用的文本规则：截断、体积、并列连接。

契约把「超过 20 行就截断」定为全局规则（见 `docs/contract/README.md` 的「通用约定」），
实现只此一处——散在每处各写一遍，改口径时必然漏掉几处。
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TypeVar

PAGE_SIZE = 20

T = TypeVar("T")


def page(items: Sequence[T], show_all: bool) -> tuple[list[T], bool]:
    """按行数上限切分，返回（可见项, 是否被截断）。"""
    if show_all or len(items) <= PAGE_SIZE:
        return list(items), False
    return list(items)[:PAGE_SIZE], True


def omit_note(total: int) -> str:
    """截断提示；需要缩进时由调用方加前缀。"""
    return f"…（共 {total} 项，用 --all 显示全部）"


def size_text(total: int) -> str:
    if total < 1024:
        return f"{total} B"
    if total < 1024**2:
        return f"{total / 1024:.1f} KB"
    if total < 1024**3:
        return f"{total / 1024**2:.1f} MB"
    return f"{total / 1024**3:.1f} GB"


def join_names(names: Sequence[str]) -> str:
    """「A、B 与 C」式的并列；只有一个时原样返回。"""
    if len(names) == 1:
        return names[0]
    return "、".join(names[:-1]) + " 与 " + names[-1]
