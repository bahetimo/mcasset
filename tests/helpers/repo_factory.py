"""合成仓库工厂。

在临时目录造出一个最小可用的 `.minecraft` 结构，只包含本工具会读取的部分：

    versions/<实例>/<实例>.json
    versions/<实例>/<实例>.jar
    assets/indexes/<id>.json
    assets/objects/<xx>/<hash>

jar 一律用 `ZIP_STORED` 且固定时间戳，这样「内容等长但不同」的两个 jar 体积也相等，
可以用来验证 5.5 第 5 步（内容哈希）而不被「体积不同」提前短路。
"""

from __future__ import annotations

import hashlib
import json
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

_FIXED_ZIP_TIME = (1980, 1, 1, 0, 0, 0)
_OMIT = object()


@dataclass
class _InstanceSpec:
    name: str
    client_version: object = _OMIT
    version_id: object = _OMIT
    index: object = _OMIT
    assets: object = _OMIT
    jar_files: dict[str, bytes] = field(default_factory=dict)
    jar: bool = True
    write_json: bool = True


class RepoFactory:
    """流式构造函数：`RepoFactory(root).add_index(...).add_instance(...).build()`。"""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self._indexes: dict[str, dict[str, bytes]] = {}
        self._instances: list[_InstanceSpec] = []

    def add_index(self, index_id: str, objects: dict[str, bytes] | None = None) -> RepoFactory:
        """`objects` 的键形如 `minecraft/textures/block/stone.png`（不含 `assets/` 前缀）。"""
        self._indexes[index_id] = dict(objects or {})
        return self

    def add_instance(
        self,
        name: str,
        *,
        client_version: object = _OMIT,
        version_id: object = _OMIT,
        index: object = _OMIT,
        assets: object = _OMIT,
        jar_files: dict[str, bytes] | None = None,
        jar: bool = True,
        write_json: bool = True,
    ) -> RepoFactory:
        """三个字段的语义：`_OMIT` 用 `name` 补默认值，`None` 表示不写该字段。"""
        self._instances.append(
            _InstanceSpec(
                name=name,
                client_version=client_version,
                version_id=version_id,
                index=index,
                assets=assets,
                jar_files=dict(jar_files or {}),
                jar=jar,
                write_json=write_json,
            )
        )
        return self

    def build(self) -> Path:
        (self.root / "versions").mkdir(parents=True, exist_ok=True)
        (self.root / "assets" / "indexes").mkdir(parents=True, exist_ok=True)
        (self.root / "assets" / "objects").mkdir(parents=True, exist_ok=True)
        for index_id, objects in self._indexes.items():
            self._write_index(index_id, objects)
        for spec in self._instances:
            self._write_instance(spec)
        return self.root

    def _write_index(self, index_id: str, objects: dict[str, bytes]) -> None:
        payload: dict[str, object] = {"objects": {}}
        entries: dict[str, object] = {}
        for key, data in objects.items():
            digest = hashlib.sha1(data).hexdigest()
            target = self.root / "assets" / "objects" / digest[:2] / digest
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            entries[key] = {"hash": digest, "size": len(data)}
        payload["objects"] = entries
        path = self.root / "assets" / "indexes" / f"{index_id}.json"
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def _write_instance(self, spec: _InstanceSpec) -> None:
        instance_dir = self.root / "versions" / spec.name
        instance_dir.mkdir(parents=True, exist_ok=True)
        if spec.write_json:
            (instance_dir / f"{spec.name}.json").write_text(
                json.dumps(self._meta(spec), ensure_ascii=False, indent=2), encoding="utf-8"
            )
        if spec.jar:
            with zipfile.ZipFile(
                instance_dir / f"{spec.name}.jar", "w", zipfile.ZIP_STORED
            ) as archive:
                for entry, data in spec.jar_files.items():
                    info = zipfile.ZipInfo(entry, date_time=_FIXED_ZIP_TIME)
                    info.compress_type = zipfile.ZIP_STORED
                    archive.writestr(info, data)

    @staticmethod
    def _meta(spec: _InstanceSpec) -> dict[str, object]:
        meta: dict[str, object] = {}
        client_version = spec.name if spec.client_version is _OMIT else spec.client_version
        version_id = spec.name if spec.version_id is _OMIT else spec.version_id
        index = "5" if spec.index is _OMIT else spec.index
        if client_version is not None:
            meta["clientVersion"] = client_version
        if version_id is not None:
            meta["id"] = version_id
        if index is not None:
            meta["assetIndex"] = {"id": index}
        if spec.assets is not _OMIT and spec.assets is not None:
            meta["assets"] = spec.assets
        return meta


def minimal_repo(root: str | Path, version: str = "1.20.1", index: str = "5") -> Path:
    """一个版本、一个实例、一个空索引的最小可用仓库。"""
    return (
        RepoFactory(root)
        .add_index(index)
        .add_instance("Vanilla", client_version=version, index=index)
        .build()
    )
