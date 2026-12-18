"""`app.export` 的路径与空间判定单元。"""

from __future__ import annotations

from pathlib import Path

import pytest

from mcasset import manifest, paths
from mcasset.app import export_paths
from mcasset.errors import (
    EXIT_NO_SPACE,
    EXIT_OUTPUT_EXISTS,
    EXIT_PARTIAL,
    EXIT_USAGE,
    McassetError,
)


def _norm(path: Path) -> str:
    return paths.normalize(path)


def test_output_path_default_is_safe_version(tmp_path: Path) -> None:
    root = _norm(tmp_path)
    assert export_paths.output_path(None, root, "1.20.1") == paths.join(root, "1.20.1.zip")


def test_output_path_sanitizes_version(tmp_path: Path) -> None:
    root = _norm(tmp_path)
    result = export_paths.output_path(None, root, "1.20.1/foo:bar")
    assert result.endswith("/1.20.1_foo_bar.zip")


def test_output_path_accepts_explicit_file(tmp_path: Path) -> None:
    target = tmp_path / "backup.zip"
    assert export_paths.output_path(str(target), _norm(tmp_path), "1.20.1") == _norm(target)


@pytest.mark.parametrize("raw", ["", "   ", "out/", "out\\"])
def test_output_path_rejects_directory_like(raw: str, tmp_path: Path) -> None:
    with pytest.raises(McassetError) as excinfo:
        export_paths.output_path(raw, _norm(tmp_path), "1.20.1")
    assert excinfo.value.exit_code == EXIT_USAGE


def test_check_output_rejects_existing_without_force(tmp_path: Path) -> None:
    target = tmp_path / "out.zip"
    target.write_bytes(b"old")

    with pytest.raises(McassetError) as excinfo:
        export_paths.check_output(_norm(target), "1.20.1", False)

    assert excinfo.value.exit_code == EXIT_OUTPUT_EXISTS
    export_paths.check_output(_norm(target), "1.20.1", True)


def test_check_output_rejects_directory(tmp_path: Path) -> None:
    target = tmp_path / "out.zip"
    target.mkdir()

    with pytest.raises(McassetError) as excinfo:
        export_paths.check_output(_norm(target), "1.20.1", True)

    assert excinfo.value.exit_code == EXIT_USAGE


def test_check_output_rejects_inside_repo(tmp_path: Path, home: Path) -> None:
    repo = tmp_path / "repo"
    paths.makedirs(_norm(repo))

    with pytest.raises(McassetError) as excinfo:
        export_paths.check_output(
            paths.join(_norm(repo), "out.zip"), "1.20.1", True, repo_root=_norm(repo)
        )

    assert excinfo.value.exit_code == EXIT_USAGE


def test_check_output_rejects_manifest_cache(tmp_path: Path, home: Path) -> None:
    repo = tmp_path / "repo"
    paths.makedirs(_norm(repo))

    with pytest.raises(McassetError) as excinfo:
        export_paths.check_output(
            manifest.cache_path("1.20.1"), "1.20.1", True, repo_root=_norm(repo)
        )

    assert excinfo.value.exit_code == EXIT_USAGE


def test_check_output_overlap(tmp_path: Path) -> None:
    root = _norm(tmp_path)
    target = {"assets/minecraft/a.png": 1}

    with pytest.raises(McassetError) as excinfo:
        export_paths.check_output_overlap(paths.join(root, "assets/minecraft/a.png"), target, root)

    assert excinfo.value.exit_code == EXIT_USAGE


def test_check_output_not_in_state(tmp_path: Path) -> None:
    root = _norm(tmp_path)

    with pytest.raises(McassetError) as excinfo:
        export_paths.check_output_not_in_state(
            paths.join(root, "assets/minecraft/a.png"), ["assets/minecraft/a.png"], root
        )

    assert excinfo.value.exit_code == EXIT_USAGE


def test_check_output_overlap_case_variant(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(paths, "CASE_INSENSITIVE", True)
    root = _norm(tmp_path)
    target = {"assets/minecraft/a.png": 1}

    with pytest.raises(McassetError) as excinfo:
        export_paths.check_output_overlap(paths.join(root, "Assets/Minecraft/A.PNG"), target, root)

    assert excinfo.value.exit_code == EXIT_USAGE


def test_check_output_not_in_state_case_variant(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(paths, "CASE_INSENSITIVE", True)
    root = _norm(tmp_path)

    with pytest.raises(McassetError) as excinfo:
        export_paths.check_output_not_in_state(
            paths.join(root, "Assets/Minecraft/A.PNG"), ["assets/minecraft/a.png"], root
        )

    assert excinfo.value.exit_code == EXIT_USAGE


def test_check_output_rejects_inside_repo_case_variant(
    tmp_path: Path, home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(paths, "CASE_INSENSITIVE", True)
    repo = tmp_path / "repo"
    paths.makedirs(_norm(repo))

    with pytest.raises(McassetError) as excinfo:
        export_paths.check_output(
            paths.join(_norm(tmp_path), "REPO", "out.zip"),
            "1.20.1",
            True,
            repo_root=_norm(repo),
        )

    assert excinfo.value.exit_code == EXIT_USAGE


def test_check_output_rejects_manifest_cache_case_variant(
    tmp_path: Path, home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(paths, "CASE_INSENSITIVE", True)
    repo = tmp_path / "repo"
    paths.makedirs(_norm(repo))

    with pytest.raises(McassetError) as excinfo:
        export_paths.check_output(
            manifest.cache_path("1.20.1").swapcase(),
            "1.20.1",
            True,
            repo_root=_norm(repo),
        )

    assert excinfo.value.exit_code == EXIT_USAGE


@pytest.mark.parametrize(
    "path",
    [
        "",
        "/abs.png",
        "\\abs.png",
        "C:/evil.png",
        "assets\\minecraft\\a.png",
        "assets/minecraft/../../evil.png",
        "assets/minecraft/\x01.png",
        "assets//a.png",
        "assets/./a.png",
        "assets/minecraft/a:b.png",
        "assets/minecraft/a\x7f.png",
    ],
)
def test_check_safe_paths_rejects(path: str) -> None:
    with pytest.raises(McassetError) as excinfo:
        export_paths.check_safe_paths([path])
    assert excinfo.value.exit_code == EXIT_PARTIAL


def test_check_safe_paths_accepts_normal() -> None:
    export_paths.check_safe_paths(["assets/minecraft/textures/a.png"])


def test_check_space_rejects_when_short(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(paths, "free_bytes", lambda _path: 99)

    with pytest.raises(McassetError) as excinfo:
        export_paths.check_space({"a": 100}, _norm(tmp_path / "out.zip"), False)

    assert excinfo.value.exit_code == EXIT_NO_SPACE


def test_check_space_accepts_when_enough(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(paths, "free_bytes", lambda _path: 10_000)
    export_paths.check_space({"a": 100}, _norm(tmp_path / "out.zip"), False)
