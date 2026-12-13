"""`export` 的验收方法：与检出等价、以状态为源、改动与缺失、无状态拒绝、路径安全。"""

from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from helpers.acceptance_cli import run
from helpers.repo_factory import RepoFactory
from mcasset.errors import (
    EXIT_OK,
    EXIT_OUTPUT_EXISTS,
    EXIT_PARTIAL,
    EXIT_USAGE,
)


def entries(archive: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(archive) as package:
        return {name: package.read(name) for name in package.namelist() if not name.endswith("/")}


def tree(root: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(root)).replace("\\", "/"): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file() and ".mcasset" not in path.parts
    }


def test_export_matches_checkout(
    repo: Path,
    ws: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    archive = tmp_path / "out.zip"
    assert run(capsys, "export", "1.20.1", "--output", str(archive))[0] == EXIT_OK
    other = tmp_path / "other"
    other.mkdir()
    monkeypatch.chdir(other)
    assert run(capsys, "checkout", "1.20.1")[0] == EXIT_OK
    assert entries(archive) == tree(other)


def test_workspace_export_uses_the_snapshot(
    repo: Path, ws: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    assert run(capsys, "checkout", "1.20.1")[0] == EXIT_OK
    (ws / "extra.txt").write_bytes(b"extra")
    archive = tmp_path / "ws.zip"
    code, out, _err = run(capsys, "export", "--output", str(archive))
    assert code == EXIT_OK
    names = set(entries(archive))
    state = (ws / ".mcasset" / "state.json").read_text(encoding="utf-8")
    assert "extra.txt" not in names
    assert len(names) == state.count('"hash"')
    assert "1.20.1" in out


def test_workspace_export_reports_changes_and_missing(
    repo: Path, ws: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    assert run(capsys, "checkout", "1.20.1")[0] == EXIT_OK
    changed = [
        "assets/minecraft/textures/block/stone.png",
        "assets/minecraft/textures/block/dirt.png",
    ]
    for item in changed:
        (ws / item).write_bytes(b"edited-" + item.encode())
    first = tmp_path / "a.zip"
    code, _out, err = run(capsys, "export", "--output", str(first))
    assert code == EXIT_OK
    assert "警告" in err and "已被修改" in err
    packed = entries(first)
    for item in changed:
        assert packed[item] == b"edited-" + item.encode()

    gone = "assets/minecraft/textures/item/apple.png"
    (ws / gone).unlink()
    second = tmp_path / "b.zip"
    code, out, err = run(capsys, "export", "--output", str(second))
    assert code == EXIT_OK
    assert gone not in entries(second)
    counts = re.search(r"(\d+) 条", out)
    exported = re.search(r"已导出 (\d+) 个文件", out)
    assert counts and exported
    assert int(counts.group(1)) == int(exported.group(1)) + 1
    assert "缺失" in err


def test_workspace_export_without_snapshot_is_refused(
    repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.chdir(empty)
    code, _out, err = run(capsys, "export")
    assert code == EXIT_USAGE
    assert "错误：" in err
    assert not list(empty.iterdir())

    marker = tmp_path / "marker"
    (marker / ".mcasset").mkdir(parents=True)
    monkeypatch.chdir(marker)
    code, _out, err = run(capsys, "export")
    assert code == EXIT_USAGE
    assert "错误：" in err
    assert sorted(item.name for item in marker.iterdir()) == [".mcasset"]


def test_export_output_collisions_and_unsafe_paths(
    repo: Path, ws: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    occupied = tmp_path / "exists.zip"
    occupied.write_bytes(b"keep")
    code, _out, _err = run(capsys, "export", "1.20.1", "--output", str(occupied))
    assert code == EXIT_OUTPUT_EXISTS
    assert occupied.read_bytes() == b"keep"
    assert run(capsys, "export", "1.20.1", "--output", str(occupied), "--force")[0] == EXIT_OK
    assert zipfile.is_zipfile(occupied)

    overlap = ws / "assets" / "minecraft" / "sounds.json"
    overlap.parent.mkdir(parents=True)
    assert run(capsys, "export", "1.20.1", "--output", str(overlap))[0] == EXIT_USAGE

    unsafe = tmp_path / "unsafe"
    RepoFactory(unsafe / "repo").add_index("5", {}).add_instance(
        "Vanilla",
        client_version="1.20.1",
        index="5",
        jar_files={"assets/minecraft/../../../evil.png": b"evil"},
    ).build()
    assert run(capsys, "cfg", str(unsafe / "repo"))[0] == EXIT_OK
    target = unsafe / "evil.zip"
    code, out, err = run(capsys, "export", "1.20.1", "--output", str(target))
    assert code == EXIT_PARTIAL
    assert "路径" in out + err
    assert not target.exists()
    assert not list(unsafe.rglob("evil.png"))
