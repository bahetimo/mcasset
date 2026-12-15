"""`clean` 的文本输出：摘要、`.mcasset/` 去向与两类列表。

第一屏是结果，随后是 `.mcasset/` 的处置与强制删除说明；跳过列表走 stderr，
因为那部分要用户决定——已做的事在前，待决定的事在后。
"""

from __future__ import annotations

from ...app.clean import MarkerOutcome, Result
from ...text import omit_note, page, size_text
from .. import console


def report(result: Result) -> None:
    if result.residual:
        _residual(result)
        return

    state = result.state
    cleaning = result.cleaning
    if state is None or cleaning is None:
        return

    console.info(f"清理快照：{state.version}（索引 {state.index}）")

    verb = "将删除" if result.dry_run else "已删除"
    if cleaning.empty:
        console.info("没有需要处理的文件。")
    else:
        console.info(
            f"{verb} {len(cleaning.deleted)} 个，"
            f"强制删除 {len(cleaning.forced)} 个，"
            f"跳过 {len(cleaning.skipped)} 个，"
            f"缺失 {len(cleaning.missing)} 个"
        )
        if cleaning.size:
            released = "将释放" if result.dry_run else "释放"
            console.info(f"{released} {size_text(cleaning.size)}，耗时 {result.elapsed:.1f} 秒")

    _marker(result.marker, result.dry_run)

    if cleaning.forced:
        _forced(cleaning.forced, result.show_all, result.dry_run)

    if cleaning.skipped:
        _skipped(cleaning.skipped, result.show_all)

    if result.dry_run:
        console.info("（预演，未删除任何文件）")


def _marker(marker: MarkerOutcome | None, dry_run: bool) -> None:
    """`.mcasset/` 比资源文件更值得说清：用户可能以为快照记录还留着。"""
    if marker is None:
        return
    if marker.marker_removed:
        verb = "将删除" if dry_run else "已删除"
        console.info(f"注意：{verb} .mcasset/，该目录不再受本工具管理。")
    else:
        console.info("注意：.mcasset/ 里还有其他内容，目录标记保留。")


def _forced(items: tuple[str, ...], show_all: bool, dry_run: bool) -> None:
    verb = "将随 --force 删除" if dry_run else "已随 --force 删除"
    visible, truncated = page(items, show_all)
    lines = [f"注意：{len(items)} 个被修改过的文件{verb}："]
    lines.extend(f"  {path}" for path in visible)
    if truncated:
        lines.append(omit_note(len(items)))
    console.info("\n".join(lines))


def _skipped(items: tuple[str, ...], show_all: bool) -> None:
    visible, truncated = page(items, show_all)
    lines = [f"{len(items)} 个文件已被修改，未删除："]
    lines.extend(f"  {path}" for path in visible)
    if truncated:
        lines.append(omit_note(len(items)))
    lines.append("如需删除，加 --force 重新执行。")
    console.warn("\n".join(lines))


def _residual(result: Result) -> None:
    """`.mcasset/` 在、状态记录不在：只说清范围，不猜哪些文件是工具写的。"""
    marker = result.marker
    verb = "将删除" if result.dry_run else "已删除"
    lines = ["当前目录的检出未完成（存在 .mcasset/，但没有状态记录）。"]
    if marker is not None and marker.marker_removed:
        lines.append(f"{verb}残留的 .mcasset/；没有状态记录的资源文件未被清理。")
    elif marker is not None and marker.state_removed:
        lines.append(
            f"{verb}残留的状态记录；.mcasset/ 里还有其他内容，目录标记保留，"
            "没有状态记录的资源文件未被清理。"
        )
    else:
        lines.append("`.mcasset/` 里还有其他内容，目录标记保留；没有状态记录的资源文件未被清理。")
    lines.append("如需清空，请手工删除本目录内容。")
    console.warn("\n".join(lines))
