"""输出原语。

两条出口分开：正常结果走 stdout，警告走 stderr 并统一带前缀。散在各级调用里
直接 print 会让「哪条消息进哪个流」失去唯一出处。
"""

from __future__ import annotations

import sys
from collections.abc import Iterable

from ..app import Event


def info(message: str) -> None:
    print(message)


def warn(message: str) -> None:
    print(f"警告：{message}", file=sys.stderr)


def note(message: str) -> None:
    """不带前缀的补充说明，走 stderr——它跟着上一条警告出现，自己不再加「警告：」。"""
    print(message, file=sys.stderr)


def replay(event: Event) -> None:
    """按事件自带的级别分流：进度走 stdout，警告走 stderr。"""
    if event.level == "warn":
        warn(event.text)
    elif event.level == "note":
        note(event.text)
    else:
        info(event.text)


def replay_all(events: Iterable[Event]) -> None:
    """按序重放一批事件；成功与失败路径共用，顺序由事件列表保证。"""
    for event in events:
        replay(event)
