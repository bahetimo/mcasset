"""路径安全：字面规则与链接包含检查。

字面规则只回答「这个字符串拼在工作区根下是否还落在根内」，不访问磁盘；
链接包含用 `realpath` 回答「实际落点是否仍在根内」。两者分开，是因为清单生成
只需要前者，而写入/删除必须再加后者。
"""

from __future__ import annotations

import os
from collections.abc import Iterable

from . import paths


def is_safe_relative(name: str) -> bool:
    """相对路径是否可以安全地拼在工作区根下。

    拒绝空串、控制字符、反斜杠、冒号、前导斜杠，以及空段、`.`、`..` 段。
    中文与空格不拒绝；不做 Unicode 归一化。
    """
    if not name:
        return False
    if any(ord(char) < 32 or ord(char) == 127 for char in name):
        return False
    if "\\" in name or ":" in name:
        return False
    if name.startswith("/"):
        return False
    return all(part and part not in (".", "..") for part in name.split("/"))


def is_safe_manifest_path(name: str) -> bool:
    """清单路径是否合法：相对安全，且落在 `assets/minecraft/` 下。"""
    if not is_safe_relative(name):
        return False
    return name.startswith(paths.MINECRAFT_PREFIX) and len(name) > len(paths.MINECRAFT_PREFIX)


def unsafe_paths(names: Iterable[str]) -> list[str]:
    """返回不合法的相对路径，按码位升序。"""
    return sorted(name for name in names if not is_safe_relative(name))


def unsafe_manifest_paths(names: Iterable[str]) -> list[str]:
    """返回不合法的清单路径，按码位升序。"""
    return sorted(name for name in names if not is_safe_manifest_path(name))


class Guard:
    """判断目标路径的实际落点是否仍在工作区内。

    父目录的 `realpath` 按目录缓存：上万次写入只需要几百次解析；写入目标本身
    再单独检查一次 `islink`，删除只查父目录（删链接本身是安全的）。
    """

    def __init__(self, root: str) -> None:
        self._base = paths.match_key(self._real(root))
        self._parents: dict[str, str] = {}

    @staticmethod
    def _real(path: str) -> str:
        return paths.display(os.path.realpath(paths.fs(path)))

    def _parent_real(self, parent: str) -> str:
        key = paths.match_key(parent)
        if key not in self._parents:
            self._parents[key] = self._real(parent)
        return self._parents[key]

    def _inside(self, real: str) -> bool:
        key = paths.match_key(real)
        return key == self._base or key.startswith(self._base + "/")

    def escapes(self, target: str, *, follow_target: bool) -> str | None:
        """返回逃逸后的真实路径；仍在工作区内返回 `None`。

        `realpath` / `islink` 失败按不安全处理，由调用点报错，避免把异常
        透出成堆栈。
        """
        parent = os.path.dirname(target)
        try:
            parent_real = self._parent_real(parent)
        except OSError:
            return paths.display(target)
        if not self._inside(parent_real):
            return parent_real

        if not follow_target:
            return None
        try:
            if not os.path.islink(paths.fs(target)):
                return None
            target_real = self._real(target)
        except OSError:
            return paths.display(target)
        return None if self._inside(target_real) else target_real
