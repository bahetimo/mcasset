"""展示排序：自然序。

只影响输出顺序，不参与任何判定。数字段按数值比较，非数字段按 Unicode 码位
比较；同一位置块类型不同时数字段在前。索引为 None 时排在最后。原串作为
兜底键，保证自然序相等时结果仍确定，不依赖文件枚举顺序。
"""

from __future__ import annotations

import re

_CHUNK = re.compile(r"\d+|\D+")


def natural_key(text: str) -> tuple[tuple[int, object], ...]:
    """把文本切成数字段与非数字段，数字段转成整数参与比较。"""
    key: list[tuple[int, object]] = []
    for chunk in _CHUNK.findall(text):
        if chunk.isdecimal():
            key.append((0, int(chunk)))
        else:
            key.append((1, chunk))
    return tuple(key)


def version_order(index: str | None, version: str) -> tuple[object, ...]:
    """索引自然序（None 最后）→ 版本自然序；原串兜底保证确定性。"""
    raw_index = index or ""
    return (
        index is None,
        natural_key(raw_index),
        raw_index,
        natural_key(version),
        version,
    )
