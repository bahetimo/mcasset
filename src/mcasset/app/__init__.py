"""用例层：一条命令一个文件，只编排。

约定：不 print、不认识 argparse。命令层负责把参数变成 `Request`、把 `Result`
渲染成文本；本层只做「先做什么、再做什么」以及判定用哪份数据。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from ..errors import McassetError


@dataclass(frozen=True)
class Event:
    """编排过程中要报告给用户的一件事，由命令层按序渲染。

    进度与警告在流程中间产生，但本层不能直接写屏——记成事件重放，输出顺序
    就不再依赖语句位置。
    """

    level: Literal["info", "warn", "note"]
    text: str


class Aborted(Exception):
    """用例在报告若干事件之后失败。

    事件必须先于错误出现在输出里（例如「正在生成清单」之后才报范围参数错误），
    所以命令层入口先重放事件，再按 `error` 的退出码结束。
    """

    def __init__(self, events: list[Event], error: McassetError) -> None:
        super().__init__(str(error))
        self.events = events
        self.error = error


def info(text: str) -> Event:
    return Event("info", text)


def warn(text: str) -> Event:
    return Event("warn", text)


def note(text: str) -> Event:
    """跟在警告后面的补充说明，自己不再带「警告：」前缀。"""
    return Event("note", text)


