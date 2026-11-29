"""仓库访问层：唯一的仓库读取入口，且只允许读。

对外只暴露下列名字；内部按布局、模型、索引、扫描、读取、存储分工。
"""

from __future__ import annotations

from .index import load_version_json, resolve_index_of
from .layout import (
    ASSETS_PREFIX,
    INDEXES_DIR,
    OBJECTS_DIR,
    VERSIONS_DIR,
    instance_jar_rel,
    member_name,
    object_path,
)
from .model import RepoScan, VersionRecord
from .read import iter_index_entries, open_jar
from .resolve import Match, normalize_version, resolve
from .scan import ScanResult, scan, validate
from .store import SCAN_NAME, SCAN_SCHEMA, load_scan, save_scan, scan_file

__all__ = [
    "ASSETS_PREFIX",
    "INDEXES_DIR",
    "OBJECTS_DIR",
    "SCAN_NAME",
    "SCAN_SCHEMA",
    "VERSIONS_DIR",
    "Match",
    "RepoScan",
    "ScanResult",
    "VersionRecord",
    "instance_jar_rel",
    "iter_index_entries",
    "load_scan",
    "load_version_json",
    "member_name",
    "normalize_version",
    "object_path",
    "open_jar",
    "resolve",
    "resolve_index_of",
    "save_scan",
    "scan",
    "scan_file",
    "validate",
]
