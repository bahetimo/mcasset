"""`verify` 端到端：三种形态、退出码、警告、截断与只读。"""

from __future__ import annotations

import hashlib
import json
import os
import zipfile
from pathlib import Path

import pytest

from helpers.repo_factory import RepoFactory
from mcasset import cli, manifest
from mcasset.errors import (
    EXIT_CORRUPT,
    EXIT_NOT_CONFIGURED,
    EXIT_OK,
    EXIT_PARTIAL,
    EXIT_REFERENCE_MISSING,
    EXIT_SCHEMA_TOO_NEW,
    EXIT_USAGE,
)

VERSION_A = "1.20.1"
VERSION_B = "1.21.8"
OBJECT_A = "assets/minecraft/textures/block/stone.png"
JAR_A = "assets/minecraft/textures/item/apple.png"
OBJECT_B = "assets/minecraft/sounds/c.ogg"
JAR_B = "assets/minecraft/textures/item/stick.png"


def _run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = cli.main(list(argv))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def _build_repo(tmp_path: Path) -> Path:
    return (
        RepoFactory(tmp_path / "repo")
        .add_index("5", {"minecraft/textures/block/stone.png": b"stone"})
        .add_index("26", {"minecraft/sounds/c.ogg": b"object-c"})
        .add_instance(
            "Vanilla",
            client_version=VERSION_A,
            index="5",
            jar_files={JAR_A: b"apple"},
        )
        .add_instance(
            "Modern",
            client_version=VERSION_B,
            index="26",
            jar_files={JAR_B: b"stick"},
        )
        .build()
    )


@pytest.fixture
def repo(tmp_path: Path, home: Path) -> Path:
    return _build_repo(tmp_path)


