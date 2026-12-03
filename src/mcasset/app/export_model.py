"""`export` 的请求与结果模型：只描述数据，不含判定。"""

from __future__ import annotations

from dataclasses import dataclass, field

from .. import manifest
from ..repo import RepoScan
from . import Event


@dataclass
class Request:
    version: str | None = None
    instance: str | None = None
    only: list[str] = field(default_factory=list)
    exclude: list[str] = field(default_factory=list)
    output: str | None = None
    compress: bool = False
    force: bool = False
    dry_run: bool = False
    rebuild: bool = False
    show_all: bool = False


@dataclass
class Result:
    mode: str  # "repo" | "workspace"
    version: str
    index: str
    scan: RepoScan | None
    scope: manifest.Scope
    target_count: int
    sizes: dict[str, int]
    output: str
    content_bytes: int
    archive_bytes: int
    dry_run: bool
    compress: bool
    show_all: bool
    elapsed: float = 0.0
    events: list[Event] = field(default_factory=list)
    modified: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
