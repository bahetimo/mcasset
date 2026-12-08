"""子命令分发：命令名 → 用例。"""

from __future__ import annotations

from ..errors import EXIT_OK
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
        parser.print_help()
        return EXIT_OK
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
