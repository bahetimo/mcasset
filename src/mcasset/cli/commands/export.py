"""`export` 命令：把开关翻译成请求，再把结果渲染出来。"""

from __future__ import annotations

import argparse

from ...app import export as use_case
from ...errors import EXIT_OK
from .. import console
from ..render import export as render


def run(args: argparse.Namespace) -> int:
    request = use_case.Request(
        version=args.version,
        instance=args.instance,
        only=list(args.only or []),
        exclude=list(args.exclude or []),
        output=args.output,
        compress=args.compress,
        force=args.force,
        dry_run=args.dry_run,
        rebuild=args.rebuild,
        show_all=args.all,
    )

    result = use_case.run(request)
    console.replay_all(result.events)
    render.report(result)
    return EXIT_OK
