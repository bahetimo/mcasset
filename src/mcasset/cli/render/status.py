"""`status` 的文本输出：五行摘要与已修改 / 缺失列表。"""

from __future__ import annotations

from ... import paths, text
from ...app.status import Result
from .. import console


def report(result: Result) -> None:
    state = result.state
    audit = result.report
    console.info(f"工作区：{paths.display(result.root)}")
    console.info(f"仓库：{paths.display(state.repo)}")
    console.info(f"快照版本：{state.version}（索引 {state.index}）")
    console.info(f"检出时间：{state.checked_out_at}")
    modified = len(audit.modified)
    missing = len(audit.missing)
    console.info(f"文件：{audit.total} 个，其中 {modified} 个已修改、{missing} 个缺失")
    _list("已修改的文件", audit.modified, result.show_all)
    _list("缺失的文件", audit.missing, result.show_all)


def _list(title: str, items: tuple[str, ...], show_all: bool) -> None:
    if not items:
        return
    console.info(f"{title}：")
    visible, truncated = text.page(items, show_all)
    for path in visible:
        console.info(f"  {path}")
    if truncated:
        console.info(f"  {text.omit_note(len(items))}")
