"""`verify` 的验收方法：三类破坏、只读、五态汇总、警告与截断。"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from helpers.acceptance_cli import run
from helpers.acceptance_repo import JAR_V1, OBJECTS_V1, build_many
from mcasset.errors import (
    EXIT_CORRUPT,
    EXIT_OK,
    EXIT_PARTIAL,
    EXIT_REFERENCE_MISSING,
    EXIT_SCHEMA_TOO_NEW,
    EXIT_USAGE,
)

VERSION = "1.20.1"
OTHER = "1.21.8"
STONE = "minecraft/textures/block/stone.png"
DIRT = "minecraft/textures/block/dirt.png"


def _object(repo: Path, relative: str) -> Path:
    digest = hashlib.sha1(OBJECTS_V1[relative]).hexdigest()
    return repo / "assets" / "objects" / digest[:2] / digest


def _cache(home: Path, version: str = VERSION) -> Path:
    return home / "manifests" / f"{version}.json"


def _snapshot(root: Path) -> dict[str, tuple[int, int, bytes]]:
    result: dict[str, tuple[int, int, bytes]] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            info = path.stat()
            result[str(path.relative_to(root))] = (
                info.st_size,
                info.st_mtime_ns,
                path.read_bytes(),
            )
    return result


def _state(ws: Path) -> Path:
    return ws / ".mcasset" / "state.json"


def _two_cached(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """两份缓存：1.20.1 删掉一个 object 后有问题，1.21.8 引用完好。"""
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    assert run(capsys, "checkout", VERSION)[0] == EXIT_OK
    assert run(capsys, "checkout", OTHER)[0] == EXIT_OK
    _object(repo, STONE).unlink()


def test_verify_reports_three_kinds_of_damage_and_stays_read_only(
    repo: Path, ws: Path, home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    assert run(capsys, "checkout", VERSION)[0] == EXIT_OK

    _object(repo, STONE).unlink()
    _object(repo, DIRT).write_bytes(b"x")
    jar = repo / "versions" / "Vanilla" / "Vanilla.jar"
    with zipfile.ZipFile(jar, "w", zipfile.ZIP_STORED) as archive:
        archive.writestr("pack.mcmeta", JAR_V1["pack.mcmeta"])

    repo_before = _snapshot(repo)
    home_before = _snapshot(home)
    state = _state(ws)
    state_before = (state.stat().st_mtime_ns, state.read_bytes())

    code, out, err = run(capsys, "verify", VERSION)

    assert code == EXIT_REFERENCE_MISSING
    assert f"校验清单：{VERSION}（索引 5，来源 Vanilla，6 条）" in out
    assert "缺失 2 条：" in out
    assert "assets/minecraft/sounds.json" in out
    assert "assets/minecraft/textures/block/stone.png" in out
    assert "体积不符 1 条：" in out
    assert "assets/minecraft/textures/block/dirt.png" in out
    assert "清单可能已过期" in err
    assert _snapshot(repo) == repo_before
    assert _snapshot(home) == home_before
    assert (state.stat().st_mtime_ns, state.read_bytes()) == state_before

    cache = _cache(home)
    cache.unlink()
    repo_after_delete = _snapshot(repo)
    home_after_delete = _snapshot(home)
    state_after_delete = (state.stat().st_mtime_ns, state.read_bytes())

    code, out, err = run(capsys, "verify", VERSION)

    assert code == EXIT_USAGE
    assert out == ""
    assert "没有清单缓存" in err
    assert not cache.exists()
    assert _snapshot(repo) == repo_after_delete
    assert _snapshot(home) == home_after_delete
    assert (state.stat().st_mtime_ns, state.read_bytes()) == state_after_delete


def test_verify_total_schema_too_new_is_unreadable(
    repo: Path, ws: Path, home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _two_cached(repo, capsys)
    (home / "manifests" / "future.json").write_text(json.dumps({"schema": 99}), encoding="utf-8")

    code, out, err = run(capsys, "verify", "--total")

    assert code == EXIT_SCHEMA_TOO_NEW
    assert "校验全部清单缓存：3 份" in out
    assert "1.20.1：缺失 1 条" in out
    assert "1.21.8：引用完好" in out
    assert "future：无法读取：" in out
    assert "汇总：3 份清单，1 份引用完好，1 份有问题，1 份无法读取" in out
    assert "错误：1 份清单无法读取。" in err


def test_verify_total_corrupt_cache_is_unreadable(
    repo: Path, ws: Path, home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _two_cached(repo, capsys)
    (home / "manifests" / "broken.json").write_text("{}", encoding="utf-8")

    code, out, err = run(capsys, "verify", "--total")

    assert code == EXIT_CORRUPT
    assert "校验全部清单缓存：3 份" in out
    assert "1.20.1：缺失 1 条" in out
    assert "1.21.8：引用完好" in out
    assert "broken：无法读取：" in out
    assert "汇总：3 份清单，1 份引用完好，1 份有问题，1 份无法读取" in out
    assert "错误：1 份清单无法读取。" in err


def test_verify_total_unopenable_jar_is_unreadable(
    repo: Path, ws: Path, home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _two_cached(repo, capsys)
    (repo / "versions" / "Vanilla" / "Vanilla.jar").write_bytes(b"not a zip")

    code, out, err = run(capsys, "verify", "--total")

    assert code == EXIT_PARTIAL
    assert "校验全部清单缓存：2 份" in out
    assert "1.20.1：无法读取：版本 jar 无法打开" in out
    assert "1.21.8：引用完好" in out
    assert "汇总：2 份清单，1 份引用完好，0 份有问题，1 份无法读取" in out
    assert "错误：1 份清单无法读取。" in err


def test_verify_total_mixed_refs_reports_both(
    repo: Path, ws: Path, home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _two_cached(repo, capsys)

    code, out, err = run(capsys, "verify", "--total")

    assert code == EXIT_REFERENCE_MISSING
    assert "校验全部清单缓存：2 份" in out
    assert "1.20.1：缺失 1 条" in out
    assert "1.21.8：引用完好" in out
    assert "汇总：2 份清单，1 份引用完好，1 份有问题，0 份无法读取" in out
    assert err == ""


def test_verify_total_without_cache_exits_zero(
    repo: Path, ws: Path, home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _two_cached(repo, capsys)
    for path in (home / "manifests").glob("*.json"):
        path.unlink()

    code, out, err = run(capsys, "verify", "--total")

    assert code == EXIT_OK
    assert out == "没有清单缓存。\n"
    assert err == ""


def test_verify_jar_mtime_drift_is_warning_only(
    repo: Path, ws: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    assert run(capsys, "checkout", VERSION)[0] == EXIT_OK
    jar = repo / "versions" / "Vanilla" / "Vanilla.jar"
    stamp = jar.stat().st_mtime_ns + 5_000_000_000
    os.utime(jar, ns=(stamp, stamp))

    code, out, err = run(capsys, "verify", VERSION)

    assert code == EXIT_OK
    assert "引用完好" in out
    assert "mtime 已变化" in err


def test_verify_index_drift_is_warning_only(
    repo: Path, ws: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    assert run(capsys, "checkout", VERSION)[0] == EXIT_OK
    version_json = repo / "versions" / "Vanilla" / "Vanilla.json"
    data = json.loads(version_json.read_text(encoding="utf-8"))
    data["assetIndex"] = {"id": "26"}
    version_json.write_text(json.dumps(data), encoding="utf-8")

    code, out, err = run(capsys, "verify", VERSION)

    assert code == EXIT_OK
    assert "引用完好" in out
    assert "索引与清单不一致（清单 5，当前 26）" in err


def test_verify_missing_index_is_warning_only(
    repo: Path, ws: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    assert run(capsys, "checkout", VERSION)[0] == EXIT_OK
    (repo / "assets" / "indexes" / "5.json").unlink()

    code, out, err = run(capsys, "verify", VERSION)

    assert code == EXIT_OK
    assert "引用完好" in out
    assert "无法解析当前索引" in err


def test_verify_truncates_missing_lists_by_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = build_many(tmp_path / "many", 21)
    work = tmp_path / "many-work"
    work.mkdir()
    monkeypatch.chdir(work)
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    assert run(capsys, "checkout", VERSION)[0] == EXIT_OK
    for index in range(21):
        digest = hashlib.sha1(f"tile-{index}".encode()).hexdigest()
        (repo / "assets" / "objects" / digest[:2] / digest).unlink()

    code, out, _err = run(capsys, "verify", VERSION)

    assert code == EXIT_REFERENCE_MISSING
    assert "缺失 21 条：" in out
    assert len([line for line in out.splitlines() if line.startswith("  assets/minecraft/")]) == 20
    assert "共 21 项" in out
    assert "--all" in out

    code, out_all, _err = run(capsys, "verify", VERSION, "--all")

    assert code == EXIT_REFERENCE_MISSING
    assert (
        len([line for line in out_all.splitlines() if line.startswith("  assets/minecraft/")]) == 21
    )
    assert "共 21 项" not in out_all
