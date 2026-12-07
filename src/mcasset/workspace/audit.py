"""工作区状态统计：逐条走改动判定，汇总已修改与缺失。

只回答「状态记录里的文件现在怎样」，不扫描目录、不统计用户自建文件。
`physical` 在只改元数据时会返回刷新后的记录，这里刻意忽略：查询不回写状态。
"""

from __future__ import annotations

from dataclasses import dataclass

from .judge import physical
from .model import State


@dataclass(frozen=True)
class Audit:
    """一次状态查询的结果；列表按路径升序。"""

    total: int
    modified: tuple[str, ...]
    missing: tuple[str, ...]


def audit(state: State, root: str) -> Audit:
    """按状态记录逐条判定；读取失败沿 `physical` 的退出码 8 抛出。"""
    modified: list[str] = []
    missing: list[str] = []
    for path in sorted(state.files):
        status, _ = physical(root, path, state.files[path])
        if status == "modified":
            modified.append(path)
        elif status == "missing":
            missing.append(path)
    return Audit(len(state.files), tuple(modified), tuple(missing))
