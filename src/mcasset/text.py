"""展示用的文本规则：截断、体积、并列连接。

契约把「超过 20 行就截断」定为全局规则（见 `docs/contract/README.md` 的「通用约定」），
实现只此一处——散在每处各写一遍，改口径时必然漏掉几处。
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TypeVar

from .order import natural_key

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


def candidates_text(items: Sequence[str], show_all: bool) -> str:
    """错误提示里列举候选版本，与列表输出共用同一截断规则。"""
    ordered = sorted(items, key=lambda item: (natural_key(item), item))
    visible, truncated = page(ordered, show_all)
    lines = [f"  {item}" for item in visible]
    if truncated:
        lines.append(f"  {omit_note(len(ordered))}")
    return "\n".join(lines)


def join_names(names: Sequence[str]) -> str:
    """「A、B 与 C」式的并列；只有一个时原样返回。"""
    if len(names) == 1:
        return names[0]
    return "、".join(names[:-1]) + " 与 " + names[-1]
