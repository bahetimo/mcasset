"""工作区差异分类：目标清单、状态记录与磁盘现状的三集合比对。

分类口径严格按契约「工作区模式的分类」：有记录、有目标、磁盘是否存在，
再加上 `stat` 短路后的 `missing` / `unchanged` / `modified`。无记录文件不读
内容，已改动文件也不再与目标哈希比较——本轮接受的内容校验降级。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TypeVar

from .. import paths
from .judge import physical
from .model import Record, TargetEntry
from .ranges import MINECRAFT_PREFIX

V = TypeVar("V")


@dataclass(frozen=True)
class WorkspaceStats:
    """工作区提示用的五项计数。"""

    modified: int  # N：有记录且已改动
    untracked: int  # M：无记录且磁盘存在
    untracked_target: int  # K：M 中与目标同路径
    removable: int  # R：有记录、目标无、磁盘未改动
    updatable: int  # U：有记录、目标有、磁盘未改动、哈希不同


@dataclass(frozen=True)
class WorkspaceDiff:
    """工作区比较结果；三个列表已按路径排序。"""

    only_workspace: tuple[str, ...]
    only_target: tuple[str, ...]
    changed: tuple[str, ...]
    same: int
    stats: WorkspaceStats


def _lookup(files: Mapping[str, V], *, full_paths: bool) -> dict[str, tuple[str, V]]:
    """按 match_key 建索引；同一键只保留排序后的第一条与原串。

    `full_paths=False` 表示输入是 `assets/minecraft/` 下的相对路径，统一补上
    前缀后再建索引，确保与目标 / 状态使用同一路径空间。
    """
    result: dict[str, tuple[str, V]] = {}
    for path in sorted(files):
        if full_paths:
            if not path.startswith(MINECRAFT_PREFIX):
                continue
            full = path
        else:
            full = path if path.startswith(MINECRAFT_PREFIX) else MINECRAFT_PREFIX + path
        key = paths.match_key(full)
        if key not in result:
            result[key] = (full, files[path])
    return result


def compare(
    target_files: Mapping[str, TargetEntry],
    records: Mapping[str, Record],
    disk: Mapping[str, str],
    root: str,
) -> WorkspaceDiff:
    """比较裁剪后的目标、状态记录与磁盘集合。"""
    targets = _lookup(target_files, full_paths=True)
    states = _lookup(records, full_paths=True)
    disks = _lookup(disk, full_paths=False)

    only_workspace: list[str] = []
    only_target: list[str] = []
    changed: list[str] = []
    same = 0
    modified = untracked = untracked_target = removable = updatable = 0

    for key in sorted(set(targets) | set(states) | set(disks)):
        target_item = targets.get(key)
        record_item = states.get(key)
        disk_item = disks.get(key)

        target_path = target_item[0] if target_item is not None else None
        target = target_item[1] if target_item is not None else None
        record_path = record_item[0] if record_item is not None else None
        record = record_item[1] if record_item is not None else None
        disk_path = disk_item[0] if disk_item is not None else None

        has_record = record is not None
        has_target = target is not None
        on_disk = disk_path is not None

        status: str | None = None
        if record is not None and record_path is not None:
            status, _ = physical(root, record_path, record)

        hash_same = bool(record is not None and target is not None and record.hash == target.hash)
        missing = (status == "missing") if has_record else (not on_disk)

        if not missing and not has_target:
            if record_path is not None:
                only_workspace.append(record_path)
            elif disk_path is not None:
                only_workspace.append(disk_path)
        elif has_target and missing and target_path is not None:
            only_target.append(target_path)
        elif (
            has_target
            and target_path is not None
            and (
                (has_record and (status == "modified" or (status == "unchanged" and not hash_same)))
                or (not has_record and on_disk)
            )
        ):
            changed.append(target_path)

        if has_record and status == "modified":
            modified += 1
        if not has_record and on_disk:
            untracked += 1
            if has_target:
                untracked_target += 1
        if has_record and not has_target and status == "unchanged":
            removable += 1
        if has_record and has_target and on_disk and status == "unchanged" and not hash_same:
            updatable += 1
        if has_record and has_target and status == "unchanged" and hash_same:
            same += 1

    stats = WorkspaceStats(
        modified=modified,
        untracked=untracked,
        untracked_target=untracked_target,
        removable=removable,
        updatable=updatable,
    )
    return WorkspaceDiff(
        only_workspace=tuple(sorted(only_workspace)),
        only_target=tuple(sorted(only_target)),
        changed=tuple(sorted(changed)),
        same=same,
        stats=stats,
    )
