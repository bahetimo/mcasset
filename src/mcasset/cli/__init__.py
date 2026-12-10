"""命令层入口：解析参数、分发子命令、兜住异常并决定退出码。

本层不接触仓库，也不做业务判断：它把参数交给对应用例，把结果交给对应渲染。
异常边界在 `boundary`，引导菜单与这里共用同一条。
"""

from __future__ import annotations

from . import console
from .boundary import guard
from .dispatch import run
from .parser import build_parser


def main(argv: list[str] | None = None) -> int:
    console.prepare_streams()
    parser = build_parser()
    return guard(lambda: run(parser, argv))
