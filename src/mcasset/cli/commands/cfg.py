"""`cfg` 命令：参数 → 用例 → 渲染。"""

from __future__ import annotations

import argparse

from ...app import cfg as use_case
from ...errors import EXIT_OK
from .. import console
from ..render import cfg as render


def run(args: argparse.Namespace) -> int:
    if args.path is None:
        render.show(use_case.current())
        return EXIT_OK

    outcome = use_case.configure(args.path)
    console.replay_all(outcome.events)
    render.saved(outcome)
    return EXIT_OK
