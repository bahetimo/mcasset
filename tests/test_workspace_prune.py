"""空目录清理：父链候选、遗留扫描、链接跳过与错误分类。"""

from __future__ import annotations

import errno
from pathlib import Path

import pytest

from helpers.links import dir_link
from mcasset import paths, walk, workspace
from mcasset.errors import EXIT_PARTIAL, McassetError
from mcasset.workspace import prune


def _mkdirs(root: Path, *relatives: str) -> None:
    for relative in relatives:
        (root / relative).mkdir(parents=True, exist_ok=True)


def test_prune_vacated_removes_empty_parent_chain(tmp_path: Path) -> None:
    _mkdirs(tmp_path, "assets/minecraft/sounds/ambient")
    removed = "assets/minecraft/sounds/ambient/a.ogg"

    prune.prune_vacated(str(tmp_path), [removed], [])

    assert not (tmp_path / "assets").exists()


def test_prune_vacated_keeps_non_empty_directory(tmp_path: Path) -> None:
    _mkdirs(tmp_path, "assets/minecraft/sounds/ambient", "assets/minecraft/sounds/block")
    kept = tmp_path / "assets/minecraft/sounds/block/keep.ogg"
    kept.write_bytes(b"keep")

    prune.prune_vacated(str(tmp_path), ["assets/minecraft/sounds/ambient/a.ogg"], [])

    assert not (tmp_path / "assets/minecraft/sounds/ambient").exists()
    assert (tmp_path / "assets/minecraft/sounds/block").is_dir()


def test_prune_vacated_includes_dropped_records(tmp_path: Path) -> None:
    _mkdirs(tmp_path, "assets/minecraft/lang")

    prune.prune_vacated(str(tmp_path), [], ["assets/minecraft/lang/en_us.json"])

    assert not (tmp_path / "assets").exists()


def test_prune_vacated_ignores_unrelated_empty_sibling(tmp_path: Path) -> None:
    _mkdirs(tmp_path, "assets/minecraft/textures/block", "assets/minecraft/textures/extra")
    _mkdirs(tmp_path, "assets/minecraft/textures/block/sub")

    result = tmp_path / "assets/minecraft/textures/block/sub"
    result.rmdir()
    prune.prune_vacated(str(tmp_path), ["assets/minecraft/textures/block/stone.png"], [])

    assert not result.exists()
    assert not (tmp_path / "assets/minecraft/textures/block").exists()
    assert (tmp_path / "assets/minecraft/textures/extra").is_dir()


def test_prune_vacated_skips_link_directory(tmp_path: Path) -> None:
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    _mkdirs(root, "assets/minecraft")
    outside.mkdir()
    dir_link(root / "assets/minecraft/textures", outside)

    prune.prune_vacated(str(root), ["assets/minecraft/textures/a.png"], [])

    assert (root / "assets/minecraft/textures").is_dir()
    assert outside.is_dir()


def test_prune_vacated_non_empty_error_is_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _mkdirs(tmp_path, "assets/minecraft/a")

    def boom(_target: object) -> None:
        raise OSError(errno.ENOTEMPTY, "not empty")

    monkeypatch.setattr(paths, "remove_dir", boom)

    prune.prune_vacated(str(tmp_path), ["assets/minecraft/a/file"], [])

    assert (tmp_path / "assets/minecraft/a").is_dir()


def test_prune_vacated_permission_error_exits_8(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _mkdirs(tmp_path, "assets/minecraft/a")

    def boom(_target: object) -> None:
        raise PermissionError(errno.EACCES, "denied")

    monkeypatch.setattr(paths, "remove_dir", boom)

    with pytest.raises(McassetError) as excinfo:
        prune.prune_vacated(str(tmp_path), ["assets/minecraft/a/file"], [])

    assert excinfo.value.exit_code == EXIT_PARTIAL
    assert "assets/minecraft/a" in excinfo.value.message
    assert "状态记录未更新" in excinfo.value.hint


def test_prune_vacated_winerror_145_is_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _mkdirs(tmp_path, "assets/minecraft/a")
    error = OSError("not empty")
    error.winerror = 145  # type: ignore[attr-defined]

    def boom(_target: object) -> None:
        raise error

    monkeypatch.setattr(paths, "remove_dir", boom)

    prune.prune_vacated(str(tmp_path), ["assets/minecraft/a/file"], [])

    assert (tmp_path / "assets/minecraft/a").is_dir()


def test_sweep_legacy_removes_orphaned_empty_directories(tmp_path: Path) -> None:
    _mkdirs(tmp_path, "assets/minecraft/sounds", "assets/minecraft/textures/block")
    kept = tmp_path / "assets/minecraft/textures/keep.png"
    kept.write_bytes(b"keep")

    prune.sweep_legacy(str(tmp_path))

    assert not (tmp_path / "assets/minecraft/sounds").exists()
    assert not (tmp_path / "assets/minecraft/textures/block").exists()
    assert (tmp_path / "assets/minecraft/textures").is_dir()
    assert kept.read_bytes() == b"keep"


def test_sweep_legacy_removes_empty_tree_including_assets(tmp_path: Path) -> None:
    _mkdirs(tmp_path, "assets/minecraft/a/b")

    prune.sweep_legacy(str(tmp_path))

    assert not (tmp_path / "assets").exists()


def test_sweep_legacy_does_not_follow_link(tmp_path: Path) -> None:
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    _mkdirs(root, "assets/minecraft/real-empty")
    (outside / "outside-empty").mkdir(parents=True)
    dir_link(root / "assets/minecraft/linked", outside)

    prune.sweep_legacy(str(root))

    assert not (root / "assets/minecraft/real-empty").exists()
    assert (root / "assets/minecraft/linked").is_dir()
    assert (outside / "outside-empty").is_dir()


def test_iter_dirs_is_bottom_up_and_skips_links(tmp_path: Path) -> None:
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    _mkdirs(root, "a/b", "c")
    outside.mkdir()
    dir_link(root / "link", outside)

    assert walk.iter_dirs(str(root)) == ["a/b", "a", "c", ""]


def test_is_link_detects_directory_link(tmp_path: Path) -> None:
    target = tmp_path / "target"
    target.mkdir()
    link = tmp_path / "link"
    dir_link(link, target)

    assert paths.is_link(link)
    assert not paths.is_link(target)


def test_workspace_exports_prune() -> None:
    assert workspace.prune is prune
