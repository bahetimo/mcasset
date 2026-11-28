"""`cfg` 用例：校验仓库、扫描版本、把结果写进全局文件。"""

from __future__ import annotations

from dataclasses import dataclass, field

from .. import clock, paths, settings
from .. import repo as repo_mod
from ..errors import EXIT_INDEX_MISSING, McassetError
from ..repo import RepoScan, VersionRecord
from . import Aborted, Event, note, warn


@dataclass
class Outcome:
    target: str
    scan: RepoScan
    records: dict[str, VersionRecord]
    instance_sizes: dict[str, dict[str, int | None]]
    events: list[Event] = field(default_factory=list)


@dataclass
class Current:
    repo: str
    scan: RepoScan


def configure(raw_path: str) -> Outcome:
    target = paths.normalize(raw_path)
    repo_mod.validate(target)
    result = repo_mod.scan(target)
    records = result.versions

    events = [warn(item) for item in result.warnings]

    missing_index = [version for version, record in records.items() if record.index is None]
    for version in missing_index:
        tried = "、".join(records[version].index_error or []) or "（无候选）"
        events.append(warn(f"版本 {version} 找不到资源索引，已尝试 {tried}。"))
    if missing_index:
        events.append(note("该版本仍会出现在 mcasset list 中（索引列显示 -），但无法检出。"))

    if records and len(missing_index) == len(records):
        raise Aborted(
            events,
            McassetError(
                EXIT_INDEX_MISSING,
                "所有版本都找不到资源索引。",
                "请确认该目录是完整的 .minecraft 仓库，或在启动器中启动一次游戏后重试。",
            ),
        )

    scan = RepoScan(repo=target, scanned_at=clock.now_iso(), versions=records)
    settings.save_config(target)
    repo_mod.save_scan(scan)

    return Outcome(target, scan, records, result.instance_sizes, events)


def current() -> Current:
    cfg = settings.load_config()
    return Current(cfg.repo, repo_mod.load_scan())
