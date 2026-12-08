"""`clean` 命令：参数 → 用例 → 渲染。"""

from __future__ import annotations

import argparse

from ...app import clean as use_case
from ...app.clean import Request
from ..render import clean as render


def run(args: argparse.Namespace) -> int:
    result = use_case.run(Request(force=args.force, dry_run=args.dry_run, show_all=args.all))
    render.report(result)
    return 0
