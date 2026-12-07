"""`status` 命令：参数 → 用例 → 渲染。"""

from __future__ import annotations

import argparse

from ...app import status as use_case
from ...app.status import Request
from ..render import status as render


def run(args: argparse.Namespace) -> int:
    result = use_case.run(Request(show_all=args.all))
    render.report(result)
    return 0
