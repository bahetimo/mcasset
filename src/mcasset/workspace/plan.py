"""检出计划：把「目标集合」与「状态 + 磁盘现状」合成八类动作。"""

from __future__ import annotations

from collections.abc import Mapping

from .. import paths
from .judge import physical
from .model import Plan, Record, State, TargetEntry, Write


def plan(
    target: Mapping[str, TargetEntry],
    state: State | None,
    root: str,
    *,
    force: bool = False,
) -> Plan:
    """把「目标集合」与「状态 + 磁盘现状」合成 8 类动作。

    `target` 已按范围裁剪，它就是「这个目录应该包含的内容」。因此不在目标里的
    记录一律是移除候选——包括被范围裁掉的那些，这样目录不会变成多次范围检出
    的叠加。用户自建文件没有记录，照旧归「忽略」。
    """
    records = state.files if state is not None else {}
    result = Plan()

    for path in sorted(target):
        entry = target[path]
        record = records.get(path)
        if record is None:
            result.writes.append(Write(path, entry, "add"))
            continue

        status, current = physical(root, path, record)
        result.refreshed = result.refreshed or current is not record

        if entry.hash == record.hash:
            if status == "missing":
                result.writes.append(Write(path, entry, "add"))
            elif status == "unchanged":
                result.kept[path] = current
            elif force:
                result.writes.append(Write(path, entry, "update"))
            else:
                result.skips.append(path)
        elif status == "modified" and not force:
            result.skips.append(path)
        else:
            result.writes.append(Write(path, entry, "update"))

    for path in sorted(item for item in records if item not in target):
        record = records[path]
        status, current = physical(root, path, record)
        result.refreshed = result.refreshed or current is not record

        if status == "missing":
            result.drops.append(path)
        elif status == "modified" and not force:
            result.skips.append(path)
        else:
            result.removes.append(path)

    result.added = sum(1 for write in result.writes if write.kind == "add")
    result.updated = sum(1 for write in result.writes if write.kind == "update")
    result.removed = len(result.removes)
    result.skipped = len(result.skips)
    return result


def next_state(
    old: State | None,
    result: Plan,
    stats: Mapping[str, tuple[int, int]],
    *,
    repo: str,
    version: str,
    index: str,
    checked_out_at: str,
) -> State:
    """把本次结果并进状态。

    每条旧记录必定落入「保留 / 跳过 / 写入 / 移除 / 清理」之一，所以新状态从空
    字典起算即可，不需要再按范围保留一批。
    """
    files: dict[str, Record] = dict(result.kept)

    # 跳过是「不动」：记录必须原样留存，否则下次执行会把它当成初次写入而覆盖
    for path in result.skips:
        record = old.files.get(path) if old is not None else None
        if record is not None:
            files[path] = record

    for write in result.writes:
        size, mtime_ns = stats[write.path]
        files[write.path] = Record(write.entry.hash, size, mtime_ns)

    for path in result.removes:
        files.pop(path, None)
    for path in result.drops:
        files.pop(path, None)

    return State(
        repo=paths.normalize(repo),
        version=version,
        index=index,
        checked_out_at=checked_out_at,
        files=files,
    )
