"""清单缓存的读写与失效判定。

复用前必须校验 jar 元数据，否则 jar 变了而清单没变，检出结果会与状态记录不符。
"""

from __future__ import annotations

import re

from .. import jsonfile, paths, settings
from .model import Entry, Manifest

SCHEMA = 1
_MTIME_TOLERANCE = 2_000_000_000
_UNSAFE_NAME = re.compile(r'[\\/:*?"<>|]')

_SPEC = jsonfile.Spec("清单文件", SCHEMA, "加 --rebuild 重新生成，或删除该清单文件后重试。")


def cache_name(version: str) -> str:
    """版本号来自版本 json，不能假设它一定是安全的文件名。"""
    return _UNSAFE_NAME.sub("_", version) + ".json"


def manifest_dir() -> str:
    """清单缓存目录。"""
    return paths.join(settings.home(), "manifests")


def cache_path(version: str) -> str:
    return paths.join(manifest_dir(), cache_name(version))


def load(path: str) -> Manifest | None:
    """读取清单。文件不存在返回 `None`；格式过新退出 10，损坏退出 11。"""
    data = jsonfile.read_object(path, _SPEC)
    if data is None:
        return None
    jsonfile.schema_of(data, _SPEC)

    raw_files = data.get("files")
    if not isinstance(raw_files, dict):
        raise jsonfile.corrupt(_SPEC, "字段 files 缺失或不是对象")

    files: dict[str, Entry] = {}
    for path_key, raw in raw_files.items():
        if not isinstance(raw, dict):
            raise jsonfile.corrupt(_SPEC, f"条目 {path_key} 不是对象")
        digest = raw.get("hash")
        size = raw.get("size")
        source = raw.get("from")
        if not isinstance(digest, str):
            raise jsonfile.corrupt(_SPEC, f"条目 {path_key} 的 hash 缺失或不是字符串")
        if isinstance(size, bool) or not isinstance(size, int):
            raise jsonfile.corrupt(_SPEC, f"条目 {path_key} 的 size 缺失或不是整数")
        if source not in ("jar", "objects"):
            raise jsonfile.corrupt(_SPEC, f"条目 {path_key} 的 from 应为 jar 或 objects")
        files[str(path_key)] = Entry(digest, size, str(source))

    return Manifest(
        version=jsonfile.require_str(data, "version", _SPEC),
        index=jsonfile.require_str(data, "index", _SPEC),
        jar_source=jsonfile.require_str(data, "jar_source", _SPEC),
        jar_size=jsonfile.require_int(data, "jar_size", _SPEC),
        jar_mtime_ns=jsonfile.require_int(data, "jar_mtime_ns", _SPEC),
        files=files,
    )


def is_stale(
    manifest: Manifest,
    version: str,
    index: str,
    instance: str,
    jar_size: int,
    jar_mtime_ns: int,
) -> bool:
    """缓存失效的判定：版本、索引、来源实例与 jar 元数据任一不符即重建。

    jar 的元数据必须校验：清单记录的是 jar 内容的哈希，jar 变了而清单没变，
    检出结果会与状态记录不符，静默破坏幂等。
    """
    if manifest.version != version or manifest.index != index:
        return True
    if manifest.jar_source != instance:
        return True
    if manifest.jar_size != jar_size:
        return True
    return abs(manifest.jar_mtime_ns - jar_mtime_ns) > _MTIME_TOLERANCE


def save(path: str, manifest: Manifest) -> None:
    payload = {
        "schema": SCHEMA,
        "version": manifest.version,
        "index": manifest.index,
        "jar_source": manifest.jar_source,
        "jar_size": manifest.jar_size,
        "jar_mtime_ns": manifest.jar_mtime_ns,
        "count": len(manifest.files),
        "files": {
            path: {"hash": entry.hash, "size": entry.size, "from": entry.source}
            for path, entry in sorted(manifest.files.items())
        },
    }
    paths.write_json(path, payload)
