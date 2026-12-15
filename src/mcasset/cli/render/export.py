"""`export` 的输出：摘要、输出路径、范围提示、改动/缺失警告与共用索引提示。"""

from __future__ import annotations

from ... import paths
from ...app.export_model import Result
from ...text import omit_note, page, size_text
from .. import console
from .common import shared_index_line


def report(result: Result) -> None:
    if result.mode == "workspace":
        console.info(
            f"以当前工作区为源：{result.version}（{result.target_count} 条，索引 {result.index}）"
        )
    console.info(f"已导出 {len(result.sizes)} 个文件，耗时 {result.elapsed:.1f} 秒")

    if result.dry_run:
        console.info(
            f"预计输出：{paths.display(result.output)}（内容 {size_text(result.content_bytes)}）"
        )
    else:
        console.info(f"输出：{paths.display(result.output)}（{size_text(result.archive_bytes)}）")

    note = scope_note(result)
    if note:
        console.info(note)

    if result.mode == "repo" and result.scan is not None:
        line = shared_index_line(
            result.index,
            {name: record.index for name, record in result.scan.versions.items()},
        )
        if line:
            console.info(line)

    warn_changes(result)

    if result.dry_run:
        console.info("（预演，未写入任何文件）")


def scope_note(result: Result) -> str | None:
    """范围限定决定了包内内容，用一行话说清，避免用户以为导出漏了文件。"""
    scope = result.scope
    if scope.only and scope.exclude:
        return (
            f"注意：范围限定生效，导出内容只包含 {'、'.join(scope.only)} 内、"
            f"且不在 {'、'.join(scope.exclude)} 范围内的文件。"
        )
    if scope.only:
        return f"注意：范围限定生效，导出内容只包含 {'、'.join(scope.only)} 内的文件。"
    if scope.exclude:
        return f"注意：范围限定生效，导出内容已排除 {'、'.join(scope.exclude)} 范围内的文件。"
    return None


def warn_changes(result: Result) -> None:
    """先报告改动，再报告缺失；两类都走 stderr，跟在结果摘要之后。"""
    for items, message in (
        (result.modified, f"{len(result.modified)} 个文件已被修改，导出的是工作区当前内容："),
        (result.missing, f"{len(result.missing)} 个文件在工作区中缺失，已跳过："),
    ):
        if not items:
            continue
        visible, truncated = page(items, result.show_all)
        lines = [message]
        lines.extend(f"  {path}" for path in visible)
        if truncated:
            lines.append(omit_note(len(items)))
        console.warn("\n".join(lines))
