"""仓库访问层：扫描版本、读索引、读 jar 与 objects。

本模块是全工具**唯一**接触仓库的模块，且只允许读操作。
任何写入 `.minecraft` 路径的实现都破坏「仓库只读」。

当前覆盖 `cfg` 所需的部分：结构校验、版本号来源优先级、索引四级回退、
实例排序、实例一致性。清单生成在后续任务补齐。
"""

from __future__ import annotations

import json
import re
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

from . import jsonfile, paths, settings
from .errors import (
    EXIT_BAD_REPO,
    EXIT_NOT_CONFIGURED,
    EXIT_PARTIAL,
    EXIT_VERSION_NOT_FOUND,
    McassetError,
)

VERSIONS_DIR = "versions"
INDEXES_DIR = "assets/indexes"
OBJECTS_DIR = "assets/objects"
ASSETS_PREFIX = "assets/minecraft/"


# --- 结构校验 -------------------------------------------------


def validate(repo: str) -> None:
    if not paths.exists(repo) or not paths.is_dir(repo):
        raise McassetError(
            EXIT_NOT_CONFIGURED,
            f"路径不存在或不是目录：{paths.display(repo)}。",
            "请确认传入的是 .minecraft 根目录。",
        )

    versions = paths.join(repo, VERSIONS_DIR)
    if not paths.is_dir(versions):
        raise McassetError(
            EXIT_BAD_REPO,
            f"仓库缺少 {VERSIONS_DIR} 目录：{paths.display(versions)}。",
            "请确认路径指向 .minecraft 根目录，而非其子目录。",
        )

    indexes = paths.join(repo, INDEXES_DIR)
    if not paths.is_dir(indexes):
        raise McassetError(
            EXIT_BAD_REPO,
            f"仓库缺少 {INDEXES_DIR} 目录：{paths.display(indexes)}。",
            "请确认路径指向 .minecraft 根目录，而非其子目录。",
        )
    if not any(name.endswith(".json") for name in paths.listdir(indexes)):
        raise McassetError(
            EXIT_BAD_REPO,
            f"{INDEXES_DIR} 下没有任何索引文件。",
            "请在启动器中启动一次游戏以补全资源索引，然后重试。",
        )


# --- 扫描 ---------------------------------------------------------------------


@dataclass
class _Instance:
    name: str
    index: str | None
    tried: list[str]
    jar_rel: str
    jar_abs: str
    jar_exists: bool
    jar_size: int


@dataclass
class ScanResult:
    versions: dict[str, VersionRecord] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    # 仅用于 `cfg` 的多实例明细展示；`repo-scan.json` 只保存默认实例的体积
    instance_sizes: dict[str, dict[str, int | None]] = field(default_factory=dict)


def scan(repo: str) -> ScanResult:
    """扫描 `versions/`，按版本号聚合实例。"""
    result = ScanResult()
    groups: dict[str, list[_Instance]] = {}

    versions_root = paths.join(repo, VERSIONS_DIR)
    for name in paths.listdir(versions_root):
        instance_dir = paths.join(versions_root, name)
        if not paths.is_dir(instance_dir):
            continue

        data, warning = _read_version_json(paths.join(instance_dir, f"{name}.json"), name)
        if warning:
            result.warnings.append(warning)

        version = _version_of(data, name)
        index, tried = _resolve_index(repo, data, version)
        jar_rel = instance_jar_rel(name)
        jar_abs = paths.join(repo, jar_rel)
        jar_exists = paths.is_file(jar_abs)

        groups.setdefault(version, []).append(
            _Instance(
                name=name,
                index=index,
                tried=tried,
                jar_rel=jar_rel,
                jar_abs=jar_abs,
                jar_exists=jar_exists,
                jar_size=paths.size(jar_abs) if jar_exists else 0,
            )
        )

    for version in sorted(groups):
        instances = sorted(groups[version], key=lambda item: _instance_order(item.name, version))
        consistent, reason = _consistency(instances)
        selected = instances[0]  # 5.4 排序后的第一个即为默认实例
        result.versions[version] = VersionRecord(
            index=selected.index,
            index_error=selected.tried if selected.index is None else None,
            instances=[item.name for item in instances],
            consistent=consistent,
            reason=reason,
            selected=selected.name,
            jar_path=selected.jar_rel,
            jar_size=selected.jar_size,
        )
        result.instance_sizes[version] = {
            item.name: (item.jar_size if item.jar_exists else None) for item in instances
        }

    return result


def _read_version_json(path: str, name: str) -> tuple[dict[str, object], str | None]:
    if not paths.is_file(path):
        return {}, f"版本目录 {name} 缺少 {name}.json，已按目录名推断版本号。"
    try:
        data = paths.read_json(path)
    except (json.JSONDecodeError, UnicodeDecodeError, OSError):
        return {}, f"版本 json 无法解析：{paths.display(path)}，已按目录名推断版本号。"
    if not isinstance(data, dict):
        return {}, f"版本 json 顶层不是对象：{paths.display(path)}，已按目录名推断版本号。"
    return data, None


