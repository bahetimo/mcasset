"""`list` 的输出：表格、分组、JSON 与注意行。"""

from __future__ import annotations

import json

from ... import order, settings
from ...app.list import Listing, VersionRecord
from ...text import PAGE_SIZE, omit_note, page
from .. import console


def json_view(listing: Listing) -> None:
    versions: list[dict[str, object]] = []
    for version, record in listing.entries:
        item: dict[str, object] = {
            "version": version,
            "index": record.index,
            "instances": len(record.instances),
            "consistent": record.consistent,
        }
        if not record.consistent:
            item["reason"] = record.reason
        if record.index is None:
            item["index_error"] = list(record.index_error or [])
        versions.append(item)

    payload = {
        "schema": settings.SCHEMA,
        "repo": listing.scan.repo,
        "scanned_at": listing.scan.scanned_at,
        "count": len(versions),
        "versions": versions,
    }
    console.info(json.dumps(payload, ensure_ascii=True, indent=2))


def table(listing: Listing, show_all: bool) -> None:
    entries = listing.entries
    version_width = max([len("VERSION")] + [len(version) for version, _ in entries])
    index_width = max([len("INDEX")] + [len(index_cell(record)) for _, record in entries])
    instances_width = max(
        [len("INSTANCES")] + [len(str(len(record.instances))) for _, record in entries]
    )
    console.info(
        f"{'VERSION':<{version_width}}  {'INDEX':<{index_width}}  "
        f"{'INSTANCES':<{instances_width}}".rstrip()
    )

    visible, truncated = page(entries, show_all)
    for version, record in visible:
        console.info(
            f"{version:<{version_width}}  {index_cell(record):<{index_width}}  "
            f"{len(record.instances)}".rstrip()
        )
    if truncated:
        console.info(omit_note(len(entries)))


def by_index(listing: Listing, show_all: bool) -> None:
    entries = listing.entries
    version_width = max(len(version) for version, _ in entries)
    count_width = max(len(str(len(record.instances))) for _, record in entries)

    groups: dict[str | None, list[tuple[str, VersionRecord]]] = {}
    for version, record in entries:
        groups.setdefault(record.index, []).append((version, record))

    remaining = len(entries) if show_all else PAGE_SIZE
    shown = 0
    for index, group in groups.items():
        if shown >= remaining:
            break
        label = "索引 -" if index is None else f"索引 {index}"
        suffix = "，不可检出" if index is None else ""
        console.info(f"{label}（{len(group)} 个版本{suffix}）")
        for version, record in group:
            if shown >= remaining:
                break
            console.info(
                f"  {version:<{version_width}}  {len(record.instances):>{count_width}} 个实例"
            )
            shown += 1
    if shown < len(entries):
        console.info(omit_note(len(entries)))


def notes(listing: Listing) -> None:
    entries = listing.entries
    missing = sum(1 for _, record in entries if record.index is None)
    if missing:
        console.info(f"注意：{missing} 个版本缺少资源索引，不可检出。")

    inconsistent = sum(
        1 for _, record in entries if len(record.instances) > 1 and not record.consistent
    )
    if inconsistent:
        console.info(f"注意：{inconsistent} 个版本有多个实例且不一致，检出时需用 --instance 指定。")

    shared: dict[str, int] = {}
    for _, record in entries:
        if record.index is not None:
            shared[record.index] = shared.get(record.index, 0) + 1
    for index in sorted(
        (item for item, count in shared.items() if count > 1),
        key=lambda item: (order.natural_key(item), item),
    ):
        console.info(
            f"注意：索引 {index} 被 {shared[index]} 个版本共用，索引资源相同；jar 内资源可能不同。"
        )


def index_cell(record: VersionRecord) -> str:
    return record.index if record.index is not None else "-"
