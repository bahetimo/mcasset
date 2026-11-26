"""命令层：解析参数、组织输出、决定退出码。

本层不接触仓库。当前为骨架：入口与退出码约定已就位，
cfg / list / checkout 三条命令在实现时注册到 build_parser()，并在 run() 中分派。
"""

from __future__ import annotations

import argparse
import sys

from .errors import EXIT_OK, EXIT_USAGE, McassetError

PROG = "mcasset"


class Parser(argparse.ArgumentParser):
    """参数错误一律以退出码 1 结束。

    argparse 默认以 2 退出，但 2 在本工具中表示「未配置 / 路径无效」。沿用默认值会让
    脚本无法把「用户打错命令」与「还没配置仓库」区分开，因此覆盖 error()。
    """

    def error(self, message: str) -> None:
        self.print_usage(sys.stderr)
        print(f"错误：{message}。", file=sys.stderr)
        print(f"请运行 {self.prog} --help 查看用法。", file=sys.stderr)
        raise SystemExit(EXIT_USAGE)


def build_parser() -> Parser:
    return Parser(
        prog=PROG,
        description="从本地已安装的 Minecraft 版本中提取资源。",
        epilog="MVP 命令：cfg / list / checkout（尚未实现）。",
    )


def run(parser: Parser, argv: list[str] | None) -> None:
    """解析参数并执行命令。命令实现后在此按解析结果分派。"""
    parser.parse_args(argv)
    parser.print_help()


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        run(parser, argv)
    except McassetError as err:
        print(err.render(), file=sys.stderr)
        return err.exit_code
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
