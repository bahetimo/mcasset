"""清单的数据模型：路径 → {内容哈希, 体积, 来源}。"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Entry:
    """清单条目：内容哈希、体积与来源。"""

    hash: str
    size: int
    source: str  # "jar" | "objects"


@dataclass
class Manifest:
    version: str
    index: str
    jar_source: str
    jar_size: int
    jar_mtime_ns: int
    files: dict[str, Entry] = field(default_factory=dict)
