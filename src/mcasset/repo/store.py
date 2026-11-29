"""扫描结果的持久化：`<MCASSET_HOME>/repo-scan.json`。

这份文件的字段由仓库域定义，读写跟着数据走——放在全局配置模块里会让基础层
反向依赖领域模型。
"""

from __future__ import annotations

from .. import jsonfile, paths, settings
from ..errors import EXIT_NOT_CONFIGURED, McassetError
from .model import RepoScan, VersionRecord

SCAN_NAME = "repo-scan.json"


SCAN_SCHEMA = 1


_SCAN_SPEC = jsonfile.Spec(SCAN_NAME, SCAN_SCHEMA, "删除该文件后重新执行 mcasset cfg <仓库路径>。")


def scan_file() -> str:
    return paths.join(settings.home(), SCAN_NAME)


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
            raise jsonfile.corrupt(
                _SCAN_SPEC, f"版本 {version} 的 consistent 为 false，但字段 reason 缺失或为空"
            )
        jar_size = raw.get("jar_size")
        if isinstance(jar_size, bool) or not isinstance(jar_size, int):
            raise jsonfile.corrupt(_SCAN_SPEC, f"版本 {version} 的字段 jar_size 应为整数")
        index_error = raw.get("index_error")
        if index_error is not None:
            if not isinstance(index_error, list) or not all(
                isinstance(i, str) for i in index_error
            ):
                raise jsonfile.corrupt(
                    _SCAN_SPEC, f"版本 {version} 的字段 index_error 应为字符串数组"
                )
        if index is None and index_error is None:
            raise jsonfile.corrupt(
                _SCAN_SPEC, f"版本 {version} 的 index 为 null，但字段 index_error 缺失"
            )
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
        "schema": SCAN_SCHEMA,
        "repo": paths.normalize(scan.repo),
        "scanned_at": scan.scanned_at,
        "versions": {version: record.to_json() for version, record in scan.versions.items()},
    }
    paths.write_json(scan_file(), payload)
