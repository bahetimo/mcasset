"""菜单会话的状态与结束信号。

会话只记「这次交互知道的事」：仓库与扫描结果、启动目录、当前工作区、最后一次
子命令退出码，以及（独立可执行文件运行时）程序所在目录。
"""

from __future__ import annotations

from typing import Any

from ..errors import EXIT_OK

RETRY_CODES = frozenset({1, 4, 7, 9, 12})
"""改参数就可能通过的退出码；命中才提示重试。"""


class MenuExit(Exception):
    """菜单以指定退出码结束，由 `menu.start` 转成返回值。"""

    def __init__(self, code: int) -> None:
        super().__init__(str(code))
        self.code = code


class Session:
    """一次菜单会话。"""

    def __init__(self, launch: str, program_dir: str | None) -> None:
        self.repo = ""
        self.scan: Any = None
        self.launch = launch
        self.workspace = launch
        self.last = EXIT_OK
        self.program_dir = program_dir
