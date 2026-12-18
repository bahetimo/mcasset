"""`pathsafety`：字面规则与链接包含。"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from helpers.links import dir_link, file_link
from mcasset import paths, pathsafety


@pytest.mark.parametrize(
    ("name", "relative", "manifest"),
    [
        ("assets/minecraft/textures/block/stone.png", True, True),
        ("assets/minecraft/lang/中文 空格.json", True, True),
        ("assets/minecraft/a.png", True, True),
        ("notes.txt", True, False),
        ("assets/minecraft/../../evil.png", False, False),
        ("assets/minecraft/../../../evil.png", False, False),
        ("assets/minecraft//a.png", False, False),
        ("assets/minecraft/./a.png", False, False),
        ("/abs/evil.png", False, False),
        ("C:/abs/evil.png", False, False),
        ("C:relative.png", False, False),
        ("assets\\minecraft\\a.png", False, False),
        ("assets/minecraft/a\x01.png", False, False),
        ("assets/minecraft/a\x7f.png", False, False),
        ("", False, False),
        ("assets/minecraft/", False, False),
    ],
)
def test_literal_rules(name: str, relative: bool, manifest: bool) -> None:
    assert pathsafety.is_safe_relative(name) is relative
    assert pathsafety.is_safe_manifest_path(name) is manifest


def test_unsafe_lists_are_sorted() -> None:
    names = ["b/../x", "a\x01", "ok.txt", "c//x"]

    assert pathsafety.unsafe_paths(names) == ["a\x01", "b/../x", "c//x"]
    assert pathsafety.unsafe_manifest_paths(["assets/minecraft/a.png", "notes.txt"]) == [
        "notes.txt"
    ]


def _real(path: Path) -> str:
    return paths.display(os.path.realpath(paths.fs(str(path))))


def test_guard_allows_paths_inside(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    guard = pathsafety.Guard(str(root))

    assert guard.escapes(str(root / "assets" / "a.png"), follow_target=True) is None
    assert guard.escapes(str(root / "assets" / "new" / "a.png"), follow_target=True) is None


def test_guard_catches_junction_and_missing_child(tmp_path: Path) -> None:
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    dir_link(root / "link", outside)
    guard = pathsafety.Guard(str(root))

    assert guard.escapes(str(root / "link" / "new" / "a.png"), follow_target=False) == _real(
        outside / "new"
    )


def test_guard_catches_file_link_only_when_following(tmp_path: Path) -> None:
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    target = outside / "target.txt"
    target.write_bytes(b"target")
    file_link(root / "link.txt", target)
    guard = pathsafety.Guard(str(root))

    assert guard.escapes(str(root / "link.txt"), follow_target=True) == _real(target)
    assert guard.escapes(str(root / "link.txt"), follow_target=False) is None


def test_guard_caches_parent_realpath(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    guard = pathsafety.Guard(str(root))

    guard.escapes(str(root / "assets" / "a.png"), follow_target=False)
    guard.escapes(str(root / "assets" / "b.png"), follow_target=False)

    assert len(guard._parents) == 1


def test_guard_keeps_folded_case_inside(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(paths, "CASE_INSENSITIVE", True)
    root = tmp_path / "root"
    root.mkdir()
    guard = pathsafety.Guard(str(root))

    assert guard.escapes(str(tmp_path / "ROOT" / "assets" / "a.png"), follow_target=True) is None


def test_guard_rejects_outside_with_folded_case(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(paths, "CASE_INSENSITIVE", True)
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    dir_link(root / "link", outside)
    guard = pathsafety.Guard(str(root))

    assert guard.escapes(str(root / "link" / "new" / "a.png"), follow_target=False) is not None
