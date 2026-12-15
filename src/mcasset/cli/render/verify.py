"""`verify` 的输出：单份清单与 `--total` 汇总，以及结果之后的警告。"""

from __future__ import annotations

from ... import paths
from ...app.verify_model import Report, Result, Unreadable
from ...text import omit_note, page
from .. import console


def report(result: Result) -> None:
    if result.mode == "single":
        assert result.report is not None
        _single(result.report, result.show_all)
        warnings = result.report.warnings
    else:
        _total(result)
        warnings = tuple(
            warning
            for item in result.items
            if isinstance(item, Report)
            for warning in item.warnings
        )
    for warning in warnings:
        console.warn(warning)


def _heading(report: Report) -> None:
    console.info(
        f"校验清单：{report.version}（索引 {report.index}，"
        f"来源 {report.jar_source}，{report.total} 条）"
    )


def _single(report: Report, show_all: bool) -> None:
    _heading(report)
    if not report.has_issues:
        console.info(f"引用完好：{report.total} 条")
        return
    _paths("缺失", report.missing, show_all, "", "  ")
    _paths("体积不符", report.size_mismatch, show_all, "", "  ")
    if report.unverifiable:
        console.info(
            f"无法校验 {report.unverifiable} 条：{report.unverifiable_note or '版本 jar 不存在'}"
        )


def _total(result: Result) -> None:
    if not result.items:
        console.info("没有清单缓存。")
        return
    repo_text = paths.display(result.repo) if result.repo is not None else ""
    console.info(f"校验全部清单缓存：{len(result.items)} 份（仓库 {repo_text}）")
    for item in result.items:
        if isinstance(item, Unreadable):
            console.info(f"{item.label}：无法读取：{item.reason}")
        else:
            _total_line(item, result.show_all)

    ok = sum(1 for item in result.items if isinstance(item, Report) and not item.has_issues)
    bad = sum(1 for item in result.items if isinstance(item, Report) and item.has_issues)
    unreadable = sum(1 for item in result.items if isinstance(item, Unreadable))
    console.info(
        f"汇总：{len(result.items)} 份清单，{ok} 份引用完好，"
        f"{bad} 份有问题，{unreadable} 份无法读取"
    )


def _total_line(report: Report, show_all: bool) -> None:
    if not report.has_issues:
        console.info(f"{report.version}：引用完好（{report.total} 条）")
        return

    parts: list[str] = []
    if report.missing:
        parts.append(f"缺失 {len(report.missing)} 条")
    if report.size_mismatch:
        parts.append(f"体积不符 {len(report.size_mismatch)} 条")
    if report.unverifiable:
        parts.append(f"无法校验 {report.unverifiable} 条")
    console.info(f"{report.version}：{'、'.join(parts)}（{report.total} 条）")

    _paths("缺失", report.missing, show_all, "  ", "    ", with_count=False)
    _paths("体积不符", report.size_mismatch, show_all, "  ", "    ", with_count=False)
    if report.unverifiable:
        console.info(
            f"  无法校验 {report.unverifiable} 条：{report.unverifiable_note or '版本 jar 不存在'}"
        )


def _paths(
    title: str,
    items: tuple[str, ...],
    show_all: bool,
    title_indent: str,
    path_indent: str,
    *,
    with_count: bool = True,
) -> None:
    if not items:
        return
    suffix = f" {len(items)} 条：" if with_count else "："
    console.info(f"{title_indent}{title}{suffix}")
    visible, truncated = page(items, show_all)
    for path in visible:
        console.info(f"{path_indent}{path}")
    if truncated:
        console.info(f"{path_indent}{omit_note(len(items))}")
