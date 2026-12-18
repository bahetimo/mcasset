"""子包推断、目标裁剪、工作区分类与路径遍历。"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pytest

from mcasset import manifest, paths, walk, workspace
from mcasset.workspace import ranges
from mcasset.workspace.compare import compare


def _record(data: bytes, *, root: Path | None = None, path: str = "") -> workspace.Record:
    if root is not None:
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        info = target.stat()
        return workspace.Record(hashlib.sha1(data).hexdigest(), info.st_size, info.st_mtime_ns)
    return workspace.Record(hashlib.sha1(data).hexdigest())


def _entry(data: bytes) -> manifest.Entry:
    return manifest.Entry(hashlib.sha1(data).hexdigest(), len(data), "jar")


# --- T2 子包推断 ---------------------------------------------------------------


def test_infer_subpackages_single_level_and_top_files() -> None:
    records = {
        "assets/minecraft/textures/block/a.png": workspace.Record("a"),
        "assets/minecraft/textures/item/b.png": workspace.Record("b"),
        "assets/minecraft/sounds/mob/creeper/c.ogg": workspace.Record("c"),
        "assets/minecraft/sounds.json": workspace.Record("d"),
        "assets/realms/ignored.png": workspace.Record("e"),
    }

    selection = ranges.infer_subpackages(records)

    assert selection.subpackages == ("sounds", "textures")
    assert selection.top_files == ("sounds.json",)
    assert selection.ranges == ("sounds", "sounds.json", "textures")
    assert selection.includes("assets/minecraft/textures/block/a.png")
    assert selection.includes("assets/minecraft/textures/item/b.png")
    assert selection.includes("assets/minecraft/sounds.json")
    assert not selection.includes("assets/minecraft/lang/en_us.json")
    assert not selection.includes("assets/realms/ignored.png")


def test_infer_subpackages_only_block_still_textures() -> None:
    selection = ranges.infer_subpackages(
        {"assets/minecraft/textures/block/stone.png": workspace.Record("x")}
    )

    assert selection.subpackages == ("textures",)
    assert selection.top_files == ()
    assert selection.includes("assets/minecraft/textures/item/x.png")


def test_infer_subpackages_empty() -> None:
    selection = ranges.infer_subpackages({})

    assert selection.empty
    assert selection.ranges == ()
    assert not selection.includes("assets/minecraft/textures/block/a.png")


def test_infer_subpackages_dedupes_duplicate_names() -> None:
    selection = ranges.infer_subpackages(
        {
            "assets/minecraft/textures/block/a.png": workspace.Record("a"),
            "assets/minecraft/textures/item/b.png": workspace.Record("b"),
        }
    )

    assert selection.subpackages == ("textures",)


# --- T3 目标裁剪 ---------------------------------------------------------------


def test_clip_target_keeps_range_and_disk_exact_matches() -> None:
    selection = ranges.SubpackageSelection(
        subpackages=("textures",),
        top_files=("sounds.json",),
        subpackage_keys=frozenset({paths.match_key("textures")}),
        top_keys=frozenset({paths.match_key("sounds.json")}),
    )
    target = {
        "assets/minecraft/textures/block/a.png": _entry(b"a"),
        "assets/minecraft/textures/item/b.png": _entry(b"b"),
        "assets/minecraft/sounds.json": _entry(b"c"),
        "assets/minecraft/lang/en_us.json": _entry(b"d"),
        "assets/minecraft/other/c.png": _entry(b"e"),
    }
    disk = {
        "textures/block/a.png": "actual-a",
        "lang/en_us.json": "actual-lang",
    }

    clipped = selection.clip_target(target, disk)

    assert set(clipped) == {
        "assets/minecraft/textures/block/a.png",
        "assets/minecraft/textures/item/b.png",
        "assets/minecraft/sounds.json",
        "assets/minecraft/lang/en_us.json",
    }


def test_covers_all_uses_original_target() -> None:
    selection = ranges.SubpackageSelection(
        subpackages=("textures",),
        subpackage_keys=frozenset({paths.match_key("textures")}),
    )
    target = {"assets/minecraft/textures/a.png": _entry(b"a")}
    full = {
        "assets/minecraft/textures/a.png": _entry(b"a"),
        "assets/minecraft/lang/en_us.json": _entry(b"b"),
    }

    assert selection.covers_all(target)
    assert not selection.covers_all(full)


# --- T4 工作区分类 -------------------------------------------------------------


def test_workspace_compare_all_categories(tmp_path: Path) -> None:
    root = str(tmp_path)
    prefix = "assets/minecraft/textures/block/"

    same = _record(b"same", root=tmp_path, path=prefix + "same.png")
    update = _record(b"old", root=tmp_path, path=prefix + "update.png")
    modified = _record(b"old", root=tmp_path, path=prefix + "modified.png")
    remove = _record(b"remove", root=tmp_path, path=prefix + "remove.png")
    remove_mod = _record(b"old", root=tmp_path, path=prefix + "remove-mod.png")
    stale = _record(b"stale")
    _record(b"changed", root=tmp_path, path=prefix + "modified.png")
    _record(b"changed", root=tmp_path, path=prefix + "remove-mod.png")
    _record(b"untracked", root=tmp_path, path=prefix + "untracked.png")
    _record(b"untracked-target", root=tmp_path, path=prefix + "untracked-target.png")
    _record(b"target-only", root=tmp_path, path=prefix + "target-only.png")  # 只为占位
    (tmp_path / prefix / "target-only.png").unlink()

    records = {
        prefix + "same.png": same,
        prefix + "update.png": update,
        prefix + "modified.png": modified,
        prefix + "remove.png": remove,
        prefix + "remove-mod.png": remove_mod,
        prefix + "stale.png": stale,
    }
    target = {
        prefix + "same.png": _entry(b"same"),
        prefix + "update.png": _entry(b"new"),
        prefix + "modified.png": _entry(b"new"),
        prefix + "target-only.png": _entry(b"target-only"),
        prefix + "untracked-target.png": _entry(b"untracked-target"),
    }
    disk = ranges.scan_disk(root)

    diff = compare(target, records, disk, root)

    assert set(diff.only_workspace) == {
        prefix + "remove.png",
        prefix + "remove-mod.png",
        prefix + "untracked.png",
    }
    assert diff.only_target == (prefix + "target-only.png",)
    assert set(diff.changed) == {
        prefix + "update.png",
        prefix + "modified.png",
        prefix + "untracked-target.png",
    }
    assert diff.same == 1
    assert diff.stats == workspace.compare.WorkspaceStats(
        modified=2,
        untracked=2,
        untracked_target=1,
        removable=1,
        updatable=1,
    )


# --- T5 大小写匹配 -------------------------------------------------------------


def test_workspace_compare_case_insensitive(tmp_path: Path, case_insensitive_fs: bool) -> None:
    if not case_insensitive_fs:
        pytest.skip("当前文件系统区分大小写")
    root = str(tmp_path)
    actual = "assets/minecraft/Textures/Block/Case.png"
    record = _record(b"same", root=tmp_path, path=actual)
    target = {
        "assets/minecraft/TEXTURES/BLOCK/CASE.PNG": _entry(b"same"),
    }

    diff = compare(
        target,
        {"assets/minecraft/textures/block/case.png": record},
        ranges.scan_disk(root),
        root,
    )

    assert diff.same == 1
    assert diff.only_workspace == ()
    assert diff.only_target == ()
    assert diff.changed == ()


def test_workspace_compare_folds_case_keys(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(paths, "CASE_INSENSITIVE", True)
    root = str(tmp_path)
    actual = "assets/minecraft/Textures/Block/Case.png"
    record = _record(b"same", root=tmp_path, path=actual)
    target = {
        "assets/minecraft/TEXTURES/BLOCK/CASE.PNG": _entry(b"same"),
    }

    diff = compare(
        target,
        {"assets/minecraft/textures/block/case.png": record},
        ranges.scan_disk(root),
        root,
    )

    assert diff.same == 1
    assert diff.only_workspace == ()
    assert diff.only_target == ()
    assert diff.changed == ()


def test_workspace_compare_keeps_original_case_strings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(paths, "CASE_INSENSITIVE", True)
    root = str(tmp_path)
    actual = "assets/minecraft/Textures/Block/Case.png"
    record = _record(b"old", root=tmp_path, path=actual)
    target = {"assets/minecraft/TEXTURES/BLOCK/CASE.PNG": _entry(b"new")}

    changed = compare(
        target,
        {"assets/minecraft/textures/block/case.png": record},
        ranges.scan_disk(root),
        root,
    )
    workspace_only = compare(
        {},
        {"assets/minecraft/textures/block/case.png": record},
        ranges.scan_disk(root),
        root,
    )

    assert changed.changed == ("assets/minecraft/TEXTURES/BLOCK/CASE.PNG",)
    assert workspace_only.only_workspace == ("assets/minecraft/textures/block/case.png",)


def test_infer_subpackages_folds_case_when_case_insensitive(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(paths, "CASE_INSENSITIVE", True)
    records = {
        "assets/minecraft/textures/block/a.png": workspace.Record("a"),
        "assets/minecraft/Textures/item/b.png": workspace.Record("b"),
        "assets/minecraft/Sounds.json": workspace.Record("d"),
    }

    selection = ranges.infer_subpackages(records)

    assert selection.subpackages == ("Textures",)
    assert selection.top_files == ("Sounds.json",)
    assert selection.includes("assets/minecraft/textures/block/a.png")
    assert selection.includes("assets/minecraft/TEXTURES/item/b.png")
    assert selection.includes("assets/minecraft/sounds.json")


def test_scan_disk_dedupes_folded_keys(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(paths, "CASE_INSENSITIVE", True)
    monkeypatch.setattr(
        ranges.walk, "iter_files", lambda root: ["textures/a.png", "Textures/A.PNG"]
    )

    disk = ranges.scan_disk(str(tmp_path))

    assert disk == {
        "textures/a.png": paths.join(tmp_path, "assets/minecraft/textures/a.png"),
    }


def test_match_key_normalizes_separators() -> None:
    assert paths.match_key(r"textures\block\a.png") == paths.match_key("textures/block/a.png")


# --- T6 目录遍历 ---------------------------------------------------------------


def test_iter_files_recursive_sorted_and_skips_dirs(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "b.txt").write_bytes(b"b")
    (tmp_path / "z.txt").write_bytes(b"z")
    (tmp_path / "empty").mkdir()

    assert walk.iter_files(tmp_path) == ["a/b.txt", "z.txt"]


def test_iter_files_follows_symlink_dir_and_avoids_cycle(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "x.txt").write_bytes(b"x")
    root = tmp_path / "root"
    root.mkdir()
    (root / "own.txt").write_bytes(b"own")
    try:
        os.symlink(outside, root / "link", target_is_directory=True)
        os.symlink(root, root / "loop", target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("当前环境不允许创建目录符号链接")

    files = walk.iter_files(root)

    assert files == ["link/x.txt", "own.txt"]
