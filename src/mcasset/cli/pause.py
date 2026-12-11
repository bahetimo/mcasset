"""独立可执行文件的退出等待：窗口独占控制台时停在原地，等一行输入再关。

双击 exe 时控制台随进程结束一起消失，错误信息来不及看。判据不能是「是不是
终端」——在终端里跑也是终端——而是控制台里是否只有本程序。onefile 有
bootloader 与应用两个进程，所以按可执行文件路径逐个比，不按进程数。
"""

from __future__ import annotations

import contextlib
import ctypes
import os
import sys
from collections.abc import Sequence
from typing import Any

from . import console

PROMPT = "按回车退出……"

# 读进程映像路径只需要这个最小权限；PROCESS_QUERY_INFORMATION 要求更高。
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

# 一个控制台里同时挂着的进程不会太多；一次列不全就按「取不到」处理。
CONSOLE_CAPACITY = 16


def holds_console(images: Sequence[str], own: str) -> bool:
    """控制台里的进程是否全是本程序；空列表按「没有控制台」处理。"""
    if not images:
        return False
    target = os.path.normcase(os.path.abspath(own))
    return all(os.path.normcase(os.path.abspath(image)) == target for image in images)


def should_hold(
    *,
    frozen: bool,
    os_name: str,
    console_images: Sequence[str] | None,
    own: str,
    stdin_tty: bool,
    stdout_tty: bool,
) -> bool:
    """四个条件全满足才等待：冻结、Windows、控制台全是本程序、两条流都是终端。"""
    if not frozen or os_name != "nt" or not stdin_tty or not stdout_tty:
        return False
    if console_images is None:
        return False
    return holds_console(console_images, own)


def console_processes() -> list[str] | None:
    """当前控制台里各进程的可执行文件路径；没有控制台或取不到时返回 None。"""
    if os.name != "nt":
        return None
    library = _kernel32()
    if library is None:
        return None
    buffer = (ctypes.c_uint32 * CONSOLE_CAPACITY)()
    count = library.GetConsoleProcessList(buffer, len(buffer))
    if count <= 0:
        return None
    images: list[str] = []
    for index in range(min(count, len(buffer))):
        image = _image_path(library, buffer[index])
        if image is None:
            return None
        images.append(image)
    return images


def hold(
    *,
    stdin: Any = None,
    stdout: Any = None,
    frozen: bool | None = None,
    os_name: str | None = None,
    console_images: Sequence[str] | None = None,
    own: str | None = None,
) -> bool:
    """条件满足时打印提示并等一行输入；返回是否真的等待过。

    参数只为可注入的用例准备：缺省值全部取自运行环境。输入结束与 Ctrl+C
    一律吞掉——窗口正要关，这时候再抛异常只会多一条没人看见的堆栈。
    """
    stream_in = sys.stdin if stdin is None else stdin
    stream_out = sys.stdout if stdout is None else stdout
    is_frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    host = os.name if os_name is None else os_name
    executable = sys.executable if own is None else own
    images = console_processes() if console_images is None else console_images
    if not should_hold(
        frozen=is_frozen,
        os_name=host,
        console_images=images,
        own=executable,
        stdin_tty=_is_tty(stream_in),
        stdout_tty=_is_tty(stream_out),
    ):
        return False
    console.info(PROMPT)
    with contextlib.suppress(EOFError, KeyboardInterrupt, OSError, ValueError):
        stream_in.readline()
    return True


def _is_tty(stream: Any) -> bool:
    """流是否终端；没有 `isatty` 或调用失败都按非终端处理。"""
    probe = getattr(stream, "isatty", None)
    if probe is None:
        return False
    try:
        return bool(probe())
    except (OSError, ValueError):
        return False


def _kernel32() -> Any:
    """取 kernel32 并按 64 位指针声明原型：默认的 int 返回值会把句柄截成 32 位。"""
    loader = getattr(ctypes, "WinDLL", None)
    if loader is None:
        return None
    library = loader("kernel32", use_last_error=True)
    library.OpenProcess.restype = ctypes.c_void_p
    library.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    library.QueryFullProcessImageNameW.restype = ctypes.c_int
    library.QueryFullProcessImageNameW.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_wchar_p,
        ctypes.POINTER(ctypes.c_uint32),
    ]
    library.CloseHandle.argtypes = [ctypes.c_void_p]
    library.GetConsoleProcessList.restype = ctypes.c_uint32
    library.GetConsoleProcessList.argtypes = [
        ctypes.POINTER(ctypes.c_uint32),
        ctypes.c_uint32,
    ]
    return library


def _image_path(library: Any, pid: int) -> str | None:
    """单个进程的可执行文件路径；打不开或读不到返回 None。"""
    handle = library.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return None
    try:
        buffer = ctypes.create_unicode_buffer(1024)
        size = ctypes.c_uint32(len(buffer))
        if not library.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return None
        return buffer.value
    finally:
        library.CloseHandle(handle)
