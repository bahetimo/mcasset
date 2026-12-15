"""`clean` 命令：参数 → 用例 → 渲染。"""

from __future__ import annotations

import argparse

from ...app import clean as use_case
from ...app.clean import Request
from .. import progress
from ..render import clean as render


def run(args: argparse.Namespace) -> int:
    request = Request(force=args.force, dry_run=args.dry_run, show_all=args.all)
    renderer = progress.make(detailed=args.progress)
    try:
        result = use_case.run(request, on_progress=renderer)
    finally:
        renderer.close()
    render.report(result)
    return 0
