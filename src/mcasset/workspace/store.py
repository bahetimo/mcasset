"""工作区状态的读写：`<工作区>/.mcasset/state.json`。

它同时是「该目录已有快照」的唯一判据，因此损坏与过新都必须中止，不能当没有。
"""

from __future__ import annotations

from .. import jsonfile, paths
from .model import Record, ScopeSpec, State

STATE_DIR = ".mcasset"
STATE_NAME = "state.json"
SCHEMA = 1

_SPEC = jsonfile.Spec(
    "工作区状态文件", SCHEMA, "删除 .mcasset/ 目录后重新检出（已检出的文件不会被删除）。"
)


def state_path(root: str) -> str:
    return paths.join(root, STATE_DIR, STATE_NAME)


def _load_record(path_key: str, raw: object) -> Record:
    if isinstance(raw, str):  # 旧格式：只记哈希
        return Record(raw)
    if not isinstance(raw, dict):
        raise jsonfile.corrupt(_SPEC, f"条目 {path_key} 不是对象")
    digest = raw.get("hash")
    size = raw.get("size")
    mtime_ns = raw.get("mtime_ns")
    if not isinstance(digest, str):
        raise jsonfile.corrupt(_SPEC, f"条目 {path_key} 的 hash 缺失或不是字符串")
    if isinstance(size, bool) or not isinstance(size, int):
        raise jsonfile.corrupt(_SPEC, f"条目 {path_key} 的 size 缺失或不是整数")
    if isinstance(mtime_ns, bool) or not isinstance(mtime_ns, int):
        raise jsonfile.corrupt(_SPEC, f"条目 {path_key} 的 mtime_ns 缺失或不是整数")
    return Record(digest, size, mtime_ns)


def _load_scope(raw: object) -> ScopeSpec:
    if not isinstance(raw, dict):
        raise jsonfile.corrupt(_SPEC, "字段 scope 不是对象")
    lists: list[tuple[str, ...]] = []
    for key in ("only", "exclude"):
        value = raw.get(key)
        if not isinstance(value, list):
            raise jsonfile.corrupt(_SPEC, f"字段 scope.{key} 缺失或不是数组")
        if any(not isinstance(item, str) or not item for item in value):
            raise jsonfile.corrupt(_SPEC, f"字段 scope.{key} 的元素不是非空字符串")
        lists.append(tuple(value))
    return ScopeSpec(lists[0], lists[1])


def load_state(root: str) -> State | None:
    """读取工作区状态。无状态返回 `None`；格式过新退出 10，损坏退出 11。"""
    data = jsonfile.read_object(state_path(root), _SPEC)
    if data is None:
        return None
    jsonfile.schema_of(data, _SPEC)

    raw_files = data.get("files")
    if not isinstance(raw_files, dict):
        raise jsonfile.corrupt(_SPEC, "字段 files 缺失或不是对象")

    pruned = data.get("empty_dirs_pruned", False)
    if not isinstance(pruned, bool):
        raise jsonfile.corrupt(_SPEC, "字段 empty_dirs_pruned 不是布尔值")

    scope = _load_scope(data["scope"]) if "scope" in data else None
    return State(
        repo=jsonfile.require_str(data, "repo", _SPEC),
        version=jsonfile.require_str(data, "version", _SPEC),
        index=jsonfile.require_str(data, "index", _SPEC),
        checked_out_at=jsonfile.require_str(data, "checked_out_at", _SPEC),
        files={str(key): _load_record(str(key), raw) for key, raw in raw_files.items()},
        scope=scope,
        empty_dirs_pruned=pruned,
    )


def save_state(root: str, state: State) -> None:
    payload: dict[str, object] = {
        "schema": SCHEMA,
        "repo": paths.normalize(state.repo),
        "version": state.version,
        "index": state.index,
        "checked_out_at": state.checked_out_at,
    }
    if state.scope is not None:
        payload["scope"] = {"only": list(state.scope.only), "exclude": list(state.scope.exclude)}
    payload["empty_dirs_pruned"] = state.empty_dirs_pruned
    payload["files"] = {
        path: {"hash": record.hash, "size": record.size, "mtime_ns": record.mtime_ns}
        for path, record in sorted(state.files.items())
    }
    paths.write_json(state_path(root), payload)


def differs(old: State | None, new: State) -> bool:
    """是否需要重写状态：`checked_out_at` 不参与比较。"""
    if old is None:
        return True
    return (
        old.repo != new.repo
        or old.version != new.version
        or old.index != new.index
        or old.files != new.files
        or old.scope != new.scope
        or old.empty_dirs_pruned != new.empty_dirs_pruned
    )
