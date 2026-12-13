"""`status` 与 `clean` 的边界：缺标记、损坏、schema 过新、非法路径、截断与预演。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from helpers.acceptance_cli import run
from helpers.acceptance_repo import build_many
from mcasset.errors import (
    EXIT_CORRUPT,
    EXIT_OK,
    EXIT_SCHEMA_TOO_NEW,
    EXIT_USAGE,
)

TILE = "assets/minecraft/textures/block/tile{0:02d}.png"


def state_path(root: Path) -> Path:
    return root / ".mcasset" / "state.json"


def patch_state(root: Path, mutate) -> None:
    data = json.loads(state_path(root).read_text(encoding="utf-8"))
    mutate(data)
    state_path(root).write_text(json.dumps(data), encoding="utf-8")


def bare(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    return root


def test_status_boundaries(
    home: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(bare(tmp_path / "bare"))
    code, _out, err = run(capsys, "status")
    assert code == EXIT_USAGE
    without_marker = err

    marker_only = bare(tmp_path / "marker")
    (marker_only / ".mcasset").mkdir()
    monkeypatch.chdir(marker_only)
    code, _out, err = run(capsys, "status")
    assert code == EXIT_USAGE
    assert err != without_marker

    corrupt = bare(tmp_path / "corrupt")
    (corrupt / ".mcasset").mkdir()
    state_path(corrupt).write_text("{bad", encoding="utf-8")
    monkeypatch.chdir(corrupt)
    assert run(capsys, "status")[0] == EXIT_CORRUPT

    future = bare(tmp_path / "future")
    (future / ".mcasset").mkdir()
    state_path(future).write_text(json.dumps({"schema": 99}), encoding="utf-8")
    monkeypatch.chdir(future)
    assert run(capsys, "status")[0] == EXIT_SCHEMA_TOO_NEW

    work = bare(tmp_path / "work")
    monkeypatch.chdir(work)
    assert run(capsys, "cfg", str(build_many(tmp_path / "many", 25)))[0] == EXIT_OK
    assert run(capsys, "checkout", "1.20.1")[0] == EXIT_OK
    for index in range(21):
        (work / TILE.format(index)).write_bytes(b"edited-content-longer")
    code, out, _err = run(capsys, "status")
    assert code == EXIT_OK
    assert "21 个已修改" in out
    assert "共 21 项，用 --all 显示全部" in out
    code, out, _err = run(capsys, "status", "--all")
    assert code == EXIT_OK
    assert indented_after(out, "已修改的文件：") == 21

    stamp = state_path(work).stat().st_mtime_ns
    (home / "config.json").unlink()
    run(capsys, "status")
    assert state_path(work).stat().st_mtime_ns == stamp


def indented_after(text: str, title: str) -> int:
    """标题之下连续缩进行（路径行）的条数。"""
    lines = text.splitlines()
    start = lines.index(title) + 1
    count = 0
    for line in lines[start:]:
        if not line.startswith("  "):
            break
        count += 1
    return count


def test_clean_boundaries(
    home: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(bare(tmp_path / "bare"))
    assert run(capsys, "clean")[0] == EXIT_USAGE

    marker_only = bare(tmp_path / "marker")
    (marker_only / ".mcasset").mkdir()
    (marker_only / "keep.txt").write_bytes(b"keep")
    monkeypatch.chdir(marker_only)
    code, _out, _err = run(capsys, "clean")
    assert code == EXIT_OK
    assert not (marker_only / ".mcasset").exists()
    assert (marker_only / "keep.txt").read_bytes() == b"keep"

    corrupt = bare(tmp_path / "corrupt")
    (corrupt / ".mcasset").mkdir()
    state_path(corrupt).write_text("{bad", encoding="utf-8")
    monkeypatch.chdir(corrupt)
    assert run(capsys, "clean")[0] == EXIT_CORRUPT

    future = bare(tmp_path / "future")
    (future / ".mcasset").mkdir()
    state_path(future).write_text(json.dumps({"schema": 99}), encoding="utf-8")
    monkeypatch.chdir(future)
    assert run(capsys, "clean")[0] == EXIT_SCHEMA_TOO_NEW

    assert run(capsys, "cfg", str(build_many(tmp_path / "many", 25)))[0] == EXIT_OK
    work = bare(tmp_path / "work")
    monkeypatch.chdir(work)
    assert run(capsys, "checkout", "1.20.1")[0] == EXIT_OK

    def inject(data: dict) -> None:
        data["files"]["../evil.png"] = {"hash": "0", "size": 1}

    patch_state(work, inject)
    before = sorted(item.name for item in work.iterdir())
    code, _out, _err = run(capsys, "clean")
    assert code == EXIT_CORRUPT
    assert sorted(item.name for item in work.iterdir()) == before
    assert (work / "assets").is_dir()

    patch_state(work, lambda data: data["files"].pop("../evil.png"))
    (work / TILE.format(0)).unlink()
    code, out, _err = run(capsys, "clean")
    assert code == EXIT_OK
    assert "缺失 1 个" in out


def prepared(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], name: str
) -> Path:
    """造一个「25 个文件、其中 21 个被改大」的工作区。"""
    work = bare(tmp_path / name)
    monkeypatch.chdir(work)
    assert run(capsys, "cfg", str(build_many(tmp_path / f"many-{name}", 25)))[0] == EXIT_OK
    assert run(capsys, "checkout", "1.20.1")[0] == EXIT_OK
    for index in range(21):
        (work / TILE.format(index)).write_bytes(b"edited-content-longer")
    return work


def test_clean_truncates_and_keeps_a_non_empty_marker(
    home: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    work = prepared(tmp_path, monkeypatch, capsys, "default")
    code, out, _err = run(capsys, "clean", "--dry-run")
    assert code == EXIT_OK
    assert "将删除" in out and "预演" in out
    code, out, err = run(capsys, "clean")
    assert code == EXIT_OK
    assert "跳过 21 个" in out
    assert "共 21 项，用 --all 显示全部" in out + err
    assert "加 --force" in out + err
    assert (work / TILE.format(0)).exists()

    prepared(tmp_path, monkeypatch, capsys, "all")
    code, out, err = run(capsys, "clean", "--all")
    assert code == EXIT_OK
    assert (out + err).count("tile") == 21
    assert "共 21 项" not in out + err

    work_marker = prepared(tmp_path, monkeypatch, capsys, "marker")
    (work_marker / ".mcasset" / "user-extra.txt").write_bytes(b"mine")
    code, out, _err = run(capsys, "clean", "--force")
    assert code == EXIT_OK
    assert "目录标记保留" in out
    assert (work_marker / ".mcasset").is_dir()
    assert not (work_marker / ".mcasset" / "state.json").exists()