def _version_of(data: dict[str, object], dirname: str) -> str:
    """按 `clientVersion` → `id` → 目录名的顺序确定版本号。"""
    for key in ("clientVersion", "id"):
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return dirname


_XYZ = re.compile(r"^(\d+)\.(\d+)\.\d+$")


def _index_candidates(data: dict[str, object], version: str) -> Iterator[str]:
    """索引三级候选，按尝试顺序产出，可能重复。

    第 3 级只接受严格的 `X.Y.Z`：用正则而不是切分，避免 `1.7`（两段）与
    `1.7.10-pre1`（带后缀）被误截成 `1.7`。
    """
    asset_index = data.get("assetIndex")
    if isinstance(asset_index, dict):
        value = asset_index.get("id")
        if isinstance(value, str) and value.strip():
            yield value.strip()

    assets = data.get("assets")
    if isinstance(assets, str) and assets.strip():
        yield assets.strip()

    matched = _XYZ.match(version)
    if matched:
        yield f"{matched.group(1)}.{matched.group(2)}"


def _resolve_index(
    repo: str, data: dict[str, object], version: str
) -> tuple[str | None, list[str]]:
    """按 `assetIndex.id` → `assets` → 主次段逐级尝试。

    命中即返回 `(索引 id, [])`；全部失败返回 `(None, 已尝试的文件名)`，按尝试顺序、已去重。
    只判断索引文件是否存在，不解析其内容——索引内容属于清单层的职责。
    """
    tried: list[str] = []
    for candidate in _index_candidates(data, version):
        file_name = f"{candidate}.json"
        if file_name in tried:
            continue
        tried.append(file_name)
        if paths.is_file(paths.join(repo, INDEXES_DIR, file_name)):
            return candidate, []
    return None, tried


def _instance_order(name: str, version: str) -> tuple[int, int, str]:
    """实例排序：与版本号同名者优先，其次名字短者，最后字典序。"""
    return (0 if name == version else 1, len(name), name)


def _consistency(instances: list[_Instance]) -> tuple[bool, str | None]:
    """按索引 → 缺 jar → 体积 → 内容的顺序判定，命中即短路。"""
    if len(instances) == 1:
        return True, None
    if len({item.index for item in instances}) > 1:
        return False, "索引不同"
    if any(not item.jar_exists for item in instances):
        return False, "缺 jar"
    if len({item.jar_size for item in instances}) > 1:
        return False, "体积不同"
    if len({paths.sha1_file(item.jar_abs) for item in instances}) > 1:
        return False, "内容不同"
    return True, None


# --- 读取：版本 json、索引、objects、jar ---------------------------------------


def instance_jar_rel(instance: str) -> str:
    """该实例的 jar 相对路径，形如 `versions/<实例>/<实例>.jar`。

    目录名与 jar 名相同是本工具与启动器共同依赖的约定，扫描阶段同样如此。
    """
    return f"{VERSIONS_DIR}/{instance}/{instance}.jar"


def _version_json_rel(jar_rel: str) -> str:
    """由 jar 的相对路径推出同名版本 json 的相对路径。"""
    base, dot, _ = jar_rel.rpartition(".")
    return f"{base}.json" if dot else f"{jar_rel}.json"


def _instance_of(jar_rel: str) -> str:
    """从 `versions/<实例>/<实例>.jar` 取实例名，用作版本号的兜底来源。"""
    name = jar_rel.replace("\\", "/").rpartition("/")[2]
    stem, dot, _ = name.rpartition(".")
    return stem if dot else name


def load_version_json(path: str) -> dict[str, object]:
    """读取版本 json。文件消失或无法解析时按「版本未找到」处理，并提示重扫。"""
    hint = "扫描结果可能已过期，请重新执行 mcasset cfg。"
    if not paths.is_file(path):
        raise McassetError(
            EXIT_VERSION_NOT_FOUND,
            f"版本 json 不存在：{paths.display(path)}。",
            hint,
        )
    try:
        data = paths.read_json(path)
    except (json.JSONDecodeError, UnicodeDecodeError, OSError) as exc:
        raise McassetError(
            EXIT_VERSION_NOT_FOUND,
            f"版本 json 无法解析：{paths.display(path)}。",
            hint,
        ) from exc
    if not isinstance(data, dict):
        raise McassetError(
            EXIT_VERSION_NOT_FOUND,
            f"版本 json 顶层不是对象：{paths.display(path)}。",
            hint,
        )
    return data


