"""`manifest.py`：版本解析、范围裁剪、清单生成与失效判定。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from helpers.repo_factory import RepoFactory
from mcasset import manifest
from mcasset import repo as repo_mod
from mcasset.errors import EXIT_CORRUPT, EXIT_PARTIAL, EXIT_SCHEMA_TOO_NEW, McassetError

JAR_FILES = {
    "assets/minecraft/textures/block/stone.png": b"stone",
    "assets/minecraft/lang/en_us.json": b"{}",
    "assets/realms/textures/x.png": b"x",
    "data/minecraft/recipe/x.json": b"{}",
    "META-INF/MANIFEST.MF": b"x",
    "pack.mcmeta": b"{}",
}


def _repo(tmp_path: Path, objects: dict[str, bytes] | None = None) -> Path:
    return (
        RepoFactory(tmp_path / "repo")
        .add_index("5", objects)
        .add_instance("Vanilla", client_version="1.20.1", index="5", jar_files=JAR_FILES)
        .build()
    )


def _build(root: Path) -> tuple[manifest.Manifest, list[str]]:
    jar = root / "versions" / "Vanilla" / "Vanilla.jar"
    return manifest.build(str(root), "1.20.1", "5", "Vanilla", str(jar))


# --- 版本解析 -----------------------------------------------------------------


def test_resolve_exact_match() -> None:
    match = repo_mod.resolve("1.20.1", {"1.20.1": "5"})
    assert (match.kind, match.version) == ("found", "1.20.1")


def test_resolve_strips_prefix_and_space() -> None:
    assert repo_mod.resolve(" v1.20.1 ", {"1.20.1": "5"}).version == "1.20.1"


def test_resolve_by_unique_index() -> None:
    match = repo_mod.resolve("26", {"1.21.7": "26", "1.20.1": "5"})
    assert (match.kind, match.version) == ("found", "1.21.7")


def test_resolve_ambiguous_index() -> None:
    match = repo_mod.resolve("26", {"1.21.7": "26", "1.21.8": "26"})
    assert match.kind == "ambiguous"
    assert sorted(match.candidates) == ["1.21.7", "1.21.8"]


def test_resolve_by_prefix() -> None:
    match = repo_mod.resolve("1.21", {"1.21.1": "17", "1.21.7": "26"})
    assert match.kind == "ambiguous"

    match = repo_mod.resolve("1.21.1", {"1.21.1": "17", "1.21.7": "26"})
    assert (match.kind, match.version) == ("found", "1.21.1")


def test_resolve_missing_lists_all() -> None:
    match = repo_mod.resolve("9.9.9", {"1.20.1": "5", "1.21.7": None})
    assert match.kind == "missing"
    assert sorted(match.candidates) == ["1.20.1", "1.21.7"]


# --- 范围裁剪 -----------------------------------------------------------------


def test_parse_scope_normalizes() -> None:
    assert manifest.parse_scope("textures, sounds/") == ["textures", "sounds"]
    assert manifest.parse_scope("assets/minecraft/textures") == ["textures"]
    assert manifest.parse_scope(r"textures\block") == ["textures/block"]
    assert manifest.parse_scope("textures,,sounds") == ["textures", "sounds"]
    assert manifest.parse_scope(None) == []


def test_scope_segment_boundary() -> None:
    scope = manifest.Scope(only=["block"])
    assert scope.matches("block/a.png")
    assert not scope.matches("blockstates/a.json")


def test_scope_only_then_exclude() -> None:
    scope = manifest.Scope(only=["textures"], exclude=["textures/block"])
    assert scope.matches("textures/item/x.png")
    assert not scope.matches("textures/block/x.png")
    assert not scope.matches("sounds/x.ogg")


def test_scope_select_returns_all_when_empty() -> None:
    files = {"a": manifest.Entry("h", 1, "jar")}
    assert manifest.Scope().select(files) is files


def test_scope_unmatched_reports_typos() -> None:
    files = {"assets/minecraft/textures/a.png": manifest.Entry("h", 1, "jar")}
    scope = manifest.Scope(only=["texture"])
    assert scope.unmatched(files) == ["texture"]


# --- 生成 ---------------------------------------------------------------------


def test_build_keeps_only_assets_minecraft(tmp_path: Path) -> None:
    manifest_obj, warnings = _build(_repo(tmp_path))
    assert sorted(manifest_obj.files) == [
        "assets/minecraft/lang/en_us.json",
        "assets/minecraft/textures/block/stone.png",
    ]
    assert warnings == []


def test_build_marks_sources(tmp_path: Path) -> None:
    manifest_obj, _ = _build(_repo(tmp_path, {"minecraft/sounds/a.ogg": b"sound"}))
    assert manifest_obj.files["assets/minecraft/sounds/a.ogg"].source == "objects"
    assert manifest_obj.files["assets/minecraft/textures/block/stone.png"].source == "jar"


def test_build_jar_wins_on_overlap(tmp_path: Path) -> None:
    root = _repo(tmp_path, {"minecraft/textures/block/stone.png": b"object-version"})
    manifest_obj, _ = _build(root)
    assert manifest_obj.files["assets/minecraft/textures/block/stone.png"].source == "jar"


def test_build_reports_missing_object(tmp_path: Path) -> None:
    root = _repo(tmp_path, {"minecraft/sounds/a.ogg": b"sound"})
    digest = __import__("hashlib").sha1(b"sound").hexdigest()
    (root / "assets" / "objects" / digest[:2] / digest).unlink()

    manifest_obj, warnings = _build(root)

    assert "assets/minecraft/sounds/a.ogg" not in manifest_obj.files
    assert warnings and "缺失" in warnings[0]


def test_build_dedupes_case_variants(tmp_path: Path) -> None:
    root = (
        RepoFactory(tmp_path / "repo")
        .add_index("5")
        .add_instance(
            "Vanilla",
            client_version="1.20.1",
            index="5",
            jar_files={
                "assets/minecraft/a.png": b"lower",
                "assets/minecraft/A.png": b"upper",
            },
        )
        .build()
    )

    manifest_obj, warnings = _build(root)

    assert len(manifest_obj.files) == 1
    assert "assets/minecraft/A.png" in manifest_obj.files
    assert warnings and "大小写" in warnings[0]


def test_build_records_jar_metadata(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    manifest_obj, _ = _build(root)
    jar = root / "versions" / "Vanilla" / "Vanilla.jar"
    assert manifest_obj.jar_size == jar.stat().st_size
    assert manifest_obj.jar_mtime_ns == jar.stat().st_mtime_ns
    assert manifest_obj.jar_source == "Vanilla"


def test_build_rejects_unsafe_index_path(tmp_path: Path) -> None:
    root = (
        RepoFactory(tmp_path / "repo")
        .add_index("5", {"minecraft/../../../evil.txt": b"evil"})
        .add_instance("Vanilla", client_version="1.20.1", index="5", jar_files={})
        .build()
    )

    with pytest.raises(McassetError) as excinfo:
        _build(root)

    assert excinfo.value.exit_code == EXIT_PARTIAL
    assert "assets/minecraft/../../../evil.txt" in excinfo.value.message


def test_build_rejects_unsafe_jar_path(tmp_path: Path) -> None:
    root = (
        RepoFactory(tmp_path / "repo")
        .add_index("5")
        .add_instance(
            "Vanilla",
            client_version="1.20.1",
            index="5",
            jar_files={"assets/minecraft/../../../evil.txt": b"evil"},
        )
        .build()
    )

    with pytest.raises(McassetError) as excinfo:
        _build(root)

    assert excinfo.value.exit_code == EXIT_PARTIAL
    assert "assets/minecraft/../../../evil.txt" in excinfo.value.message


# --- 缓存读写与失效 -----------------------------------------------------------


def test_save_and_load_roundtrip(tmp_path: Path, home: Path) -> None:
    manifest_obj, _ = _build(_repo(tmp_path))
    path = manifest.cache_path("1.20.1")
    manifest.save(path, manifest_obj)

    loaded = manifest.load(path)

    assert loaded is not None
    assert loaded.files == manifest_obj.files
    assert loaded.jar_mtime_ns == manifest_obj.jar_mtime_ns


def test_load_missing_returns_none(tmp_path: Path) -> None:
    assert manifest.load(str(tmp_path / "nope.json")) is None


def test_load_corrupt_exits_11(tmp_path: Path) -> None:
    path = tmp_path / "m.json"
    path.write_text("{oops", encoding="utf-8")
    with pytest.raises(McassetError) as excinfo:
        manifest.load(str(path))
    assert excinfo.value.exit_code == EXIT_CORRUPT


def test_load_schema_too_new_exits_10(tmp_path: Path) -> None:
    path = tmp_path / "m.json"
    path.write_text(json.dumps({"schema": 2, "files": {}}), encoding="utf-8")
    with pytest.raises(McassetError) as excinfo:
        manifest.load(str(path))
    assert excinfo.value.exit_code == EXIT_SCHEMA_TOO_NEW


def test_is_stale_detects_each_axis(tmp_path: Path) -> None:
    manifest_obj, _ = _build(_repo(tmp_path))
    base = (
        manifest_obj.version,
        manifest_obj.index,
        "Vanilla",
        manifest_obj.jar_size,
        manifest_obj.jar_mtime_ns,
    )

    assert not manifest.is_stale(manifest_obj, *base)
    assert manifest.is_stale(manifest_obj, "1.21.8", *base[1:])
    assert manifest.is_stale(manifest_obj, *("1.20.1", "26"), *base[2:])
    assert manifest.is_stale(manifest_obj, *base[:2], "Other", *base[3:])
    assert manifest.is_stale(manifest_obj, *base[:3], base[3] + 1, base[4])
    assert manifest.is_stale(manifest_obj, *base[:4], base[4] + 3_000_000_000)


def test_is_stale_tolerates_two_seconds(tmp_path: Path) -> None:
    manifest_obj, _ = _build(_repo(tmp_path))
    base = (
        manifest_obj.version,
        manifest_obj.index,
        "Vanilla",
        manifest_obj.jar_size,
        manifest_obj.jar_mtime_ns,
    )
    assert not manifest.is_stale(manifest_obj, *base[:4], base[4] + 1_500_000_000)


def test_cache_name_sanitizes_version() -> None:
    assert manifest.cache_name("1.20.1") == "1.20.1.json"
    assert "/" not in manifest.cache_name("a/b")


def test_scope_matches_full_manifest_path() -> None:
    """范围前缀以 assets/minecraft/ 为基准，清单路径是完整路径。"""
    scope = manifest.Scope(only=["textures"])
    assert scope.matches("assets/minecraft/textures/block/a.png")
    assert not scope.matches("assets/minecraft/sounds/a.ogg")
    assert scope.unmatched({"assets/minecraft/sounds/a.ogg": manifest.Entry("h", 1, "jar")}) == [
        "textures"
    ]
