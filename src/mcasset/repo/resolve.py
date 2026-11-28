"""版本解析：把用户输入映射到版本号，不做任何文件读写。

候选不做排序，按输入顺序返回——排序属展示，不属解析。
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Match:
    """版本解析结果。`kind` 为 `found` 时 `version` 有值，否则看 `candidates`。"""

    kind: str
    version: str | None = None
    candidates: list[str] = field(default_factory=list)


def normalize_version(text: str) -> str:
    """去首尾空白，再去掉一个 `v`/`V` 前缀。"""
    value = text.strip()
    if value[:1] in ("v", "V"):
        value = value[1:]
    return value


def resolve(text: str, index_of: dict[str, str | None]) -> Match:
    """把用户输入映射到版本号，不做任何文件读写。

    候选不做排序，按输入顺序返回——排序属展示，不属解析。
    """
    wanted = normalize_version(text)
    if not wanted:
        return Match("missing", candidates=list(index_of))

    if wanted in index_of:
        return Match("found", version=wanted)

    by_index = [
        version for version, index in index_of.items() if index is not None and index == wanted
    ]
    if len(by_index) == 1:
        return Match("found", version=by_index[0])
    if len(by_index) > 1:
        return Match("ambiguous", candidates=by_index)

    by_prefix = [version for version in index_of if version.startswith(wanted)]
    if len(by_prefix) == 1:
        return Match("found", version=by_prefix[0])
    if len(by_prefix) > 1:
        return Match("ambiguous", candidates=by_prefix)

    return Match("missing", candidates=list(index_of))
