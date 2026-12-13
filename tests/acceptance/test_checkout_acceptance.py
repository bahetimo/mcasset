"""`checkout` 的验收方法：报错、幂等、冲突、改动保护、清单重建、接管与预演。"""

from __future__ import annotations

import json
import os
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from helpers.acceptance_cli import run
from helpers.acceptance_repo import JAR_V1
from mcasset.errors import (
    EXIT_DIR_CONFLICT,
    EXIT_NOT_CONFIGURED,
    EXIT_OK,
    EXIT_USAGE,
    EXIT_VERSION_NOT_FOUND,
)


def test_unknown_version_lists_candidates(
    repo: Path, ws: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    code, _out, err = run(capsys, "checkout", "9.9.9")
    assert code == EXIT_VERSION_NOT_FOUND
    assert "9.9.9" in err
    assert "Traceback" not in err
    assert "候选" in err or "可用版本" in err or "list" in err


def test_repeating_the_same_checkout_writes_nothing(
    repo: Path, ws: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    assert run(capsys, "checkout", "1.20.1")[0] == EXIT_OK
    code, out, _err = run(capsys, "checkout", "1.20.1")
    assert code == EXIT_OK
    assert "复用清单" in out
    assert "新增 0 个，更新 0 个，移除 0 个，跳过 0 个" in out


def test_non_empty_directory_is_refused(
    repo: Path, ws: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (ws / "a.txt").write_bytes(b"keep")
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    code, _out, _err = run(capsys, "checkout", "1.20.1")
    assert code == EXIT_DIR_CONFLICT
    assert (ws / "a.txt").read_bytes() == b"keep"
    assert not (ws / ".mcasset").exists()


def test_user_changes_survive_a_switch_until_forced(
    repo: Path, ws: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    assert run(capsys, "checkout", "1.20.1")[0] == EXIT_OK
    changed = {
        "assets/minecraft/textures/block/stone.png": b"stone-v2-longer",
        "assets/minecraft/textures/block/dirt.png": b"dirt-v2-longer",
        "assets/minecraft/textures/item/apple.png": b"apple-v2-longer",
    }
    for item in changed:
        (ws / item).write_bytes(b"edited-" + item.encode())

    code, out, _err = run(capsys, "checkout", "1.21.8")
    assert code == EXIT_OK
    assert "跳过 3 个" in out
    for item in changed:
        assert (ws / item).read_bytes() == b"edited-" + item.encode()

    code, out, _err = run(capsys, "checkout", "1.21.8", "--force")
    assert code == EXIT_OK
    assert "跳过 0 个" in out
    for item, data in changed.items():
        assert (ws / item).read_bytes() == data


def test_stale_manifest_is_rebuilt(
    repo: Path, ws: Path, home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    assert run(capsys, "checkout", "1.20.1")[0] == EXIT_OK
    manifest = home / "manifests" / "1.20.1.json"
    before = manifest.stat().st_mtime_ns
    jar = repo / "versions" / "Vanilla" / "Vanilla.jar"
    stamp = jar.stat().st_mtime_ns + 5_000_000_000
    os.utime(jar, ns=(stamp, stamp))

    code, out, err = run(capsys, "checkout", "1.20.1")
    assert code == EXIT_OK
    assert "清单已过期" in out + err
    assert manifest.stat().st_mtime_ns != before

    with zipfile.ZipFile(jar) as archive:
        for name in archive.namelist():
            if name.endswith("/") or not (ws / name).exists():
                continue
            assert (ws / name).read_bytes() == archive.read(name)


def test_argument_errors_use_the_usage_code(
    repo: Path,
    ws: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    code, _out, err = run(capsys, "checkout", "--not-a-flag")
    assert code == EXIT_USAGE
    assert "错误：" in err and "用法" in err
    code, _out, err = run(capsys, "checkout")
    assert code == EXIT_USAGE
    assert "错误：" in err

    monkeypatch.setenv("MCASSET_HOME", str(tmp_path / "no-config"))
    code, _out, _err = run(capsys, "list")
    assert code == EXIT_NOT_CONFIGURED


def test_adopt_overwrites_same_path_files_only(
    repo: Path, ws: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    same = ws / "assets" / "minecraft" / "sounds.json"
    same.parent.mkdir(parents=True)
    same.write_bytes(b"old-json")
    (ws / "b.txt").write_bytes(b"keep-b")
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    code, out, _err = run(capsys, "checkout", "1.20.1", "--adopt")
    assert code == EXIT_OK
    assert same.read_bytes() == JAR_V1["assets/minecraft/sounds.json"]
    assert (ws / "b.txt").read_bytes() == b"keep-b"
    assert "接管目录，1 个既有文件已被目标内容覆盖" in out


def test_dry_run_writes_nothing(
    repo: Path, ws: Path, home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    code, out, _err = run(capsys, "checkout", "1.20.1", "--dry-run")
    assert code == EXIT_OK
    assert "预演" in out
    assert not (ws / ".mcasset").exists()
    assert not any(ws.iterdir())

    assert run(capsys, "checkout", "1.20.1")[0] == EXIT_OK
    state = ws / ".mcasset" / "state.json"
    manifest = home / "manifests" / "1.20.1.json"
    stamps = (state.stat().st_mtime_ns, manifest.stat().st_mtime_ns)
    code, _out, _err = run(capsys, "checkout", "1.21.8", "--dry-run")
    assert code == EXIT_OK
    assert (state.stat().st_mtime_ns, manifest.stat().st_mtime_ns) == stamps


def test_rebuild_flag_forces_manifest_rebuild(
    repo: Path, ws: Path, home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    assert run(capsys, "checkout", "1.20.1")[0] == EXIT_OK
    _code, out, _err = run(capsys, "checkout", "1.20.1")
    assert "复用清单" in out
    manifest = home / "manifests" / "1.20.1.json"
    before = manifest.stat().st_mtime_ns
    files = sorted(
        json.loads((ws / ".mcasset" / "state.json").read_text(encoding="utf-8"))["files"]
    )

    code, out, err = run(capsys, "checkout", "1.20.1", "--rebuild")
    assert code == EXIT_OK
    assert "清单已过期，正在重建" in out + err
    assert manifest.stat().st_mtime_ns != before
    after = json.loads((ws / ".mcasset" / "state.json").read_text(encoding="utf-8"))
    assert sorted(after["files"]) == files