@pytest.fixture
def work(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    target = tmp_path / "work"
    target.mkdir()
    monkeypatch.chdir(target)
    return target


def _object(repo: Path, data: bytes) -> Path:
    digest = hashlib.sha1(data).hexdigest()
    return repo / "assets" / "objects" / digest[:2] / digest


def _cache(version: str) -> Path:
    return Path(manifest.cache_path(version))


def _state(work: Path) -> Path:
    return work / ".mcasset" / "state.json"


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


def test_verify_version_ok(repo: Path, work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", VERSION_A)

    code, out, err = _run(capsys, "verify", VERSION_A)

    assert code == EXIT_OK
    assert f"校验清单：{VERSION_A}（索引 5，来源 Vanilla，2 条）" in out
    assert "引用完好：2 条" in out
    assert err == ""


def test_verify_missing_object(repo: Path, work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", VERSION_A)
    _object(repo, b"stone").unlink()

    code, out, _ = _run(capsys, "verify", VERSION_A)

    assert code == EXIT_REFERENCE_MISSING
    assert "缺失 1 条：" in out
    assert OBJECT_A in out


def test_verify_object_size_mismatch(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", VERSION_A)
    _object(repo, b"stone").write_bytes(b"x")

    code, out, _ = _run(capsys, "verify", VERSION_A)

    assert code == EXIT_REFERENCE_MISSING
    assert "体积不符 1 条：" in out
    assert OBJECT_A in out


def test_verify_missing_jar_entry(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", VERSION_A)
    jar = repo / "versions" / "Vanilla" / "Vanilla.jar"
    with zipfile.ZipFile(jar, "w", zipfile.ZIP_STORED) as archive:
        archive.writestr("assets/minecraft/textures/other.png", b"other")

    code, out, err = _run(capsys, "verify", VERSION_A)

    assert code == EXIT_REFERENCE_MISSING
    assert "缺失 1 条：" in out
    assert JAR_A in out
    assert "清单可能已过期" in err


def test_verify_missing_jar_is_unverifiable(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", VERSION_A)
    (repo / "versions" / "Vanilla" / "Vanilla.jar").unlink()

    code, out, _ = _run(capsys, "verify", VERSION_A)

    assert code == EXIT_REFERENCE_MISSING
    assert "无法校验 1 条：版本 jar 不存在" in out


def test_verify_no_cache(repo: Path, work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _run(capsys, "cfg", str(repo))

    code, out, err = _run(capsys, "verify", VERSION_A)

    assert code == EXIT_USAGE
    assert out == ""
    assert f"版本 {VERSION_A} 没有清单缓存，无法校验引用。" in err
    assert "mcasset checkout" in err


def test_verify_without_state(repo: Path, work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _run(capsys, "cfg", str(repo))

    code, _, err = _run(capsys, "verify")

    assert code == EXIT_USAGE
    assert "当前目录没有可用的工作区状态" in err


def test_verify_state_repo_missing(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", VERSION_A)
    data = json.loads(_state(work).read_text(encoding="utf-8"))
    data["repo"] = str(work / "missing-repo")
    _state(work).write_text(json.dumps(data), encoding="utf-8")

    code, _, err = _run(capsys, "verify")

    assert code == EXIT_NOT_CONFIGURED
    assert "快照记录的仓库路径不存在或不是目录" in err


def test_verify_workspace_cache_missing(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", VERSION_A)
    _cache(VERSION_A).unlink()

    code, _, err = _run(capsys, "verify")

    assert code == EXIT_USAGE
    assert f"版本 {VERSION_A} 没有清单缓存" in err


def test_verify_cache_corrupt_and_too_new(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", VERSION_A)
    path = _cache(VERSION_A)

    path.write_text("{", encoding="utf-8")
    code, _, err = _run(capsys, "verify", VERSION_A)
    assert code == EXIT_CORRUPT
    assert "清单文件无法解析" in err

    data = {"schema": 99}
    path.write_text(json.dumps(data), encoding="utf-8")
    code, _, err = _run(capsys, "verify", VERSION_A)
    assert code == EXIT_SCHEMA_TOO_NEW
    assert "格式版本为 99" in err


def test_verify_cache_version_mismatch(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", VERSION_A)
    path = _cache(VERSION_A)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["version"] = "9.9.9"
    path.write_text(json.dumps(data), encoding="utf-8")

    code, _, err = _run(capsys, "verify", VERSION_A)

    assert code == EXIT_CORRUPT
    assert "清单缓存与请求的版本不一致" in err


def test_verify_stale_and_index_warnings(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", VERSION_A)
    jar = repo / "versions" / "Vanilla" / "Vanilla.jar"
    moment = jar.stat().st_mtime_ns + 5_000_000_000
    os.utime(jar, ns=(moment, moment))

    code, _, err = _run(capsys, "verify", VERSION_A)

    assert code == EXIT_OK
    assert "mtime 已变化" in err

    version_json = repo / "versions" / "Vanilla" / "Vanilla.json"
    data = json.loads(version_json.read_text(encoding="utf-8"))
    data["assetIndex"] = {"id": "26"}
    version_json.write_text(json.dumps(data), encoding="utf-8")

    code, _, err = _run(capsys, "verify", VERSION_A)

    assert code == EXIT_OK
    assert "索引与清单不一致" in err


def test_verify_index_missing_is_warning(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", VERSION_A)
    (repo / "assets" / "indexes" / "5.json").unlink()

    code, _, err = _run(capsys, "verify", VERSION_A)

    assert code == EXIT_OK
    assert "无法解析当前索引" in err


def test_verify_total(repo: Path, work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", VERSION_A)
    _run(capsys, "checkout", VERSION_B)
    _object(repo, b"stone").unlink()

    code, out, _ = _run(capsys, "verify", "--total")

    assert code == EXIT_REFERENCE_MISSING
    assert "校验全部清单缓存：2 份" in out
    assert f"{VERSION_A}：缺失 1 条（2 条）" in out
    assert f"{VERSION_B}：引用完好（2 条）" in out
    assert "汇总：2 份清单，1 份引用完好，1 份有问题，0 份无法读取" in out
    assert "  缺失：" in out
    assert f"    {OBJECT_A}" in out


def test_verify_total_unreadable_and_priority(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", VERSION_A)
    broken = Path(manifest.manifest_dir()) / "broken.json"
    broken.write_text("{}", encoding="utf-8")

    code, out, err = _run(capsys, "verify", "--total")

    assert code == EXIT_CORRUPT
    assert "broken：无法读取" in out
    assert "错误：1 份清单无法读取。" in err
    assert "请修复或删除对应的清单缓存" in err


def test_verify_total_corrupt_jar(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", VERSION_A)
    (repo / "versions" / "Vanilla" / "Vanilla.jar").write_bytes(b"not a zip")

    code, out, err = _run(capsys, "verify", "--total")

    assert code == EXIT_PARTIAL
    assert "1.20.1：无法读取：版本 jar 无法打开" in out
    assert "错误：1 份清单无法读取。" in err


def test_verify_total_empty_and_ignores_tmp(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    directory = Path(manifest.manifest_dir())
    directory.mkdir(parents=True, exist_ok=True)
    (directory / ".tmp-broken.json").write_text("{", encoding="utf-8")
    (directory / "notes.txt").write_text("x", encoding="utf-8")

    code, out, err = _run(capsys, "verify", "--total")

    assert code == EXIT_OK
    assert out == "没有清单缓存。\n"
    assert err == ""


def test_verify_total_and_version_conflict(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))

    code, _, err = _run(capsys, "verify", VERSION_A, "--total")

    assert code == EXIT_USAGE
    assert "--total 不能与版本同时给出。" in err


def test_verify_truncation_and_all(
    tmp_path: Path, home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    objects = {f"minecraft/textures/block/t{i}.png": f"x{i}".encode() for i in range(21)}
    repo = (
        RepoFactory(tmp_path / "trunc")
        .add_index("5", objects)
        .add_instance("Vanilla", client_version=VERSION_A, index="5")
        .build()
    )
    work = tmp_path / "trunc-work"
    work.mkdir()
    monkeypatch.chdir(work)
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", VERSION_A)
    for data in objects.values():
        _object(repo, data).unlink()

    code, out, _ = _run(capsys, "verify", VERSION_A)
    assert code == EXIT_REFERENCE_MISSING
    assert "缺失 21 条：" in out
    assert "…（共 21 项，用 --all 显示全部）" in out

    code, out_all, _ = _run(capsys, "verify", VERSION_A, "--all")
    assert code == EXIT_REFERENCE_MISSING
    assert "…（共 21 项" not in out_all
    assert out_all.count("assets/minecraft/textures/block/t") >= 21


def test_verify_is_read_only(repo: Path, work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", VERSION_A)
    repo_before = _snapshot(repo)
    home_before = _snapshot(Path(os.environ["MCASSET_HOME"]))
    state_before = _state(work).read_bytes()

    code, _, _ = _run(capsys, "verify", VERSION_A)

    assert code == EXIT_OK
    assert _snapshot(repo) == repo_before
    assert _snapshot(Path(os.environ["MCASSET_HOME"])) == home_before
    assert _state(work).read_bytes() == state_before


def test_verify_no_config(
    tmp_path: Path,
    home: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    work = tmp_path / "bare"
    work.mkdir()
    monkeypatch.chdir(work)

    code, _, err = _run(capsys, "verify", "--total")

    assert code == EXIT_NOT_CONFIGURED
    assert "尚未配置仓库" in err