def resolve_index_of(repo: str, jar_rel: str) -> tuple[str | None, list[str]]:
    """按该 jar 指向的版本 json 重新解析索引，返回 `(索引 id, 尝试过的文件名)`。

    路径取自扫描记录的 `jar_path`，而不是按实例名重新拼：检出读的必须是扫描时
    认定的那个版本 json。与 `cfg` 的扫描走同一套回退规则，但不复用扫描结果——
    仓库可能已补全索引文件。
    """
    data = load_version_json(paths.join(repo, _version_json_rel(jar_rel)))
    return _resolve_index(repo, data, _version_of(data, _instance_of(jar_rel)))


def object_path(repo: str, digest: str) -> str:
    return paths.join(repo, OBJECTS_DIR, digest[:2], digest)


def _assets_path(key: str) -> str | None:
    """把索引键补成 `assets/` 前缀的完整路径；不属于本产品范围的返回 `None`。"""
    name = key.replace("\\", "/").strip().lstrip("/")
    if not name:
        return None
    if not name.startswith("assets/"):
        name = "assets/" + name
    if not name.startswith(ASSETS_PREFIX) or name == ASSETS_PREFIX:
        return None
    return name


def iter_index_entries(repo: str, index: str) -> Iterator[tuple[str, str, int]]:
    """产出索引里的 `(完整路径, 哈希, 体积)`，路径空间为 `assets/minecraft/`。

    索引文件存在但无法解析或条目字段缺失时按「部分失败」处理：索引是外部数据，
    损坏会静默产出缺文件的检出结果，宁可中止。
    """
    path = paths.join(repo, INDEXES_DIR, f"{index}.json")
    name = f"{index}.json"
    try:
        data = paths.read_json(path)
    except json.JSONDecodeError as exc:
        raise McassetError(
            EXIT_PARTIAL,
            f"索引 {name} 无法解析：第 {exc.lineno} 行第 {exc.colno} 列。",
            "请确认仓库完整；该索引文件可能已损坏，可在启动器中重新补全。",
        ) from exc
    except (UnicodeDecodeError, OSError) as exc:
        raise McassetError(
            EXIT_PARTIAL,
            f"索引 {name} 无法读取：{paths.display(path)}。",
            "请确认仓库完整；该索引文件可能已损坏，可在启动器中重新补全。",
        ) from exc

    raw_objects = data.get("objects") if isinstance(data, dict) else None
    if not isinstance(raw_objects, dict):
        raise McassetError(
            EXIT_PARTIAL,
            f"索引 {name} 缺少 objects 字段。",
            "请确认仓库完整；该索引文件可能已损坏，可在启动器中重新补全。",
        )

    for key, raw in raw_objects.items():
        full = _assets_path(str(key))
        if full is None:
            continue
        digest = raw.get("hash") if isinstance(raw, dict) else None
        size = raw.get("size") if isinstance(raw, dict) else None
        if not isinstance(digest, str) or isinstance(size, bool) or not isinstance(size, int):
            raise McassetError(
                EXIT_PARTIAL,
                f"索引 {name} 的条目 {key} 缺少 hash 或 size。",
                "请确认仓库完整；该索引文件可能已损坏，可在启动器中重新补全。",
            )
        yield full, digest, size


@contextmanager
def open_jar(jar_abs: str) -> Iterator[zipfile.ZipFile]:
    if not paths.is_file(jar_abs):
        raise McassetError(
            EXIT_PARTIAL,
            f"版本 jar 不存在：{paths.display(jar_abs)}。",
            "请重新执行 mcasset cfg 确认实例完整，或在启动器中补全该版本。",
        )
    try:
        archive = zipfile.ZipFile(paths.fs(jar_abs))
    except (zipfile.BadZipFile, OSError) as exc:
        raise McassetError(
            EXIT_PARTIAL,
            f"版本 jar 无法打开：{paths.display(jar_abs)}。",
            "该文件可能已损坏，请重新下载该版本后重试。",
        ) from exc
    try:
        yield archive
    finally:
        archive.close()


def member_name(raw: str) -> str:
    """jar 条目名归一：反斜杠视为分隔符，去掉前导斜杠。

    少数第三方 jar 用反斜杠写条目名，不归一会让同一资源在清单里出现两份。
    """
    return raw.replace("\\", "/").lstrip("/")


# --- 扫描结果（repo-scan.json） -----------------------------------------------

SCAN_NAME = "repo-scan.json"
SCAN_SCHEMA = 1

_SCAN_SPEC = jsonfile.Spec(SCAN_NAME, SCAN_SCHEMA, "删除该文件后重新执行 mcasset cfg <仓库路径>。")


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


def scan_file() -> str:
    return paths.join(settings.home(), SCAN_NAME)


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
        "schema": SCAN_SCHEMA,
        "repo": paths.normalize(scan.repo),
        "scanned_at": scan.scanned_at,
        "versions": {version: record.to_json() for version, record in scan.versions.items()},
    }
    paths.write_json(scan_file(), payload)

