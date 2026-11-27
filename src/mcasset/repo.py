"""仓库访问层：扫描版本、读索引、读 jar 与 objects。

本模块是全工具**唯一**接触仓库的模块，且只允许读操作。
任何写入 `.minecraft` 路径的实现都破坏「仓库只读」。

当前覆盖 `cfg` 所需的部分：结构校验、版本号来源优先级、索引四级回退、
实例排序、实例一致性。清单生成在后续任务补齐。
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field

from . import paths
from .config import VersionRecord
from .errors import EXIT_BAD_REPO, EXIT_NOT_CONFIGURED, McassetError

VERSIONS_DIR = "versions"
INDEXES_DIR = "assets/indexes"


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
        jar_rel = f"{VERSIONS_DIR}/{name}/{name}.jar"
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
