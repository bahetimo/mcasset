"""范围限定：把 `--only` / `--exclude` 的取值变成对清单路径的裁剪规则。

范围限定声明的是「这个目录应该包含什么」，因此它同时决定目标集合与移除候选。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TypeVar

from ..repo import ASSETS_PREFIX

T = TypeVar("T")


def parse_scope(text: str | None) -> list[str]:
    """把 `--only` / `--exclude` 的取值拆成规范化的范围前缀。

    允许省略 `assets/minecraft/` 前缀、混用正反斜杠、带结尾斜杠；空段忽略。
    """
    if not text:
        return []
    result: list[str] = []
    for raw in text.split(","):
        item = raw.strip().replace("\\", "/").strip("/")
        if item == ASSETS_PREFIX.rstrip("/"):
            item = ""
        elif item.startswith(ASSETS_PREFIX):
            item = item[len(ASSETS_PREFIX) :].strip("/")
        if item:
            result.append(item)
    return result


def _hit(path: str, pattern: str) -> bool:
    """整段前缀匹配：`block` 不能命中 `blockstates`。"""
    return path == pattern or path.startswith(pattern + "/")


def _relative(path: str) -> str:
    """范围前缀以 `assets/minecraft/` 为基准，清单路径是完整路径。"""
    if path.startswith(ASSETS_PREFIX):
        return path[len(ASSETS_PREFIX) :]
    return path


@dataclass
class Scope:
    """目标集合的裁剪规则。`only` 先取，`exclude` 后剔。"""

    only: list[str] = field(default_factory=list)
    exclude: list[str] = field(default_factory=list)

    def matches(self, path: str) -> bool:
        relative = _relative(path)
        if self.only and not any(_hit(relative, item) for item in self.only):
            return False
        return not any(_hit(relative, item) for item in self.exclude)

    def select(self, files: dict[str, T]) -> dict[str, T]:
        if not self.only and not self.exclude:
            return files
        return {path: entry for path, entry in files.items() if self.matches(path)}

    def unmatched(self, files: Mapping[str, object]) -> list[str]:
        """返回没有命中任何条目的范围前缀，用于提示用户写错了。"""
        patterns = [*self.only, *self.exclude]
        relative = [_relative(path) for path in files]
        return [item for item in patterns if not any(_hit(path, item) for path in relative)]
