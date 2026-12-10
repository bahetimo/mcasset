"""子命令分发：命令名 → 用例。

无参数时按标准输入是否为终端分流：终端进引导菜单，管道与重定向保持打印帮助，
脚本与 CI 的既有行为不变。
"""

from __future__ import annotations

import sys

from ..errors import EXIT_OK
from . import menu
from .commands import cfg as cfg_command
from .commands import checkout as checkout_command
from .commands import clean as clean_command
from .commands import diff as diff_command
from .commands import export as export_command
from .commands import list as list_command
from .commands import status as status_command
from .commands import verify as verify_command
from .parser import Parser


def run(parser: Parser, argv: list[str] | None) -> int:
    args = parser.parse_args(argv)
    if args.command is None:
        if _terminal():
            return menu.start(lambda values: run(parser, values))
        parser.print_help()
        return EXIT_OK
    if args.command == "menu":
        return menu.start(lambda values: run(parser, values))
    if args.command == "cfg":
        return cfg_command.run(args)
    if args.command == "list":
        return list_command.run(args)
    if args.command == "checkout":
        return checkout_command.run(args)
    if args.command == "export":
        return export_command.run(args)
    if args.command == "diff":
        return diff_command.run(args)
    if args.command == "verify":
        return verify_command.run(args)
    if args.command == "status":
        return status_command.run(args)
    if args.command == "clean":
        return clean_command.run(args)
    parser.error(f"未知命令：{args.command}")


def _terminal() -> bool:
    """标准输入是否可交互；没有 stdin（windowed 程序）时按不可交互处理。"""
    stream = sys.stdin
    if stream is None:
        return False
    try:
        return stream.isatty()
    except (AttributeError, OSError, ValueError):
        return False
