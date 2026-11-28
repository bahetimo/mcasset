"""仓库域的数据模型：扫描结果里的一条版本记录，以及整份扫描结果。"""

from __future__ import annotations

from dataclasses import dataclass, field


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
