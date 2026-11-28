"""`list`：读扫描结果，按自然序排序后交给渲染。"""

from __future__ import annotations

import argparse

from ... import repo, settings
from ...errors import EXIT_OK
from ...order import version_order
from .. import console
from ..render import list as render


def run(args: argparse.Namespace) -> int:
    settings.load_config()  # 只用于判定「已配置」；展示数据全部来自扫描结果
    scan = repo.load_scan()
    entries = sorted(
        scan.versions.items(),
        key=lambda item: version_order(item[1].index, item[0]),
    )

    if args.json:
        render.json_view(scan, entries)
        return EXIT_OK

    if not entries:
        console.info("注意：没有可列出的版本，请确认仓库内容后重新执行 mcasset cfg。")
        return EXIT_OK

    if args.by_index:
        render.by_index(entries, args.all)
    else:
        render.table(entries, args.all)
    render.notes(entries)
    return EXIT_OK
