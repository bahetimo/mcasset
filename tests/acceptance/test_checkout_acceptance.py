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
from helpers.links import dir_link
from mcasset import paths as mc_paths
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


def test_checkout_prunes_empty_dirs_and_protects_changes(
    repo: Path, ws: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    assert run(capsys, "checkout", "1.20.1")[0] == EXIT_OK
    state_file = ws / ".mcasset" / "state.json"
    before = state_file.stat().st_mtime_ns

    code, _out, _err = run(capsys, "checkout", "1.20.1", "--only", "textures", "--dry-run")
    assert code == EXIT_OK
    assert (ws / "assets/minecraft/sounds").is_dir()
    assert (ws / "assets/minecraft/lang").is_dir()
    assert state_file.stat().st_mtime_ns == before

    edited = ws / "assets/minecraft/sounds/a.ogg"
    edited.write_bytes(b"edited-longer")
    note = ws / "assets/minecraft/lang/notes.txt"
    note.write_text("mine", encoding="utf-8")
    code, out, _err = run(capsys, "checkout", "1.20.1", "--only", "textures")
    assert code == EXIT_OK
    assert "跳过 1 个" in out
    assert edited.read_bytes() == b"edited-longer"
    assert (ws / "assets/minecraft/sounds").is_dir()
    assert note.read_text(encoding="utf-8") == "mine"
    assert (ws / "assets/minecraft/lang").is_dir()

    code, out, _err = run(capsys, "checkout", "1.20.1", "--only", "textures", "--force")
    assert code == EXIT_OK
    assert not edited.exists()
    assert not (ws / "assets/minecraft/sounds").exists()
    assert note.exists()


def test_checkout_empty_scope_leaves_only_marker(
    repo: Path, ws: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    assert run(capsys, "checkout", "1.20.1")[0] == EXIT_OK

    code, _out, _err = run(capsys, "checkout", "1.20.1", "--only", "missing")

    assert code == EXIT_OK
    assert not (ws / "assets").exists()
    assert (ws / ".mcasset").is_dir()


def test_legacy_empty_dirs_are_swept_once(
    repo: Path, ws: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    assert run(capsys, "checkout", "1.20.1")[0] == EXIT_OK
    state_file = ws / ".mcasset" / "state.json"
    payload = json.loads(state_file.read_text(encoding="utf-8"))
    payload.pop("empty_dirs_pruned", None)
    state_file.write_text(json.dumps(payload), encoding="utf-8")
    orphan = ws / "assets/minecraft/orphan/empty"
    orphan.mkdir(parents=True)
    outside = tmp_path / "outside-sweep"
    (outside / "outside-empty").mkdir(parents=True)
    dir_link(ws / "assets/minecraft/linked", outside)

    code, _out, _err = run(capsys, "checkout", "1.20.1")

    assert code == EXIT_OK
    assert not (ws / "assets/minecraft/orphan").exists()
    assert (outside / "outside-empty").is_dir()
    assert (ws / "assets/minecraft/linked").is_dir()
    saved = json.loads(state_file.read_text(encoding="utf-8"))
    assert saved["empty_dirs_pruned"] is True

    fresh = ws / "assets/minecraft/user-empty"
    fresh.mkdir()
    before = state_file.stat().st_mtime_ns
    code, _out, _err = run(capsys, "checkout", "1.20.1")
    assert code == EXIT_OK
    assert fresh.is_dir()
    assert state_file.stat().st_mtime_ns == before


def test_directory_delete_failure_is_partial_failure(
    repo: Path, ws: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    assert run(capsys, "checkout", "1.20.1")[0] == EXIT_OK
    keep = ws / "assets/minecraft/textures/block/keep.txt"
    keep.write_text("mine", encoding="utf-8")
    state_file = ws / ".mcasset" / "state.json"
    state_before = state_file.read_bytes()
    original = mc_paths.remove_dir

    def fake(target: object) -> None:
        if str(target).replace("\\", "/").endswith("assets/minecraft/textures/item"):
            raise PermissionError(13, "denied")
        original(target)

    monkeypatch.setattr(mc_paths, "remove_dir", fake)

    code, _out, err = run(capsys, "checkout", "1.20.1", "--only", "lang")

    assert code == 8
    assert "assets/minecraft/textures/item" in err
    assert "状态记录未更新" in err
    assert keep.read_text(encoding="utf-8") == "mine"
    assert state_file.read_bytes() == state_before
