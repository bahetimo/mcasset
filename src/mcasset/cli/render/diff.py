"""`diff` 的输出：比较头、计数、范围提示、工作区提示与三类列表。"""

from __future__ import annotations

from ...app.diff_model import DiffResult
from ...text import omit_note, page
from .. import console


def report(result: DiffResult) -> None:
    if result.mode == "versions":
        console.info(
            f"比较：{result.left}（索引 {result.left_index}）"
            f"→ {result.right}（索引 {result.right_index}）"
        )
        console.info(f"仅 {result.left} 有：{len(result.only_left)} 个")
        console.info(f"仅 {result.right} 有：{len(result.only_right)} 个")
        console.info(f"两侧同名但内容不同：{len(result.changed)} 个")
        console.info(f"两侧相同：{result.same} 个")
    else:
        console.info(f"比较：{result.left}→ {result.right}（索引 {result.right_index}）")
        console.info(f"仅工作区有：{len(result.only_left)} 个")
        console.info(f"仅 {result.right} 有：{len(result.only_right)} 个")
        console.info(f"同名但内容不同：{len(result.changed)} 个")
        console.info(f"工作区与版本相同：{result.same} 个")

    console.info(f"耗时 {result.elapsed:.1f} 秒")

    note = range_note(result)
    if note:
        console.info(note)

    if result.mode == "workspace":
        for line in workspace_notes(result):
            console.info(line)

    if result.mode == "versions" and result.same_index:
        console.info(
            f"注意：两个版本使用同一资源索引（{result.left_index}），"
            "索引资源相同；jar 内资源可能不同。"
        )

    for line in result.rename_notes:
        console.info(line)

    print_lists(result)


def range_note(result: DiffResult) -> str | None:
    only = "、".join(result.scope_only)
    exclude = "、".join(result.scope_exclude)
    if only and exclude:
        return f"注意：范围限定生效，只比较 {only} 内、且不在 {exclude} 范围内的文件。"
    if only:
        return f"注意：范围限定生效，只比较 {only} 内的文件。"
    if exclude:
        return f"注意：范围限定生效，已排除 {exclude} 范围内的文件。"
    if result.fallback_full:
        return "注意：工作区没有文件记录，按全量目标比较。"
    if result.inferred_ranges and not result.covers_all:
        return (
            "注意：工作区未显式指定范围，目标侧只比较工作区已有范围："
            f"{ranges_text(result.inferred_ranges)}。"
        )
    return None


def ranges_text(ranges: tuple[str, ...]) -> str:
    visible = ranges[:5]
    text = "、".join(visible)
    if len(ranges) > len(visible):
        return f"{text} 等 {len(ranges)} 个范围"
    return text


def workspace_notes(result: DiffResult) -> tuple[str, ...]:
    stats = result.stats
    if stats is None:
        return ()
    notes: list[str] = []
    if stats.modified:
        notes.append(f"注意：工作区侧 {stats.modified} 个文件已改动，检出时默认保留。")
    if stats.untracked:
        if stats.untracked_target:
            notes.append(
                f"注意：{stats.untracked} 个文件没有快照记录，检出时不会被删除；"
                f"其中 {stats.untracked_target} 个与目标同路径，会被覆盖。"
            )
        else:
            notes.append(f"注意：{stats.untracked} 个文件没有快照记录，检出时不会被删除。")
    if stats.removable:
        notes.append(
            f"注意：仅工作区有的文件中，{stats.removable} 个有快照记录且未改动，检出时会移除。"
        )
    if stats.updatable:
        notes.append(f"注意：同名但内容不同的文件中，{stats.updatable} 个未改动，检出时会更新。")
    return tuple(notes)


def print_lists(result: DiffResult) -> None:
    if result.mode == "versions":
        groups = (
            (result.only_left, f"仅 {result.left} 有："),
            (result.only_right, f"仅 {result.right} 有："),
            (result.changed, "两侧同名但内容不同："),
        )
    else:
        groups = (
            (result.only_left, "仅工作区有："),
            (result.only_right, f"仅 {result.right} 有："),
            (result.changed, "同名但内容不同："),
        )
    for items, title in groups:
        if not items:
            continue
        console.info(title)
        visible, truncated = page(items, result.show_all)
        for path in visible:
            console.info(f"  {path}")
        if truncated:
            console.info(f"  {omit_note(len(items))}")
