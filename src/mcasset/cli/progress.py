"""实时进度渲染：默认进度条写终端 stderr，`--progress` 写逐条明细。

渲染器只经 `console` 的低层原语输出；写入失败时静默停用，不把异常抛给业务层。
默认进度条只在 stderr 是终端时启用，`--progress` 明细不受终端限制。
"""

from __future__ import annotations

import shutil
import time
import unicodedata
from collections.abc import Callable
from typing import Protocol

from ..progress import ProgressEvent
from ..text import size_text
from . import console

BAR_WIDTH = 20
REFRESH_INTERVAL = 0.1
DEFAULT_WIDTH = 80
FILL = "#"
EMPTY = "."


class Renderer(Protocol):
    """命令层用的进度渲染器：可调用作回调，命令结束前关闭。"""

    def __call__(self, event: ProgressEvent) -> None: ...

    def close(self) -> None: ...


class _Null:
    def __call__(self, event: ProgressEvent) -> None:
        return None

    def close(self) -> None:
        return None


def _percent(event: ProgressEvent) -> int:
    if event.kind == "finish":
        return 100
    if event.total <= 0:
        return 0
    if event.bytes_total > 0:
        value = event.bytes_done * 100 // event.bytes_total
    else:
        value = event.done * 100 // event.total
    return max(0, min(99, value))


def _display_width(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)


def _terminal_width() -> int:
    try:
        return shutil.get_terminal_size((DEFAULT_WIDTH, 24)).columns
    except OSError:
        return DEFAULT_WIDTH


def _detail_line(event: ProgressEvent) -> str:
    if event.kind == "start":
        return f"[{event.label}] 开始：{event.total} 个，共 {size_text(event.bytes_total)}"
    if event.kind == "finish":
        total = size_text(event.bytes_total)
        return f"[{event.label}] 完成：{event.total}/{event.total} (100%) {total}/{total}"
    percent = _percent(event)
    done_bytes = size_text(event.bytes_done)
    total_bytes = size_text(event.bytes_total)
    path = event.path or ""
    return (
        f"[{event.label}] {event.done}/{event.total} ({percent}%) "
        f"{done_bytes}/{total_bytes} {event.action} {path}"
    )


class Detail:
    """`--progress` 的逐条明细：每个事件一行写到 stderr。"""

    def __init__(self) -> None:
        self._enabled = True

    def __call__(self, event: ProgressEvent) -> None:
        if not self._enabled:
            return
        if not console.write_progress(_detail_line(event) + "\n"):
            self._enabled = False

    def close(self) -> None:
        return None


def _bar_line(event: ProgressEvent, width: int) -> str:
    percent = _percent(event)
    base = f"{event.label} {event.done}/{event.total} {percent}%"
    if event.bytes_total > 0:
        base += f" {size_text(event.bytes_done)}/{size_text(event.bytes_total)}"
    available = width - _display_width(base) - 3
    bar_width = min(BAR_WIDTH, max(0, available))
    if bar_width <= 0:
        return base
    filled = bar_width * percent // 100
    return f"{base} [{FILL * filled}{EMPTY * (bar_width - filled)}]"


class Bar:
    """默认进度条：单行覆盖刷新，关闭时清除当前行。"""

    def __init__(
        self,
        *,
        clock: Callable[[], float] = time.monotonic,
        width: Callable[[], int] = _terminal_width,
    ) -> None:
        self._clock = clock
        self._width = width
        self._last_paint: float | None = None
        self._painted = 0
        self._enabled = True

    def __call__(self, event: ProgressEvent) -> None:
        if not self._enabled:
            return
        now = self._clock()
        if (
            event.kind == "item"
            and self._last_paint is not None
            and now - self._last_paint < REFRESH_INTERVAL
        ):
            return
        line = _bar_line(event, self._width())
        self._paint(line)
        self._last_paint = now

    def _paint(self, line: str) -> None:
        width = _display_width(line)
        pad = max(0, self._painted - width)
        if not console.write_progress("\r" + line + " " * pad):
            self._enabled = False
            return
        self._painted = max(self._painted, width)

    def close(self) -> None:
        if self._enabled and self._painted and not console.clear_progress(self._painted):
            self._enabled = False
        self._painted = 0


def make(*, detailed: bool) -> Renderer:
    """按开关与流状态选渲染器：明细优先，其次终端进度条，否则空渲染。"""
    if detailed:
        return Detail()
    if console.stderr_is_tty():
        return Bar()
    return _Null()
