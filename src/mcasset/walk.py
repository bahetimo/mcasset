"""目录遍历原语：文件枚举与不跟随链接的目录枚举。

文件枚举给工作区扫描用，跟随目录链接并按 realpath 去重；目录枚举给空目录清理用，
不跟随链接与 Windows reparse point，只返回内容已被成功读取的目录。
"""

from __future__ import annotations

import os

from . import paths


def iter_files(root: str | os.PathLike[str]) -> list[str]:
    """递归列出目录下的文件，返回相对路径（正斜杠，按 Unicode 码位排序）。

    跟随符号链接；目录按 realpath 去重，环与重复挂载不会重复展开。
    目录、空目录、无法读取的条目都不返回。
    """
    base = paths.normalize(root)
    if not paths.is_dir(base):
        return []

    result: list[str] = []
    seen: set[str] = set()

    def walk(directory: str, relative: str) -> None:
        try:
            real = paths.paths_real_key(directory)
        except OSError:
            return
        if real in seen:
            return
        seen.add(real)

        try:
            with os.scandir(paths.fs(directory)) as handle:
                entries = sorted(handle, key=lambda entry: entry.name)
        except OSError:
            return

        for entry in entries:
            name = entry.name
            child_relative = f"{relative}/{name}" if relative else name
            try:
                if entry.is_dir(follow_symlinks=True):
                    walk(paths.join(directory, name), child_relative)
                elif entry.is_file(follow_symlinks=True):
                    result.append(child_relative)
            except OSError:
                continue

    walk(base, "")
    return sorted(result)


def iter_dirs(root: str | os.PathLike[str]) -> list[str]:
    """列出可安全尝试删除的真实目录，相对路径（根为 `""`），深度降序、路径升序。

    不跟随符号链接与 Windows reparse point；无法读取的目录及其子树不返回，
    调用方据此跳过，避免删除无法确认内容为空的目录。根不存在、不是目录或
    自身是链接时返回空列表。
    """
    base = paths.normalize(root)
    if paths.is_link(base) or not paths.is_dir(base):
        return []

    found: list[str] = []

    def walk(directory: str, relative: str) -> None:
        try:
            names = paths.listdir(directory)
        except OSError:
            return
        for name in names:
            child = paths.join(directory, name)
            if paths.is_link(child) or not paths.is_dir(child):
                continue
            child_relative = f"{relative}/{name}" if relative else name
            walk(child, child_relative)
        found.append(relative)

    walk(base, "")
    return sorted(found, key=lambda item: (-(len(item.split("/")) if item else 0), item))
