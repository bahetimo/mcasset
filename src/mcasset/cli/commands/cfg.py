"""`cfg`：校验仓库结构、扫描版本、写全局文件。"""

from __future__ import annotations

import argparse

from ... import config, paths
from ... import repo as repo_mod
from ...config import RepoScan
from ...errors import EXIT_INDEX_MISSING, EXIT_OK, McassetError
from .. import console
from ..render import cfg as render


def run(args: argparse.Namespace) -> int:
    if args.path is None:
        return show()
    return configure(args.path)


def configure(raw_path: str) -> int:
    target = paths.normalize(raw_path)
    repo_mod.validate(target)
    result = repo_mod.scan(target)
    records = result.versions

    for warning in result.warnings:
        console.warn(warning)

    missing_index = [version for version, record in records.items() if record.index is None]
    for version in missing_index:
        tried = "、".join(records[version].index_error or []) or "（无候选）"
        console.warn(f"版本 {version} 找不到资源索引，已尝试 {tried}。")
    if missing_index:
        console.note("该版本仍会出现在 mcasset list 中（索引列显示 -），但无法检出。")

    if records and len(missing_index) == len(records):
        raise McassetError(
            EXIT_INDEX_MISSING,
            "所有版本都找不到资源索引。",
            "请确认该目录是完整的 .minecraft 仓库，或在启动器中启动一次游戏后重试。",
        )

    scan = RepoScan(repo=target, scanned_at=config.now_iso(), versions=records)
    config.save_config(target)
    config.save_scan(scan)

    render.saved(target, scan)
    render.consistency(records, result.instance_sizes)
    return EXIT_OK


def show() -> int:
    cfg = config.load_config()
    scan = config.load_scan()
    render.show(cfg, scan)
    return EXIT_OK
