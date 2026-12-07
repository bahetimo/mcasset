"""清单层：生成、缓存与裁剪。

对外名字与拆分前一致；内部按模型、生成、存储、范围分工。
"""

from __future__ import annotations

from .build import build
from .compare import ManifestDiff, compare
from .model import Entry, Manifest
from .scope import Scope, parse_scope
from .store import (
    SCHEMA,
    cache_name,
    cache_path,
    is_stale,
    load,
    manifest_dir,
    save,
)
from .verify import ReferenceReport

__all__ = [
    "SCHEMA",
    "Entry",
    "Manifest",
    "ManifestDiff",
    "ReferenceReport",
    "Scope",
    "build",
    "cache_name",
    "cache_path",
    "compare",
    "is_stale",
    "load",
    "manifest_dir",
    "parse_scope",
    "save",
]
