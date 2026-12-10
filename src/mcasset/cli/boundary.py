"""命令异常边界：把可预期失败渲染成两段式消息，并给出退出码。

`main` 与引导菜单共用这一处：菜单里某条子命令失败时，边界只把结果交回菜单循环，
不会让整个会话退出。`SystemExit` 与 `KeyboardInterrupt` 不在这里拦——前者是参数
解析的正常结束方式，后者由上层按上下文决定怎么恢复。
"""

from __future__ import annotations

from collections.abc import Callable

from ..app import Aborted
from ..errors import EXIT_USAGE, McassetError
from . import console


def guard(action: Callable[[], int]) -> int:
    """执行一次命令调用并返回退出码；事件先于错误出现。"""
    try:
        return action()
    except Aborted as aborted:
        console.replay_all(aborted.events)
        return report(aborted.error)
    except McassetError as error:
        return report(error)
    except Exception as exc:  # 兜底：不把堆栈暴露到终端
        console.error(f"错误：执行命令时发生未预期的错误：{exc}")
        console.error("这不是预期内的情况，请记录执行的命令与完整输出后再反馈。")
        return EXIT_USAGE


def report(error: McassetError) -> int:
    """两段式消息走 stderr，退出码由错误自带。"""
    console.error(error.render())
    return error.exit_code
