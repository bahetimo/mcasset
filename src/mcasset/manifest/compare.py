"""清单比较：两份清单按路径与内容哈希求差集。

只比较 `assets/minecraft/` 下的条目；路径是身份，哈希是内容身份。
`size` 与 `source` 不参与分类——同一内容从 jar 或 objects 来都算相同。
"""

from __future__ import annotations

from dataclasses import dataclass

from ..repo import ASSETS_PREFIX
from .model import Entry, Manifest


@dataclass(frozen=True)
class ManifestDiff:
    """两版本比较结果；列表均已按路径排序。"""

    only_a: tuple[str, ...]
    only_b: tuple[str, ...]
    changed: tuple[str, ...]
    same: int


def _visible(files: dict[str, Entry]) -> dict[str, Entry]:
    return {path: entry for path, entry in files.items() if path.startswith(ASSETS_PREFIX)}


def compare(a: Manifest, b: Manifest) -> ManifestDiff:
    """比较两份清单，只保留 `assets/minecraft/` 下的路径。"""
    left = _visible(a.files)
    right = _visible(b.files)

    only_a = tuple(sorted(path for path in left if path not in right))
    only_b = tuple(sorted(path for path in right if path not in left))
    changed = tuple(
        sorted(path for path in left.keys() & right.keys() if left[path].hash != right[path].hash)
    )
    same = sum(1 for path in left.keys() & right.keys() if left[path].hash == right[path].hash)
    return ManifestDiff(only_a=only_a, only_b=only_b, changed=changed, same=same)
