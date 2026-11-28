"""索引解析：从版本 json 的字段回退到索引文件，再把用户输入映射到版本号。

只判断文件是否存在与字段是否可读；索引条目的内容属于读取层。
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator

from .. import paths
from ..errors import EXIT_VERSION_NOT_FOUND, McassetError
from .layout import INDEXES_DIR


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
