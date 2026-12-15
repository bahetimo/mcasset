"""`checkout` 的输出：摘要、范围说明、跳过警告与共用索引提示。"""

from __future__ import annotations

from ...app.checkout import Result
from ...text import omit_note, page, size_text
from .. import console
from .common import shared_index_line


def report(result: Result) -> None:
    plan = result.plan

    if result.state is None:
        console.info(
            f"已检出 {len(plan.writes)} 个文件，"
            f"共 {size_text(plan.required_bytes)}，耗时 {result.elapsed:.1f} 秒"
        )
    else:
        console.info(f"当前版本：{result.state.version} → {result.version}")
        console.info(
            f"新增 {plan.added} 个，更新 {plan.updated} 个，"
            f"移除 {plan.removed} 个，跳过 {plan.skipped} 个"
        )
        if plan.empty:
            console.info("没有需要处理的文件。")
        else:
            console.info(f"共 {size_text(plan.required_bytes)}，耗时 {result.elapsed:.1f} 秒")

    note = scope_note(result)
    if note:
        console.info(note)

    if result.covered:
        console.info(f"注意：接管目录，{result.covered} 个既有文件已被目标内容覆盖。")

    warn_skips(result)

    line = shared_index_line(
        result.index,
        {name: record.index for name, record in result.scan.versions.items()},
    )
    if line:
        console.info(line)

    if result.dry_run:
        console.info("（预演，未写入任何文件）")


def scope_note(result: Result) -> str | None:
    """范围限定决定了工作区内容，用一行话说清这件事，避免「删掉一万个文件」毫无交代。"""
    scope = result.scope
    if scope.only and scope.exclude:
        return (
            f"注意：范围限定生效，工作区只保留 {'、'.join(scope.only)} 内、"
            f"且不在 {'、'.join(scope.exclude)} 范围内的文件。"
        )
    if scope.only:
        return f"注意：范围限定生效，工作区只保留 {'、'.join(scope.only)} 内的文件。"
    if scope.exclude:
        return f"注意：范围限定生效，工作区已移除 {'、'.join(scope.exclude)} 范围内的文件。"
    return None


def warn_skips(result: Result) -> None:
    """按「本来要覆盖」与「本来要删除」分开报告，两种处置方式不同。"""
    plan = result.plan
    if not plan.skips:
        return

    kept = [path for path in plan.skips if path in result.target]
    dropped = [path for path in plan.skips if path not in result.target]
    for items, verb, action in (
        (kept, "未覆盖", "如需覆盖"),
        (dropped, "未删除", "如需删除"),
    ):
        if not items:
            continue
        visible, truncated = page(items, result.show_all)
        lines = [f"{len(items)} 个文件已被修改，{verb}："]
        lines.extend(f"  {path}" for path in visible)
        if truncated:
            lines.append(omit_note(len(items)))
        lines.append(f"{action}，加 --force 重新执行。")
        console.warn("\n".join(lines))
