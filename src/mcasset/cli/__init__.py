"""命令层入口：解析参数、分发子命令、兜住异常并决定退出码。

本层不接触仓库，也不做业务判断：它把参数交给对应用例，把结果交给对应渲染。
异常边界在 `boundary`，引导菜单与这里共用同一条。
"""

from __future__ import annotations

from ..errors import EXIT_USAGE
from . import console, pause
from .boundary import guard
from .dispatch import run
from .parser import build_parser


def main(argv: list[str] | None = None) -> int:
    console.prepare_streams()
    parser = build_parser()
    return guard(lambda: run(parser, argv))


def entry() -> int:
    """独立可执行文件的入口：取回 `SystemExit` 的退出码，再决定是否等回车。

    `main()` 的契约不变——参数错误、`--help`、`--version` 仍抛 `SystemExit`；
    只有这里把它折算成返回码，等待才覆盖得到全部退出路径。
    """
    try:
        code = main()
    except SystemExit as stop:
        code = stop.code if isinstance(stop.code, int) else EXIT_USAGE
    pause.hold()
    return code
