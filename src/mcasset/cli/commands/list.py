"""`list` 命令：读用例整理好的列表并按开关渲染。"""

from __future__ import annotations

import argparse

from ...app import list as use_case
from ...errors import EXIT_OK
from .. import console
from ..render import list as render


def run(args: argparse.Namespace) -> int:
    listing = use_case.collect()

    if args.json:
        render.json_view(listing)
        return EXIT_OK

    if not listing.entries:
        console.info("注意：没有可列出的版本，请确认仓库内容后重新执行 mcasset cfg。")
        return EXIT_OK

    if args.by_index:
        render.by_index(listing, args.all)
    else:
        render.table(listing, args.all)
    render.notes(listing)
    return EXIT_OK
