"""路径与基础 IO 原语。

所有文件系统访问都经由本模块，原因有两条：

1. Windows 的单条路径上限 260 字符，且不能依赖系统设置。
   这里在路径过长时自动加 `\\\\?\\` 前缀，调用方不必关心。
2. 路径规范化只做一次：模块内部统一用「绝对路径 + 正斜杠」表示，交给操作系统前再换回反斜杠。

注意 `\\\\?\\` 前缀会关闭系统侧的路径规范化，因此传入前必须已是绝对路径、不含 `.` 与 `..`。
`normalize()` 负责这件事。
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import tempfile
from collections.abc import Iterable
from typing import IO, Any, BinaryIO

WINDOWS = os.name == "nt"

# 260 是含结尾空字符的上限，留出余量后从 240 开始加前缀
_LONG_PATH_THRESHOLD = 240
_EXTENDED_PREFIX = "\\\\?\\"
_UNC_PREFIX = "\\\\?\\UNC\\"

MINECRAFT_PREFIX = "assets/minecraft/"


def normalize(path: str | os.PathLike[str]) -> str:
    """转为绝对路径 + 正斜杠，消除 `.` 与 `..`。不访问磁盘。"""
    return os.path.abspath(os.fspath(path)).replace("\\", "/")


def join(*parts: str | os.PathLike[str]) -> str:
    """拼接并规范化，结果为正斜杠绝对路径。"""
    return normalize(os.path.join(*(os.fspath(p) for p in parts)))


def match_key(path: str | os.PathLike[str]) -> str:
    """路径匹配键：统一正斜杠，再按平台规则折叠大小写。

    只用于判断「是不是同一个文件」，输出仍使用调用方保留的原串。
    """
    key = os.path.normcase(os.fspath(path).replace("\\", "/"))
    return key.replace("\\", "/")


def iter_files(root: str | os.PathLike[str]) -> list[str]:
    """递归列出目录下的文件，返回相对路径（正斜杠，按 Unicode 码位排序）。

    跟随符号链接；目录按 realpath 去重，环与重复挂载不会重复展开。
    目录、空目录、无法读取的条目都不返回。
    """
    base = normalize(root)
    if not is_dir(base):
        return []

    result: list[str] = []
    seen: set[str] = set()

    def walk(directory: str, relative: str) -> None:
        try:
            real = paths_real_key(directory)
        except OSError:
            return
        if real in seen:
            return
        seen.add(real)

        try:
            with os.scandir(fs(directory)) as handle:
                entries = sorted(handle, key=lambda entry: entry.name)
        except OSError:
            return

        for entry in entries:
            name = entry.name
            child_relative = f"{relative}/{name}" if relative else name
            try:
                if entry.is_dir(follow_symlinks=True):
                    walk(join(directory, name), child_relative)
                elif entry.is_file(follow_symlinks=True):
                    result.append(child_relative)
            except OSError:
                continue

    walk(base, "")
    return sorted(result)


def paths_real_key(path: str | os.PathLike[str]) -> str:
    """目录去重键：realpath 去掉 Windows 扩展前缀后按平台规则折叠。"""
    real = display(os.path.realpath(fs(path)))
    return os.path.normcase(normalize(real)).replace("\\", "/")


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
        return "//" + p[len("//?/UNC/") :]
    if p.startswith("//?/"):
        return p[len("//?/") :]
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


def read_text(path: str | os.PathLike[str]) -> str:
    with open(fs(path), encoding="utf-8-sig", newline="") as handle:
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
        with contextlib.suppress(OSError):
            os.remove(temp)
        raise


def sha1_file(path: str | os.PathLike[str], chunk_size: int = 1 << 18) -> str:
    """流式计算文件 SHA-1，内存占用不随文件体积增长。"""
    with open(fs(path), "rb") as handle:
        return sha1_stream(handle, chunk_size)


def sha1_stream(handle: IO[bytes], chunk_size: int = 1 << 18) -> str:
    """流式计算已打开句柄的 SHA-1，用于 jar 内条目等没有独立路径的内容。"""
    digest = hashlib.sha1()
    for chunk in iter(lambda: handle.read(chunk_size), b""):
        digest.update(chunk)
    return digest.hexdigest()


# --- 写入与查询原语 -----------------------------------------------------------


def makedirs(path: str | os.PathLike[str]) -> None:
    os.makedirs(fs(path), exist_ok=True)


def remove(path: str | os.PathLike[str]) -> None:
    """删除单个文件。只用于本工具写过的路径，不做递归。"""
    os.remove(fs(path))


def remove_dir(path: str | os.PathLike[str]) -> None:
    """删除空目录。只用于已确认为空的目录，不做递归。"""
    os.rmdir(fs(path))


def stat_ns(path: str | os.PathLike[str]) -> tuple[int, int] | None:
    """返回 `(size, mtime_ns)`；文件不存在或不可访问时返回 `None`。

    不跟随符号链接的额外处理：清单路径指向的若是符号链接，`stat` 会穿透到目标，
    与写入时的行为一致。
    """
    try:
        info = os.stat(fs(path))
    except OSError:
        return None
    return info.st_size, info.st_mtime_ns


def free_bytes(path: str | os.PathLike[str]) -> int:
    """目标路径所在卷的剩余字节数。"""
    return shutil.disk_usage(fs(path)).free


def open_binary(path: str | os.PathLike[str]) -> BinaryIO:
    return open(fs(path), "rb")


def write_stream(
    path: str | os.PathLike[str],
    chunks: Iterable[bytes],
) -> tuple[int, int]:
    """把块序列流式写入目标文件，返回写入并关闭后的 `(size, mtime_ns)`。

    单文件不做临时文件 + 替换：写一半被终止时状态未更新，下次执行会重新判类并重写。
    """
    target = fs(path)
    parent = os.path.dirname(target)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(target, "wb") as handle:
        for chunk in chunks:
            handle.write(chunk)
    info = os.stat(target)
    return info.st_size, info.st_mtime_ns
