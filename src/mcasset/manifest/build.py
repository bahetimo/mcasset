"""清单生成：读索引条目与 jar 内容，合成完整清单。"""

from __future__ import annotations

from .. import paths, pathsafety, repo
from ..errors import EXIT_PARTIAL, McassetError
from ..repo import ASSETS_PREFIX
from .model import Entry, Manifest

_INVALID_HINT = "该路径可能逃出工作区或导出目录；请检查仓库的索引或 jar 是否被篡改。"


def _reject_unsafe(name: str) -> None:
    if not pathsafety.is_safe_manifest_path(name):
        raise McassetError(
            EXIT_PARTIAL,
            f"清单中的路径不合法：{name}。",
            _INVALID_HINT,
        )


def _keep(name: str) -> bool:
    if not name.startswith(ASSETS_PREFIX) or name == ASSETS_PREFIX:
        return False
    return not name.endswith(".class") and not name.startswith("META-INF/")


def _dedupe_case(files: dict[str, Entry]) -> int:
    """忽略大小写后相同的路径只留一条，返回处理的组数。

    Windows 文件系统不区分大小写，两条这样的路径会写到同一个文件，后写覆盖先写。
    保留字符串较短者，等长取字典序小者，保证结果确定。
    """
    groups: dict[str, list[str]] = {}
    for path in files:
        groups.setdefault(path.lower(), []).append(path)

    dropped = 0
    for variants in groups.values():
        if len(variants) < 2:
            continue
        keep = min(variants, key=lambda item: (len(item), item))
        for other in variants:
            if other != keep:
                files.pop(other)
        dropped += 1
    return dropped


def build(
    repo_root: str,
    version: str,
    index: str,
    instance: str,
    jar_abs: str,
) -> tuple[Manifest, list[str]]:
    """生成全量清单，返回 `(清单, 警告)`。警告已去掉 `警告：` 前缀。"""
    files: dict[str, Entry] = {}
    missing: list[str] = []

    for full, digest, size in repo.iter_index_entries(repo_root, index):
        _reject_unsafe(full)
        if not paths.is_file(repo.object_path(repo_root, digest)):
            missing.append(full)
            continue
        files[full] = Entry(digest, size, "objects")

    with repo.open_jar(jar_abs) as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            name = repo.member_name(info.filename)
            if not _keep(name):
                continue
            _reject_unsafe(name)
            with archive.open(info) as handle:
                digest = paths.sha1_stream(handle)
            files[name] = Entry(digest, info.file_size, "jar")

    dropped = _dedupe_case(files)
    jar_size, jar_mtime_ns = paths.stat_ns(jar_abs) or (0, 0)

    warnings: list[str] = []
    if missing:
        lines = [f"{len(missing)} 个资源文件缺失，已跳过："]
        lines.extend(f"  {path}" for path in missing[:20])
        if len(missing) > 20:
            lines.append(f"…（共 {len(missing)} 项）")
        warnings.append("\n".join(lines))
    if dropped:
        warnings.append(f"清单中有 {dropped} 组路径仅大小写不同，已各保留一条。")

    manifest = Manifest(
        version=version,
        index=index,
        jar_source=instance,
        jar_size=jar_size,
        jar_mtime_ns=jar_mtime_ns,
        files=files,
    )
    return manifest, warnings
