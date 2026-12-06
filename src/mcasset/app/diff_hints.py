"""由差异集合生成跨 1.13 的目录改名提示。

不按版本号判断，只看差异证据：旧目录与新目录的路径是否分别出现在两侧的
差异集合里。这样 1.12.2 → 1.20.1 会提示，单独比较同代版本则不会。
"""

from __future__ import annotations

from collections.abc import Iterable

_RENAMES = (
    (
        "assets/minecraft/textures/blocks/",
        "assets/minecraft/textures/block/",
        "textures/blocks",
        "textures/block",
    ),
    (
        "assets/minecraft/textures/items/",
        "assets/minecraft/textures/item/",
        "textures/items",
        "textures/item",
    ),
)


def rename_hints(
    only_left: Iterable[str],
    only_right: Iterable[str],
    changed: Iterable[str],
) -> tuple[str, ...]:
    """返回按 blocks、items 顺序排列的提示行。"""
    left = set(only_left) | set(changed)
    right = set(only_right) | set(changed)
    notes: list[str] = []
    for old_prefix, new_prefix, old_label, new_label in _RENAMES:
        old_count = sum(1 for path in left if path.startswith(old_prefix))
        new_count = sum(1 for path in right if path.startswith(new_prefix))
        if old_count and new_count:
            notes.append(
                f"注意：检测到 1.13 纹理目录改名：{old_label}（旧）{old_count} 条，"
                f"{new_label}（新）{new_count} 条；两侧对应条目可能对应同一批资源。"
            )
    return tuple(notes)
