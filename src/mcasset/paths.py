"""路径与基础 IO 原语。

所有文件系统访问都经由本模块，原因有两条：

1. Windows 的单条路径上限 260 字符，且不能依赖系统设置。
   这里在路径过长时自动加 `\\\\?\\` 前缀，调用方不必关心。
2. 路径规范化只做一次：模块内部统一用「绝对路径 + 正斜杠」表示，交给操作系统前再换回反斜杠。

注意 `\\\\?\\` 前缀会关闭系统侧的路径规范化，因此传入前必须已是绝对路径、不含 `.` 与 `..`。
`normalize()` 负责这件事。
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from typing import Any

WINDOWS = os.name == "nt"

# 260 是含结尾空字符的上限，留出余量后从 240 开始加前缀
_LONG_PATH_THRESHOLD = 240
_EXTENDED_PREFIX = "\\\\?\\"
_UNC_PREFIX = "\\\\?\\UNC\\"


def normalize(path: str | os.PathLike[str]) -> str:
    """转为绝对路径 + 正斜杠，消除 `.` 与 `..`。不访问磁盘。"""
    return os.path.abspath(os.fspath(path)).replace("\\", "/")


def join(*parts: str | os.PathLike[str]) -> str:
    """拼接并规范化，结果为正斜杠绝对路径。"""
    return normalize(os.path.join(*(os.fspath(p) for p in parts)))


def fs(path: str | os.PathLike[str]) -> str:
    """返回交给操作系统使用的字符串；Windows 下超长时加扩展前缀。"""
    p = normalize(path)
    if not WINDOWS:
        return p
    windows_path = p.replace("/", "\\")
    if len(windows_path) < _LONG_PATH_THRESHOLD:
        return windows_path
    if windows_path.startswith("\\\\"):
        return _UNC_PREFIX + windows_path.lstrip("\\")
    return _EXTENDED_PREFIX + windows_path


def display(path: str | os.PathLike[str]) -> str:
    """返回给人看的路径：去掉扩展前缀，保留正斜杠。"""
    p = os.fspath(path).replace("\\", "/")
    if p.startswith("//?/UNC/"):
        return "//" + p[len("//?/UNC/"):]
    if p.startswith("//?/"):
        return p[len("//?/"):]
    return p


def exists(path: str | os.PathLike[str]) -> bool:
    return os.path.exists(fs(path))


def is_dir(path: str | os.PathLike[str]) -> bool:
    return os.path.isdir(fs(path))


def is_file(path: str | os.PathLike[str]) -> bool:
    return os.path.isfile(fs(path))


def listdir(path: str | os.PathLike[str]) -> list[str]:
    """只返回直接子项的名字，按名字排序以求可复现。"""
    with os.scandir(fs(path)) as entries:
        return sorted(entry.name for entry in entries)


def size(path: str | os.PathLike[str]) -> int:
    return os.stat(fs(path)).st_size


def read_bytes(path: str | os.PathLike[str]) -> bytes:
    with open(fs(path), "rb") as handle:
        return handle.read()


def read_text(path: str | os.PathLike[str]) -> str:
    with open(fs(path), "r", encoding="utf-8-sig", newline="") as handle:
        return handle.read()


def read_json(path: str | os.PathLike[str]) -> Any:
    """读取 JSON。语法错误抛 `json.JSONDecodeError`，由调用方翻译成退出码 11。"""
    return json.loads(read_text(path))


def write_json(path: str | os.PathLike[str], data: Any) -> None:
    """同目录临时文件 + 原子替换，UTF-8 无 BOM。"""
    target = fs(path)
    directory = os.path.dirname(target)
    os.makedirs(directory, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=directory, prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temp, target)
    except BaseException:
        try:
            os.remove(temp)
        except OSError:
            pass
        raise


def sha1_file(path: str | os.PathLike[str], chunk_size: int = 1 << 18) -> str:
    """流式计算文件 SHA-1，内存占用不随文件体积增长。"""
    digest = hashlib.sha1()
    with open(fs(path), "rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()
