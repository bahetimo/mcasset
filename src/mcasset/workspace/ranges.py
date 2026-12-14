"""工作区范围推断：从状态记录还原子包与顶层文件，并裁剪目标清单。

状态文件不记录原始 `--only` / `--exclude`，因此推断只到 `assets/minecraft/`
下的直接子目录（子包）。子包内部不再拆分；需要更精确的范围时由用户显式给
`--only`。`assets/minecraft/` 下的直接文件（如 `sounds.json`）不属于任何
子包，按精确路径保留。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TypeVar

from .. import paths, walk

MINECRAFT_PREFIX = paths.MINECRAFT_PREFIX

T = TypeVar("T")


def _dedupe_case(names: set[str]) -> tuple[str, ...]:
    """同一 case-key 只保留一条，返回按 Unicode 码位排序的原串。"""
    groups: dict[str, list[str]] = {}
    for name in names:
        groups.setdefault(paths.match_key(name), []).append(name)
    kept = [min(group, key=lambda item: (len(item), item)) for group in groups.values()]
    return tuple(sorted(kept))


@dataclass(frozen=True)
class SubpackageSelection:
    """推断出的范围：子包与顶层文件各一组。"""

    subpackages: tuple[str, ...] = ()
    top_files: tuple[str, ...] = ()
    subpackage_keys: frozenset[str] = field(default_factory=frozenset)
    top_keys: frozenset[str] = field(default_factory=frozenset)

    @property
    def empty(self) -> bool:
        return not (self.subpackages or self.top_files)

    @property
    def ranges(self) -> tuple[str, ...]:
        return tuple(sorted((*self.subpackages, *self.top_files)))

    def includes(self, path: str) -> bool:
        """判断清单路径是否落在推断范围内。"""
        if not path.startswith(MINECRAFT_PREFIX):
            return False
        relative = path[len(MINECRAFT_PREFIX) :]
        if "/" in relative:
            return paths.match_key(relative.split("/", 1)[0]) in self.subpackage_keys
        return paths.match_key(relative) in self.top_keys

    def clip_target(
        self, target_files: Mapping[str, T], disk: Mapping[str, object]
    ) -> dict[str, T]:
        """保留子包 / 顶层文件，以及范围外但与磁盘完全同路径的条目。"""
        disk_keys = {paths.match_key(item) for item in disk}
        result: dict[str, T] = {}
        for path, entry in target_files.items():
            if not path.startswith(MINECRAFT_PREFIX):
                continue
            relative = path[len(MINECRAFT_PREFIX) :]
            if self.includes(path) or paths.match_key(relative) in disk_keys:
                result[path] = entry
        return result

    def covers_all(self, target_files: Mapping[str, object]) -> bool:
        """目标清单中所有可见路径是否都在推断范围内。"""
        return all(
            self.includes(path) for path in target_files if path.startswith(MINECRAFT_PREFIX)
        )


def infer_subpackages(records: Mapping[str, object]) -> SubpackageSelection:
    """从状态记录推断子包与顶层文件；没有可见记录时返回空选择。"""
    subpackages: set[str] = set()
    top_files: set[str] = set()
    for path in records:
        if not path.startswith(MINECRAFT_PREFIX):
            continue
        relative = path[len(MINECRAFT_PREFIX) :]
        if not relative:
            continue
        if "/" in relative:
            subpackages.add(relative.split("/", 1)[0])
        else:
            top_files.add(relative)

    subpackage_names = _dedupe_case(subpackages)
    top_names = _dedupe_case(top_files)
    return SubpackageSelection(
        subpackages=subpackage_names,
        top_files=top_names,
        subpackage_keys=frozenset(paths.match_key(item) for item in subpackage_names),
        top_keys=frozenset(paths.match_key(item) for item in top_names),
    )


def scan_disk(root: str) -> dict[str, str]:
    """扫描 `<root>/assets/minecraft/`，返回相对路径 → 实际路径。

    同一 case-key 只保留排序后的第一条；目录与空目录不返回。
    """
    base = paths.join(root, MINECRAFT_PREFIX)
    result: dict[str, str] = {}
    for relative in walk.iter_files(base):
        key = paths.match_key(relative)
        if key in result:
            continue
        result[relative] = paths.join(base, relative)
    return result
