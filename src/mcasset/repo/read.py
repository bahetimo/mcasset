"""读取：索引条目、objects 与 jar。

索引是外部数据，损坏时会静默产出缺文件的检出结果，因此按「部分失败」中止。
"""

from __future__ import annotations

import json
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager

from .. import paths
from ..errors import EXIT_PARTIAL, McassetError
from .layout import ASSETS_PREFIX, INDEXES_DIR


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
