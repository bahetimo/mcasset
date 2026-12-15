"""输出原语。

两条出口分开：正常结果走 stdout，警告走 stderr 并统一带前缀。散在各级调用里
直接 print 会让「哪条消息进哪个流」失去唯一出处。`cli/` 其他模块统一经这里
输出，`console.py` 是唯一直接调用 `print` 的模块。
"""

from __future__ import annotations

import sys
from collections.abc import Iterable

from ..app import Event


def prepare_streams() -> None:
    """把非控制台的 stdout/stderr 固定为 UTF-8。

    控制台由 Windows 的 PEP 528 保证 UTF-8，不需要干预；管道与重定向走 locale，
    中文 Windows 是 cp936，按 UTF-8 读的一方会看到乱码，GBK 编不了的字符还会让
    print 直接抛异常。只改非控制台，控制台仍跟随终端编码。
    """
    for stream in (sys.stdout, sys.stderr):
        if stream is None or stream.isatty():
            continue
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8")
        except (ValueError, OSError):
            continue


def info(message: str) -> None:
    print(message)


def error(message: str) -> None:
    """错误消息整段写 stderr；`错误：` 前缀由调用方带来。"""
    print(message, file=sys.stderr)


def ask(prompt: str) -> str:
    """提示并读取一行；输入结束与 Ctrl+C 原样抛出，由调用方按上下文处理。"""
    print(prompt, end="", flush=True)
    return input()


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


def stderr_is_tty() -> bool:
    """stderr 是否可交互终端；流缺失或探测失败都按非终端处理。"""
    stream = sys.stderr
    probe = getattr(stream, "isatty", None)
    if probe is None:
        return False
    try:
        return bool(probe())
    except (OSError, ValueError):
        return False


def write_progress(text: str) -> bool:
    """写实时进度到 stderr；流不可用或写入失败返回 False，不抛异常。"""
    stream = sys.stderr
    if stream is None:
        return False
    try:
        stream.write(text)
        stream.flush()
    except (OSError, ValueError, UnicodeError):
        return False
    return True


def clear_progress(width: int) -> bool:
    """清除进度条当前行：回车、空格覆盖已写宽度、再回车。"""
    return write_progress("\r" + " " * max(0, width) + "\r")
