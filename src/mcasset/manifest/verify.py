"""清单引用核对：objects 与 jar 条目是否仍在仓库、体积是否一致。

只读仓库，不重算内容哈希：重算等于把 objects 全读一遍，verify 会退化成第二次
检出。清单是否过期也在这里判断，但只作为报告字段，不改变核对结果。
"""

from __future__ import annotations

from dataclasses import dataclass

from .. import paths, progress, repo
from .model import Manifest
from .store import is_stale


@dataclass(frozen=True)
class ReferenceReport:
    """一份清单的引用核对结果；三个列表按路径升序。"""

    total: int
    missing: tuple[str, ...]
    size_mismatch: tuple[str, ...]
    unverifiable: int
    jar_missing: bool
    jar_meta: str | None  # "size" | "mtime" | None
    jar_abs: str

    @property
    def has_issues(self) -> bool:
        return bool(self.missing or self.size_mismatch or self.unverifiable)


def verify(
    manifest: Manifest,
    repo_root: str,
    *,
    on_progress: progress.ProgressCallback | None = None,
) -> ReferenceReport:
    """核对一份清单；jar 无法打开时抛退出码 8。"""
    jar_abs = paths.join(repo_root, repo.instance_jar_rel(manifest.jar_source))
    info = paths.stat_ns(jar_abs)
    jar_missing = info is None
    jar_meta: str | None = None
    members: dict[str, int] = {}

    if info is not None:
        size, mtime_ns = info
        if manifest.jar_size != size:
            jar_meta = "size"
        elif is_stale(
            manifest,
            manifest.version,
            manifest.index,
            manifest.jar_source,
            size,
            mtime_ns,
        ):
            jar_meta = "mtime"

        with repo.open_jar(jar_abs) as archive:
            for member in archive.infolist():
                if member.is_dir():
                    continue
                members[repo.member_name(member.filename)] = member.file_size

    missing: list[str] = []
    size_mismatch: list[str] = []
    unverifiable = (
        sum(1 for entry in manifest.files.values() if entry.source == "jar") if jar_missing else 0
    )

    tracker = progress.Tracker(
        on_progress,
        label=progress.verify_label(manifest.version),
        action=progress.ACTION_VERIFY,
        total=len(manifest.files),
        bytes_total=sum(entry.size for entry in manifest.files.values()),
    )
    tracker.start()
    for path in sorted(manifest.files):
        entry = manifest.files[path]
        if entry.source == "objects":
            object_info = paths.stat_ns(repo.object_path(repo_root, entry.hash))
            if object_info is None:
                missing.append(path)
            elif object_info[0] != entry.size:
                size_mismatch.append(path)
        elif not jar_missing:
            actual = members.get(path)
            if actual is None:
                missing.append(path)
            elif actual != entry.size:
                size_mismatch.append(path)
        tracker.item(path, entry.size)
    tracker.finish()

    return ReferenceReport(
        total=len(manifest.files),
        missing=tuple(missing),
        size_mismatch=tuple(size_mismatch),
        unverifiable=unverifiable,
        jar_missing=jar_missing,
        jar_meta=jar_meta,
        jar_abs=jar_abs,
    )
