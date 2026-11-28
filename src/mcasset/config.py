"""全局文件读写：`<MCASSET_HOME>/config.json` 与 `repo-scan.json`。

本模块不接触仓库。schema 兼容规则：文件比本工具新时必须以退出码 10 拒绝，
不得静默降级；语法或字段错误以退出码 11 报出，并给出恢复指引。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime

from . import jsonfile, paths
from .errors import EXIT_NOT_CONFIGURED, McassetError

SCHEMA = 1

CONFIG_NAME = "config.json"
SCAN_NAME = "repo-scan.json"


# --- 位置 ---------------------------------------------------------------------


def home() -> str:
    """`MCASSET_HOME` 优先，其次 `%APPDATA%/mcasset`，非 Windows 退到 `~/mcasset`。"""
    override = os.environ.get("MCASSET_HOME")
    if override:
        return paths.normalize(override)
    appdata = os.environ.get("APPDATA")
    base = appdata if appdata else os.path.expanduser("~")
    return paths.join(base, "mcasset")


def config_file() -> str:
    return paths.join(home(), CONFIG_NAME)


def scan_file() -> str:
    return paths.join(home(), SCAN_NAME)


def manifest_dir() -> str:
    return paths.join(home(), "manifests")


# --- 数据模型 -----------------------------------------------------------------


@dataclass(frozen=True)
class Config:
    repo: str


@dataclass
class VersionRecord:
    """`repo-scan.json` 里 `versions.<版本>` 的值。"""

    index: str | None
    index_error: list[str] | None
    instances: list[str]
    consistent: bool
    reason: str | None
    selected: str
    jar_path: str
    jar_size: int

    def to_json(self) -> dict[str, object]:
        data: dict[str, object] = {"index": self.index}
        if self.index is None:
            data["index_error"] = list(self.index_error or [])
        data["instances"] = list(self.instances)
        data["consistent"] = self.consistent
        if not self.consistent and self.reason is not None:
            data["reason"] = self.reason
        data["selected"] = self.selected
        data["jar_path"] = self.jar_path
        data["jar_size"] = self.jar_size
        return data


@dataclass
class RepoScan:
    repo: str
    scanned_at: str
    versions: dict[str, VersionRecord] = field(default_factory=dict)

    def index_count(self) -> int:
        """被至少一个版本引用的索引 id 去重数。"""
        return len({record.index for record in self.versions.values() if record.index is not None})


# --- 文件自述 -----------------------------------------------------------------

_RECOVERY = "删除该文件后重新执行 mcasset cfg <仓库路径>。"

_CONFIG_SPEC = jsonfile.Spec(CONFIG_NAME, SCHEMA, _RECOVERY)
_SCAN_SPEC = jsonfile.Spec(SCAN_NAME, SCHEMA, _RECOVERY)


# --- config.json --------------------------------------------------------------


def load_config() -> Config:
    data = jsonfile.read_object(config_file(), _CONFIG_SPEC)
    if data is None:
        raise McassetError(
            EXIT_NOT_CONFIGURED,
            "尚未配置仓库。",
            "请执行 mcasset cfg <仓库路径> 完成配置。",
        )
    jsonfile.schema_of(data, _CONFIG_SPEC)
    return Config(repo=paths.normalize(jsonfile.require_str(data, "repo", _CONFIG_SPEC)))


def save_config(repo: str) -> None:
    paths.write_json(config_file(), {"schema": SCHEMA, "repo": paths.normalize(repo)})


# --- repo-scan.json -----------------------------------------------------------


def load_scan() -> RepoScan:
    data = jsonfile.read_object(scan_file(), _SCAN_SPEC)
    if data is None:
        raise McassetError(
            EXIT_NOT_CONFIGURED,
            "配置存在，但扫描结果缺失。",
            "请重新执行 mcasset cfg <仓库路径>。",
        )
    jsonfile.schema_of(data, _SCAN_SPEC)
    repo = jsonfile.require_str(data, "repo", _SCAN_SPEC)
    scanned_at = jsonfile.require_str(data, "scanned_at", _SCAN_SPEC)
    raw_versions = data.get("versions")
    if not isinstance(raw_versions, dict):
        raise jsonfile.corrupt(_SCAN_SPEC, "字段 versions 缺失或不是对象")

    versions: dict[str, VersionRecord] = {}
    for version, raw in raw_versions.items():
        if not isinstance(raw, dict):
            raise jsonfile.corrupt(_SCAN_SPEC, f"版本 {version} 的记录不是对象")
        index = raw.get("index")
        if index is not None and not isinstance(index, str):
            raise jsonfile.corrupt(_SCAN_SPEC, f"版本 {version} 的字段 index 应为字符串或 null")
        instances = jsonfile.require_list(raw, "instances", _SCAN_SPEC)
        if not all(isinstance(item, str) for item in instances):
            raise jsonfile.corrupt(_SCAN_SPEC, f"版本 {version} 的字段 instances 含非字符串")
        consistent = raw.get("consistent")
        if not isinstance(consistent, bool):
            raise jsonfile.corrupt(_SCAN_SPEC, f"版本 {version} 的字段 consistent 应为布尔值")
        reason = raw.get("reason")
        if reason is not None and not isinstance(reason, str):
            raise jsonfile.corrupt(_SCAN_SPEC, f"版本 {version} 的字段 reason 应为字符串")
        if not consistent and not reason:
            raise jsonfile.corrupt(_SCAN_SPEC, f"版本 {version} 的 consistent 为 false，但字段 reason 缺失或为空")
        jar_size = raw.get("jar_size")
        if isinstance(jar_size, bool) or not isinstance(jar_size, int):
            raise jsonfile.corrupt(_SCAN_SPEC, f"版本 {version} 的字段 jar_size 应为整数")
        index_error = raw.get("index_error")
        if index_error is not None:
            if not isinstance(index_error, list) or not all(isinstance(i, str) for i in index_error):
                raise jsonfile.corrupt(_SCAN_SPEC, f"版本 {version} 的字段 index_error 应为字符串数组")
        if index is None and index_error is None:
            raise jsonfile.corrupt(_SCAN_SPEC, f"版本 {version} 的 index 为 null，但字段 index_error 缺失")
        versions[version] = VersionRecord(
            index=index,
            index_error=index_error,
            instances=[str(item) for item in instances],
            consistent=consistent,
            reason=reason,
            selected=jsonfile.require_str(raw, "selected", _SCAN_SPEC),
            jar_path=jsonfile.require_str(raw, "jar_path", _SCAN_SPEC),
            jar_size=jar_size,
        )

    return RepoScan(repo=paths.normalize(repo), scanned_at=scanned_at, versions=versions)


def save_scan(scan: RepoScan) -> None:
    payload = {
        "schema": SCHEMA,
        "repo": paths.normalize(scan.repo),
        "scanned_at": scan.scanned_at,
        "versions": {version: record.to_json() for version, record in scan.versions.items()},
    }
    paths.write_json(scan_file(), payload)


def now_iso() -> str:
    """本地时区的 ISO 8601 时间戳，精确到秒。"""
    return datetime.now().astimezone().isoformat(timespec="seconds")
