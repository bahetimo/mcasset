"""`status` 与 `clean` 的验收方法：统计口径、只读、三类清理与预演。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from helpers.acceptance_cli import run
from mcasset.errors import EXIT_OK

STONE = "assets/minecraft/textures/block/stone.png"
APPLE = "assets/minecraft/textures/item/apple.png"
LANG = "assets/minecraft/lang/en_us.json"


def test_status_counts_only_real_changes(
    repo: Path, ws: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    assert run(capsys, "checkout", "1.20.1")[0] == EXIT_OK
    (ws / STONE).write_bytes(b"changed")
    (ws / APPLE).unlink()
    touched = ws / LANG
    stamp = touched.stat().st_mtime_ns + 3_000_000_000
    os.utime(touched, ns=(stamp, stamp))

    code, out, _err = run(capsys, "status")
    assert code == EXIT_OK
    assert "1 个已修改" in out
    assert "1 个缺失" in out
    assert STONE in out
    assert APPLE in out
    assert LANG not in out


def test_clean_removes_resources_and_keeps_user_files(
    repo: Path, ws: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    assert run(capsys, "checkout", "1.20.1")[0] == EXIT_OK
    (ws / "notes.txt").write_bytes(b"user")
    (ws / "user-empty").mkdir()

    code, out, _err = run(capsys, "clean")
    assert code == EXIT_OK
    assert "已删除" in out and "强制删除 0 个" in out and "跳过 0 个" in out
    assert not (ws / ".mcasset").exists()
    assert not (ws / "assets").exists()
    assert (ws / "notes.txt").read_bytes() == b"user"
    assert (ws / "user-empty").is_dir()


def test_clean_keeps_changed_files_until_forced(
    repo: Path, ws: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    assert run(capsys, "checkout", "1.20.1")[0] == EXIT_OK
    (ws / STONE).write_bytes(b"changed")

    code, out, err = run(capsys, "clean")
    assert code == EXIT_OK
    assert "跳过 1 个" in out
    assert STONE in err and "加 --force" in err
    assert (ws / STONE).read_bytes() == b"changed"
    assert not (ws / ".mcasset").exists()

    assert run(capsys, "checkout", "1.20.1", "--adopt")[0] == EXIT_OK
    (ws / STONE).write_bytes(b"changed-again")
    code, out, _err = run(capsys, "clean", "--force")
    assert code == EXIT_OK
    assert "强制删除 1 个" in out
    assert not (ws / STONE).exists()


def test_clean_dry_run_reports_without_deleting(
    repo: Path, ws: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    assert run(capsys, "checkout", "1.20.1")[0] == EXIT_OK
    state = ws / ".mcasset" / "state.json"
    before = (state.stat().st_mtime_ns, (ws / STONE).read_bytes())

    code, out, _err = run(capsys, "clean", "--dry-run")
    assert code == EXIT_OK
    assert "将删除" in out
    assert "预演" in out
    assert (state.stat().st_mtime_ns, (ws / STONE).read_bytes()) == before
