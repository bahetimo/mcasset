"""清单层：生成与缓存清单，解析版本与索引。

经仓库访问层读仓库（只读），写出 `<MCASSET_HOME>/manifests/<version>.json`。
清单的路径空间只有一个前缀 `assets/minecraft/`；复用前必须校验 jar 元数据，
否则会静默破坏幂等。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from . import config, paths, repo
from .errors import EXIT_CORRUPT, EXIT_SCHEMA_TOO_NEW, McassetError

SCHEMA = 1
_ASSETS_PREFIX = repo.ASSETS_PREFIX
_MTIME_TOLERANCE = 2_000_000_000
_UNSAFE_NAME = re.compile(r'[\\/:*?"<>|]')


# --- 数据模型 -----------------------------------------------------------------


@dataclass(frozen=True)
class Entry:
    """清单条目：内容哈希、体积与来源。"""

    hash: str
    size: int
    source: str  # "jar" | "objects"


@dataclass
class Manifest:
    version: str
    index: str
    jar_source: str
    jar_size: int
    jar_mtime_ns: int
    files: dict[str, Entry] = field(default_factory=dict)


# --- 版本解析（5.3） -----------------------------------------------------------


@dataclass
class Match:
    """版本解析结果。`kind` 为 `found` 时 `version` 有值，否则看 `candidates`。"""

    kind: str
    version: str | None = None
    candidates: list[str] = field(default_factory=list)


def normalize_version(text: str) -> str:
    """去首尾空白，再去掉一个 `v`/`V` 前缀。"""
    value = text.strip()
    if value[:1] in ("v", "V"):
        value = value[1:]
    return value


def resolve(text: str, index_of: dict[str, str | None]) -> Match:
    """把用户输入映射到版本号，不做任何文件读写。

    候选不做排序，按输入顺序返回——排序属展示，不属解析。
    """
    wanted = normalize_version(text)
    if not wanted:
        return Match("missing", candidates=list(index_of))

    if wanted in index_of:
        return Match("found", version=wanted)

    by_index = [
        version for version, index in index_of.items() if index is not None and index == wanted
    ]
    if len(by_index) == 1:
        return Match("found", version=by_index[0])
    if len(by_index) > 1:
        return Match("ambiguous", candidates=by_index)

    by_prefix = [version for version in index_of if version.startswith(wanted)]
    if len(by_prefix) == 1:
        return Match("found", version=by_prefix[0])
    if len(by_prefix) > 1:
        return Match("ambiguous", candidates=by_prefix)

    return Match("missing", candidates=list(index_of))


# --- 范围限定（7.4） -----------------------------------------------------------


def parse_scope(text: str | None) -> list[str]:
    """把 `--only` / `--exclude` 的取值拆成规范化的范围前缀。

    允许省略 `assets/minecraft/` 前缀、混用正反斜杠、带结尾斜杠；空段忽略。
    """
    if not text:
        return []
    result: list[str] = []
    for raw in text.split(","):
        item = raw.strip().replace("\\", "/").strip("/")
        if item == _ASSETS_PREFIX.rstrip("/"):
            item = ""
        elif item.startswith(_ASSETS_PREFIX):
            item = item[len(_ASSETS_PREFIX) :].strip("/")
        if item:
            result.append(item)
    return result


def _hit(path: str, pattern: str) -> bool:
    """整段前缀匹配：`block` 不能命中 `blockstates`。"""
    return path == pattern or path.startswith(pattern + "/")


def _relative(path: str) -> str:
    """范围前缀以 `assets/minecraft/` 为基准，清单路径是完整路径。"""
    if path.startswith(_ASSETS_PREFIX):
        return path[len(_ASSETS_PREFIX) :]
    return path


@dataclass
class Scope:
    """目标集合的裁剪规则。`only` 先取，`exclude` 后剔。"""

    only: list[str] = field(default_factory=list)
    exclude: list[str] = field(default_factory=list)

    def matches(self, path: str) -> bool:
        relative = _relative(path)
        if self.only and not any(_hit(relative, item) for item in self.only):
            return False
        if any(_hit(relative, item) for item in self.exclude):
            return False
        return True

    def select(self, files: dict[str, Entry]) -> dict[str, Entry]:
        if not self.only and not self.exclude:
            return files
        return {path: entry for path, entry in files.items() if self.matches(path)}

    def unmatched(self, files: dict[str, Entry]) -> list[str]:
        """返回没有命中任何条目的范围前缀，用于提示用户写错了。"""
        patterns = [*self.only, *self.exclude]
        relative = [_relative(path) for path in files]
        return [item for item in patterns if not any(_hit(path, item) for path in relative)]


# --- 缓存位置 -----------------------------------------------------------------


def cache_name(version: str) -> str:
    """版本号来自版本 json，不能假设它一定是安全的文件名。"""
    return _UNSAFE_NAME.sub("_", version) + ".json"


def cache_path(version: str) -> str:
    return paths.join(config.manifest_dir(), cache_name(version))


# --- 生成 ---------------------------------------------------------------------


def _keep(name: str) -> bool:
    if not name.startswith(_ASSETS_PREFIX) or name == _ASSETS_PREFIX:
        return False
    if name.endswith(".class") or name.startswith("META-INF/"):
        return False
    return True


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


# --- 读取与失效 ---------------------------------------------------------------


def _corrupt(detail: str) -> McassetError:
    return McassetError(
        EXIT_CORRUPT,
        f"清单文件的内容不符合预期：{detail}。",
        "加 --rebuild 重新生成，或删除该清单文件后重试。",
    )


def _require_str(data: dict[str, object], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str):
        raise _corrupt(f"字段 {key} 缺失或不是字符串")
    return value


def _require_int(data: dict[str, object], key: str) -> int:
    value = data.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise _corrupt(f"字段 {key} 缺失或不是整数")
    return value


def load(path: str) -> Manifest | None:
    """读取清单。文件不存在返回 `None`；格式过新退出 10，损坏退出 11。"""
    if not paths.is_file(path):
        return None

    try:
        data = paths.read_json(path)
    except json.JSONDecodeError as exc:
        raise McassetError(
            EXIT_CORRUPT,
            f"清单文件无法解析：第 {exc.lineno} 行第 {exc.colno} 列：{exc.msg}。",
            "加 --rebuild 重新生成，或删除该清单文件后重试。",
        ) from exc
    except (UnicodeDecodeError, OSError) as exc:
        raise McassetError(
            EXIT_CORRUPT,
            "清单文件无法读取或不是 UTF-8 编码。",
            "加 --rebuild 重新生成，或删除该清单文件后重试。",
        ) from exc

    if not isinstance(data, dict):
        raise _corrupt("顶层应为 JSON 对象")

    schema = data.get("schema", 1)
    if isinstance(schema, bool) or not isinstance(schema, int):
        raise _corrupt("字段 schema 应为整数")
    if schema > SCHEMA:
        raise McassetError(
            EXIT_SCHEMA_TOO_NEW,
            f"清单文件的格式版本为 {schema}，高于本工具支持的 {SCHEMA}。",
            "请升级 mcasset 后再使用；降级读取会破坏该文件。",
        )

    raw_files = data.get("files")
    if not isinstance(raw_files, dict):
        raise _corrupt("字段 files 缺失或不是对象")

    files: dict[str, Entry] = {}
    for path_key, raw in raw_files.items():
        if not isinstance(raw, dict):
            raise _corrupt(f"条目 {path_key} 不是对象")
        digest = raw.get("hash")
        size = raw.get("size")
        source = raw.get("from")
        if not isinstance(digest, str):
            raise _corrupt(f"条目 {path_key} 的 hash 缺失或不是字符串")
        if isinstance(size, bool) or not isinstance(size, int):
            raise _corrupt(f"条目 {path_key} 的 size 缺失或不是整数")
        if source not in ("jar", "objects"):
            raise _corrupt(f"条目 {path_key} 的 from 应为 jar 或 objects")
        files[str(path_key)] = Entry(digest, size, str(source))

    return Manifest(
        version=_require_str(data, "version"),
        index=_require_str(data, "index"),
        jar_source=_require_str(data, "jar_source"),
        jar_size=_require_int(data, "jar_size"),
        jar_mtime_ns=_require_int(data, "jar_mtime_ns"),
        files=files,
    )


def is_stale(
    manifest: Manifest,
    version: str,
    index: str,
    instance: str,
    jar_size: int,
    jar_mtime_ns: int,
) -> bool:
    """按 4.3 判定缓存是否失效。

    jar 的元数据必须校验：清单记录的是 jar 内容的哈希，jar 变了而清单没变，
    检出结果会与状态记录不符，静默破坏幂等。
    """
    if manifest.version != version or manifest.index != index:
        return True
    if manifest.jar_source != instance:
        return True
    if manifest.jar_size != jar_size:
        return True
    return abs(manifest.jar_mtime_ns - jar_mtime_ns) > _MTIME_TOLERANCE


def save(path: str, manifest: Manifest) -> None:
    payload = {
        "schema": SCHEMA,
        "version": manifest.version,
        "index": manifest.index,
        "jar_source": manifest.jar_source,
        "jar_size": manifest.jar_size,
        "jar_mtime_ns": manifest.jar_mtime_ns,
        "count": len(manifest.files),
        "files": {
            path: {"hash": entry.hash, "size": entry.size, "from": entry.source}
            for path, entry in sorted(manifest.files.items())
        },
    }
    paths.write_json(path, payload)
