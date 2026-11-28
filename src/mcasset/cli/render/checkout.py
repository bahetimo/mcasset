"""`checkout` 的输出：进度提示之外的摘要、范围说明、跳过警告与共用索引提示。"""

from __future__ import annotations

import argparse
import time
from dataclasses import dataclass

from ... import manifest, workspace
from ...config import RepoScan
from ...order import natural_key
from ...text import join_names, omit_note, page, size_text
from .. import console


@dataclass
class Run:
    """一次 checkout 的上下文，供渲染阶段使用。"""

    args: argparse.Namespace
    state: workspace.State | None
    version: str
    index: str
    scan: RepoScan
    scope: manifest.Scope
    target: dict[str, manifest.Entry]
    plan: workspace.Plan
    started: float
    covered: int = 0


def report(run: Run) -> None:
    elapsed = time.perf_counter() - run.started
    plan = run.plan

    if run.state is None:
        print(
            f"已检出 {len(plan.writes)} 个文件，"
            f"共 {size_text(plan.required_bytes)}，耗时 {elapsed:.1f} 秒"
        )
    else:
        print(f"当前版本：{run.state.version} → {run.version}")
        print(
            f"新增 {plan.added} 个，更新 {plan.updated} 个，"
            f"移除 {plan.removed} 个，跳过 {plan.skipped} 个"
        )
        if plan.empty:
            print("没有需要处理的文件。")
        else:
            print(f"共 {size_text(plan.required_bytes)}，耗时 {elapsed:.1f} 秒")

    note = scope_note(run.scope)
    if note:
        print(note)

    if run.covered:
        print(f"注意：接管目录，{run.covered} 个既有文件已被目标内容覆盖。")

    warn_skips(run.args, plan, run.target)

    line = shared_index_line(run.scan, run.index)
    if line:
        print(line)

    if run.args.dry_run:
        print("（预演，未写入任何文件）")


def scope_note(scope: manifest.Scope) -> str | None:
    """范围限定决定了工作区内容，用一行话说清这件事，避免「删掉一万个文件」毫无交代。"""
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


def warn_skips(
    args: argparse.Namespace,
    plan: workspace.Plan,
    target: dict[str, manifest.Entry],
) -> None:
    """按「本来要覆盖」与「本来要删除」分开报告，两种处置方式不同。"""
    if not plan.skips:
        return

    kept = [path for path in plan.skips if path in target]
    dropped = [path for path in plan.skips if path not in target]
    for items, verb, action in (
        (kept, "未覆盖", "如需覆盖"),
        (dropped, "未删除", "如需删除"),
    ):
        if not items:
            continue
        visible, truncated = page(items, args.all)
        lines = [f"{len(items)} 个文件已被修改，{verb}："]
        lines.extend(f"  {path}" for path in visible)
        if truncated:
            lines.append(omit_note(len(items)))
        lines.append(f"{action}，加 --force 重新执行。")
        console.warn("\n".join(lines))


def shared_index_line(scan: RepoScan, index: str) -> str | None:
    peers = sorted(
        (name for name, record in scan.versions.items() if record.index == index),
        key=lambda item: (natural_key(item), item),
    )
    if len(peers) < 2:
        return None
    if len(peers) <= 5:
        return f"注意：{join_names(peers)} 使用同一资源索引（{index}），产出完全相同。"
    return f"注意：索引 {index} 被 {len(peers)} 个版本共用（{'、'.join(peers[:3])} 等），产出完全相同。"


def candidates_text(items: list[str], show_all: bool) -> str:
    """错误提示里列举候选版本，与列表输出共用同一截断规则。"""
    ordered = sorted(items, key=lambda item: (natural_key(item), item))
    visible, truncated = page(ordered, show_all)
    lines = [f"  {item}" for item in visible]
    if truncated:
        lines.append(f"  {omit_note(len(ordered))}")
    return "\n".join(lines)


__all__ = [
    "Run",
    "candidates_text",
    "report",
    "scope_note",
    "shared_index_line",
    "warn_skips",
]
