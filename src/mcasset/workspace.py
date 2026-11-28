"""工作区层：读写工作区状态，比对差异。

只碰工作区，不接触仓库。状态文件位于工作区的 `.mcasset/state.json`，
它同时是「该目录已有快照」的唯一判据。改动判定用 `stat` 短路 + 按需哈希。

本模块不导入 `repo` 与 `manifest`：计划的输入是「目标集合」与「当前状态」，
目标条目只要求具备 `hash` / `size` / `source` 三个属性，用 `TargetEntry` 描述，
避免把清单的数据模型绑进来。
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Mapping, Protocol

from . import config, paths
from .errors import EXIT_CORRUPT, EXIT_PARTIAL, EXIT_SCHEMA_TOO_NEW, McassetError

STATE_DIR = ".mcasset"
STATE_NAME = "state.json"
SCHEMA = 1

# 抵消文件系统时间粒度（FAT/exFAT 为 2 秒）与跨文件系统复制的舍入
MTIME_TOLERANCE = 2_000_000_000

Physical = str  # "missing" | "unchanged" | "modified"


class TargetEntry(Protocol):
    """目标集合里的条目所需的结构：三者都是清单条目的字段。"""

    hash: str
    size: int
    source: str


class DirStatus(Enum):
    """当前目录相对本次检出的状态。"""

    FULL = "full"
    INCREMENTAL = "incremental"
    REPO_MISMATCH = "repo_mismatch"
    FOREIGN = "foreign"


# --- 状态模型 -----------------------------------------------------------------


@dataclass(frozen=True)
class Record:
    """一条状态记录。`size` / `mtime_ns` 缺失表示旧格式只记了哈希。"""

    hash: str
    size: int | None = None
    mtime_ns: int | None = None


@dataclass
class State:
    repo: str
    version: str
    index: str
    checked_out_at: str
    files: dict[str, Record] = field(default_factory=dict)


@dataclass(frozen=True)
class Write:
    path: str
    entry: TargetEntry
    kind: str  # "add" | "update"


@dataclass
class Plan:
    """一次检出的完整计划。计数口径见规格 7.1。"""

    writes: list[Write] = field(default_factory=list)
    removes: list[str] = field(default_factory=list)
    skips: list[str] = field(default_factory=list)
    kept: dict[str, Record] = field(default_factory=dict)
    drops: list[str] = field(default_factory=list)
    added: int = 0
    updated: int = 0
    removed: int = 0
    skipped: int = 0
    refreshed: bool = False

    @property
    def required_bytes(self) -> int:
        return sum(write.entry.size for write in self.writes)

    @property
    def empty(self) -> bool:
        return not (self.added or self.updated or self.removed or self.skipped)


# --- 位置与目录判定 -----------------------------------------------------------


def state_path(root: str) -> str:
    return paths.join(root, STATE_DIR, STATE_NAME)


def same_repo(left: str, right: str) -> bool:
    """路径比较忽略大小写：Windows 上 `D:/Games` 与 `d:/games` 是同一个目录。"""
    return os.path.normcase(paths.normalize(left)) == os.path.normcase(paths.normalize(right))


def content_count(root: str) -> int:
    """目录里除 `.mcasset/` 之外的直接子项数。"""
    return sum(1 for name in paths.listdir(root) if name != STATE_DIR)


def classify(root: str, repo_root: str, state: State | None) -> DirStatus:
    """按 6.3 / 7.2 判定，状态由调用方传入，避免同一次检出读两遍。"""
    if state is not None:
        return DirStatus.INCREMENTAL if same_repo(state.repo, repo_root) else DirStatus.REPO_MISMATCH
    if paths.is_dir(paths.join(root, STATE_DIR)):
        return DirStatus.FULL
    return DirStatus.FOREIGN if content_count(root) else DirStatus.FULL


def dir_status(root: str, repo_root: str) -> DirStatus:
    """读取状态并判定。`state.json` 损坏或过新时抛错，由命令层渲染。"""
    return classify(root, repo_root, load_state(root))


# --- 状态读写 -----------------------------------------------------------------


def _corrupt(detail: str) -> McassetError:
    return McassetError(
        EXIT_CORRUPT,
        f"工作区状态文件的内容不符合预期：{detail}。",
        "删除 .mcasset/ 目录后重新检出（已检出的文件不会被删除）。",
    )


def _require_str(data: dict[str, object], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str):
        raise _corrupt(f"字段 {key} 缺失或不是字符串")
    return value


def _load_record(path_key: str, raw: object) -> Record:
    if isinstance(raw, str):  # 旧格式：只记哈希
        return Record(raw)
    if not isinstance(raw, dict):
        raise _corrupt(f"条目 {path_key} 不是对象")
    digest = raw.get("hash")
    size = raw.get("size")
    mtime_ns = raw.get("mtime_ns")
    if not isinstance(digest, str):
        raise _corrupt(f"条目 {path_key} 的 hash 缺失或不是字符串")
    if isinstance(size, bool) or not isinstance(size, int):
        raise _corrupt(f"条目 {path_key} 的 size 缺失或不是整数")
    if isinstance(mtime_ns, bool) or not isinstance(mtime_ns, int):
        raise _corrupt(f"条目 {path_key} 的 mtime_ns 缺失或不是整数")
    return Record(digest, size, mtime_ns)


def load_state(root: str) -> State | None:
    """读取工作区状态。无状态返回 `None`；格式过新退出 10，损坏退出 11。"""
    path = state_path(root)
    if not paths.is_file(path):
        return None

    try:
        data = paths.read_json(path)
    except json.JSONDecodeError as exc:
        raise McassetError(
            EXIT_CORRUPT,
            f"工作区状态文件无法解析：第 {exc.lineno} 行第 {exc.colno} 列：{exc.msg}。",
            "删除 .mcasset/ 目录后重新检出（已检出的文件不会被删除）。",
        ) from exc
    except (UnicodeDecodeError, OSError) as exc:
        raise McassetError(
            EXIT_CORRUPT,
            "工作区状态文件无法读取或不是 UTF-8 编码。",
            "删除 .mcasset/ 目录后重新检出（已检出的文件不会被删除）。",
        ) from exc

    if not isinstance(data, dict):
        raise _corrupt("顶层应为 JSON 对象")

    schema = data.get("schema", 1)
    if isinstance(schema, bool) or not isinstance(schema, int):
        raise _corrupt("字段 schema 应为整数")
    if schema > SCHEMA:
        raise McassetError(
            EXIT_SCHEMA_TOO_NEW,
            f"工作区状态文件的格式版本为 {schema}，高于本工具支持的 {SCHEMA}。",
            "请升级 mcasset 后再使用；降级读取会破坏该文件。",
        )

    raw_files = data.get("files")
    if not isinstance(raw_files, dict):
        raise _corrupt("字段 files 缺失或不是对象")

    return State(
        repo=_require_str(data, "repo"),
        version=_require_str(data, "version"),
        index=_require_str(data, "index"),
        checked_out_at=_require_str(data, "checked_out_at"),
        files={str(key): _load_record(str(key), raw) for key, raw in raw_files.items()},
    )


def save_state(root: str, state: State) -> None:
    payload = {
        "schema": SCHEMA,
        "repo": paths.normalize(state.repo),
        "version": state.version,
        "index": state.index,
        "checked_out_at": state.checked_out_at,
        "files": {
            path: {"hash": record.hash, "size": record.size, "mtime_ns": record.mtime_ns}
            for path, record in sorted(state.files.items())
        },
    }
    paths.write_json(state_path(root), payload)


def differs(old: State | None, new: State) -> bool:
    """按 7.3 判定是否需要重写状态：`checked_out_at` 不参与比较。"""
    if old is None:
        return True
    return (
        old.repo != new.repo
        or old.version != new.version
        or old.index != new.index
        or old.files != new.files
    )


# --- 改动判定（4.4.1） ---------------------------------------------------------


def _physical(root: str, path: str, record: Record) -> tuple[Physical, Record]:
    """`stat` 短路 + 按需哈希，返回物理现状与（可能被回写的）记录。

    读取失败不能当成「已改动」：那会让被占用的文件永久跳过，且不给任何提示。
    这里按部分失败报出，由命令层中止并给出路径。
    """
    info = paths.stat_ns(paths.join(root, path))
    if info is None:
        return "missing", record
    size, mtime_ns = info

    if record.size is not None and record.mtime_ns is not None:
        if size == record.size and abs(mtime_ns - record.mtime_ns) <= MTIME_TOLERANCE:
            return "unchanged", record

    try:
        digest = paths.sha1_file(paths.join(root, path))
    except OSError as exc:
        reason = getattr(exc, "strerror", None) or str(exc) or type(exc).__name__
        raise McassetError(
            EXIT_PARTIAL,
            f"读取 {path} 时失败：{reason}。",
            "该文件可能被其他程序占用；关闭后重新执行即可，状态记录未被修改。",
        ) from exc

    if digest == record.hash:
        # 只改了元数据：就地刷新 size / mtime_ns，不产生文件写入
        return "unchanged", Record(record.hash, size, mtime_ns)
    return "modified", record


# --- 计划（7.1） ---------------------------------------------------------------


def plan(
    target: Mapping[str, TargetEntry],
    state: State | None,
    root: str,
    *,
    force: bool = False,
    in_scope: Callable[[str], bool] | None = None,
) -> Plan:
    """把「目标集合」与「状态 + 磁盘现状」合成 8 类动作。

    `target` 已按范围裁剪；`in_scope` 用于筛出范围内的状态记录，范围外的记录
    原样保留，既不写也不删。
    """
    scope = in_scope or (lambda _path: True)
    records = state.files if state is not None else {}
    result = Plan()

    for path in sorted(target):
        entry = target[path]
        record = records.get(path)
        if record is None:
            result.writes.append(Write(path, entry, "add"))
            continue

        status, current = _physical(root, path, record)
        result.refreshed = result.refreshed or current is not record

        if entry.hash == record.hash:
            if status == "missing":
                result.writes.append(Write(path, entry, "add"))
            elif status == "unchanged":
                result.kept[path] = current
            elif force:
                result.writes.append(Write(path, entry, "update"))
            else:
                result.skips.append(path)
        elif status == "modified" and not force:
            result.skips.append(path)
        else:
            result.writes.append(Write(path, entry, "update"))

    for path in sorted(item for item in records if scope(item) and item not in target):
        record = records[path]
        status, current = _physical(root, path, record)
        result.refreshed = result.refreshed or current is not record

        if status == "missing":
            result.drops.append(path)
        elif status == "modified" and not force:
            result.skips.append(path)
        else:
            result.removes.append(path)

    result.added = sum(1 for write in result.writes if write.kind == "add")
    result.updated = sum(1 for write in result.writes if write.kind == "update")
    result.removed = len(result.removes)
    result.skipped = len(result.skips)
    return result


def next_state(
    old: State | None,
    result: Plan,
    stats: Mapping[str, tuple[int, int]],
    *,
    repo: str,
    version: str,
    index: str,
    checked_out_at: str,
    in_scope: Callable[[str], bool] | None = None,
) -> State:
    """把本次结果并进状态：范围内以本次为准，范围外原样保留。"""
    scope = in_scope or (lambda _path: True)
    files: dict[str, Record] = {}
    if old is not None:
        files = {path: record for path, record in old.files.items() if not scope(path)}
    files.update(result.kept)

    # 跳过是「不动」：记录必须原样留存，否则下次执行会把它当成初次写入而覆盖
    for path in result.skips:
        record = old.files.get(path) if old is not None else None
        if record is not None:
            files[path] = record

    for write in result.writes:
        size, mtime_ns = stats[write.path]
        files[write.path] = Record(write.entry.hash, size, mtime_ns)

    for path in result.removes:
        files.pop(path, None)
    for path in result.drops:
        files.pop(path, None)

    return State(
        repo=paths.normalize(repo),
        version=version,
        index=index,
        checked_out_at=checked_out_at,
        files=files,
    )


def clock() -> str:
    return config.now_iso()
