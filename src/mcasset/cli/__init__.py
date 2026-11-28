"""命令层入口：解析参数、分发子命令、兜住异常并决定退出码。

本层不接触仓库，也不做业务判断：它把参数交给对应用例，把结果交给对应渲染。
"""

from __future__ import annotations

import sys

from ..app import Aborted
from ..errors import EXIT_USAGE, McassetError
from . import console
from .dispatch import run
from .parser import build_parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        return run(parser, argv)
    except Aborted as aborted:
        # 事件必须先于错误出现：用例在报告若干进度之后才失败
        console.replay_all(aborted.events)
        return _report(aborted.error)
    except McassetError as err:
        return _report(err)
    except Exception as exc:  # noqa: BLE001 - 兜底，保证不把堆栈暴露给用户
        print(f"错误：执行命令时发生未预期的错误：{exc}", file=sys.stderr)
        print("这不是预期内的情况，请记录执行的命令与完整输出后再反馈。", file=sys.stderr)
        return EXIT_USAGE


def _report(err: McassetError) -> int:
    """两段式消息走 stderr，退出码由错误自带。"""
    print(err.render(), file=sys.stderr)
    return err.exit_code
