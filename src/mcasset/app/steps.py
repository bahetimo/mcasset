"""检出流水线里的判定步骤：版本、实例、目录、索引漂移。

这些步骤各自只回答一个问题，串起来才是流水线；单独拿出来也让「顺序」在
`checkout.run` 里读起来是一行一行的。
"""

from __future__ import annotations

from datetime import datetime

from .. import paths, workspace
from .. import repo as repo_mod
from ..errors import (
    EXIT_DIR_CONFLICT,
    EXIT_INSTANCE_REQUIRED,
    EXIT_VERSION_NOT_FOUND,
    McassetError,
)
from ..repo import RepoScan, VersionRecord
from ..text import candidates_text
from . import Event, warn


def resolve_version(wanted: str, show_all: bool, scan: RepoScan) -> str:
    if not scan.versions:
        raise McassetError(
            EXIT_VERSION_NOT_FOUND,
            "扫描结果里没有任何版本。",
            "请先执行 mcasset cfg <仓库路径> 扫描仓库。",
        )

    match = repo_mod.resolve(wanted, {name: record.index for name, record in scan.versions.items()})
    if match.kind == "found" and match.version is not None:
        return match.version

    if match.kind == "ambiguous":
        raise McassetError(
            EXIT_VERSION_NOT_FOUND,
            f'版本 "{wanted}" 匹配到 {len(match.candidates)} 个候选，无法确定。',
            "请写出完整版本号：\n" + candidates_text(match.candidates, show_all),
        )

    hint = "可用版本：\n" + candidates_text(match.candidates, show_all)
    if scan_expired(scan):
        hint += "\n扫描结果可能已过期，可重新执行 mcasset cfg 刷新。"
    raise McassetError(
        EXIT_VERSION_NOT_FOUND,
        f'版本 "{wanted}" 未找到。',
        hint,
    )


def scan_expired(scan: RepoScan) -> bool:
    try:
        moment = datetime.fromisoformat(scan.scanned_at)
    except (TypeError, ValueError):
        return False
    now = datetime.now(moment.tzinfo) if moment.tzinfo else datetime.now()
    return (now - moment).total_seconds() > 7 * 24 * 3600


def pick_instance(
    instance: str | None,
    version: str,
    record: VersionRecord,
    *,
    flag: str = "--instance",
) -> str:
    if instance is not None:
        if instance not in record.instances:
            raise McassetError(
                EXIT_INSTANCE_REQUIRED,
                f"版本 {version} 没有名为 {instance} 的实例。",
                "可用实例：" + "、".join(record.instances) + "。",
            )
        return instance

    if not record.consistent:
        raise McassetError(
            EXIT_INSTANCE_REQUIRED,
            f"版本 {version} 有 {len(record.instances)} 个实例且不一致"
            f"（{record.reason or '原因未知'}），无法确定使用哪个。",
            f"请用 {flag} 指定：" + "、".join(record.instances) + "。",
        )
    return record.selected


def guard_dir(
    adopt: bool,
    status: workspace.DirStatus,
    state: workspace.State | None,
    root: str,
) -> None:
    if status is workspace.DirStatus.REPO_MISMATCH:
        where = state.repo if state is not None else "（未知）"
        raise McassetError(
            EXIT_DIR_CONFLICT,
            f"该目录的快照属于另一个仓库：{paths.display(where)}。",
            "请换一个空目录，或删除 .mcasset/ 后重新检出。",
        )
    if status is workspace.DirStatus.FOREIGN and not adopt:
        raise McassetError(
            EXIT_DIR_CONFLICT,
            f"当前目录已有 {workspace.content_count(root)} 项内容，且没有本工具的快照记录。",
            "请换一个空目录，或加 --adopt 接管该目录（既有文件不会被删除）。",
        )


def note_index_drift(
    events: list[Event],
    record: VersionRecord,
    version: str,
    index: str,
    action: str = "检出",
) -> None:
    """扫描缓存的索引与实际解析不一致时提示，但始终用当前解析结果。"""
    if record.index == index:
        return
    if record.index is None:
        first = f"扫描结果中版本 {version} 缺少资源索引，本次按当前解析结果（{index}）{action}。"
    else:
        first = (
            f"版本 {version} 的索引与扫描结果不一致"
            f"（扫描为 {record.index}，当前为 {index}），按当前结果{action}。"
        )
    events.append(warn(first + "\n扫描结果可能已过期，可重新执行 mcasset cfg 刷新。"))
