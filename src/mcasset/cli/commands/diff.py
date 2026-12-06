"""`diff` 命令：把开关翻译成请求，再把结果渲染出来。"""

from __future__ import annotations

import argparse

from ...app import diff as use_case
from ...app.diff_model import Request
from ...errors import EXIT_OK
from .. import console
from ..render import diff as render


def run(args: argparse.Namespace) -> int:
    request = Request(
        version_a=args.version_a,
        version_b=args.version_b,
        instance=args.instance,
        instance_a=args.instance_a,
        instance_b=args.instance_b,
        only=tuple(args.only or ()),
        exclude=tuple(args.exclude or ()),
        rebuild=args.rebuild,
        show_all=args.all,
    )

    result = use_case.run(request)
    console.replay_all(result.events)
    render.report(result)
    return EXIT_OK
