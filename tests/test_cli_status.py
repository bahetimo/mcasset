"""`status` 端到端：统计、缺少状态、只读、旧格式与截断。"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from helpers.repo_factory import RepoFactory
from mcasset import cli, workspace
from mcasset.errors import EXIT_CORRUPT, EXIT_OK, EXIT_SCHEMA_TOO_NEW, EXIT_USAGE

VERSION = "1.20.1"
OBJECTS = {
    "minecraft/textures/block/stone.png": b"stone",
    "minecraft/textures/block/dirt.png": b"dirt",
    "minecraft/lang/zh_cn.json": b'{"a":1}',
}


def _run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = cli.main(list(argv))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def _build_repo(tmp_path: Path) -> Path:
    return (
        RepoFactory(tmp_path / "repo")
        .add_index("5", OBJECTS)
        .add_instance("Vanilla", client_version=VERSION, index="5")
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


def _state(work: Path) -> Path:
    return work / workspace.STATE_DIR / workspace.STATE_NAME


def _checkout(capsys: pytest.CaptureFixture[str], repo: Path) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", VERSION)


def test_status_fresh_checkout(repo: Path, work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _checkout(capsys, repo)

    code, out, err = _run(capsys, "status")

    assert code == EXIT_OK
    assert f"工作区：{work.as_posix()}" in out
    assert f"仓库：{repo.as_posix()}" in out
    assert f"快照版本：{VERSION}（索引 5）" in out
    assert "检出时间：" in out
    assert "检出范围：全部" in out
    assert "\n检出范围：全部\n文件：3 个，其中 0 个已修改、0 个缺失" in out
    assert "文件：3 个，其中 0 个已修改、0 个缺失" in out
    assert "已修改的文件：" not in out
    assert "缺失的文件：" not in out
    assert err == ""


def test_status_modified_and_missing(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _checkout(capsys, repo)
    (work / "assets/minecraft/textures/block/stone.png").write_bytes(b"changed")
    (work / "assets/minecraft/lang/zh_cn.json").unlink()

    code, out, _ = _run(capsys, "status")

    assert code == EXIT_OK
    assert "文件：3 个，其中 1 个已修改、1 个缺失" in out
    assert "已修改的文件：" in out
    assert "  assets/minecraft/textures/block/stone.png" in out
    assert "缺失的文件：" in out
    assert "  assets/minecraft/lang/zh_cn.json" in out


def test_status_touch_is_unchanged(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _checkout(capsys, repo)
    target = work / "assets/minecraft/textures/block/stone.png"
    moment = target.stat().st_mtime_ns + 5_000_000_000
    os.utime(target, ns=(moment, moment))

    code, out, _ = _run(capsys, "status")

    assert code == EXIT_OK
    assert "文件：3 个，其中 0 个已修改、0 个缺失" in out


def test_status_without_state(repo: Path, work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, _, err = _run(capsys, "status")
    assert code == EXIT_USAGE
    assert "当前目录不是已检出的工作区。" in err
    assert "请先执行 mcasset checkout <版本>。" in err

    (work / workspace.STATE_DIR).mkdir()
    code, _, err = _run(capsys, "status")
    assert code == EXIT_USAGE
    assert "当前目录的检出未完成（存在 .mcasset/，但没有状态记录）。" in err
    assert "请重新执行 mcasset checkout <版本> 完成检出。" in err


def test_status_corrupt_and_too_new(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _checkout(capsys, repo)
    path = _state(work)

    path.write_text("{", encoding="utf-8")
    code, _, err = _run(capsys, "status")
    assert code == EXIT_CORRUPT
    assert "工作区状态文件无法解析" in err

    path.write_text(json.dumps({"schema": 99}), encoding="utf-8")
    code, _, err = _run(capsys, "status")
    assert code == EXIT_SCHEMA_TOO_NEW
    assert "格式版本为 99" in err


def test_status_old_format_record_not_rewritten(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _checkout(capsys, repo)
    path = _state(work)
    data = json.loads(path.read_text(encoding="utf-8"))
    key = "assets/minecraft/textures/block/stone.png"
    data["files"][key] = data["files"][key]["hash"]
    path.write_text(json.dumps(data), encoding="utf-8")
    before = path.read_bytes()

    code, out, _ = _run(capsys, "status")

    assert code == EXIT_OK
    assert "文件：3 个，其中 0 个已修改、0 个缺失" in out
    assert path.read_bytes() == before


def test_status_is_read_only(repo: Path, work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _checkout(capsys, repo)
    state_before = _state(work).read_bytes()
    resources = {
        path: (path.stat().st_mtime_ns, path.read_bytes())
        for path in (work / "assets").rglob("*")
        if path.is_file()
    }

    code, _, _ = _run(capsys, "status")

    assert code == EXIT_OK
    assert _state(work).read_bytes() == state_before
    for path, (mtime, content) in resources.items():
        assert path.stat().st_mtime_ns == mtime
        assert path.read_bytes() == content


def test_status_does_not_read_config_or_repo(
    repo: Path, work: Path, home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _checkout(capsys, repo)
    (home / "config.json").unlink()
    (home / "repo-scan.json").unlink()
    moved = repo.with_name("repo-moved")
    repo.rename(moved)

    code, out, _ = _run(capsys, "status")

    assert code == EXIT_OK
    assert f"仓库：{repo.as_posix()}" in out
    assert "文件：3 个，其中 0 个已修改、0 个缺失" in out


def test_status_path_with_space_and_chinese(
    tmp_path: Path, home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    objects = {"minecraft/textures/block/中文 空格.png": b"x"}
    repo = (
        RepoFactory(tmp_path / "unicode")
        .add_index("5", objects)
        .add_instance("Vanilla", client_version=VERSION, index="5")
        .build()
    )
    work = tmp_path / "unicode-work"
    work.mkdir()
    monkeypatch.chdir(work)
    _checkout(capsys, repo)
    (work / "assets/minecraft/textures/block/中文 空格.png").write_bytes(b"changed")

    code, out, _ = _run(capsys, "status")

    assert code == EXIT_OK
    assert "  assets/minecraft/textures/block/中文 空格.png" in out


def test_status_truncation_and_all(
    tmp_path: Path, home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    objects = {f"minecraft/textures/block/t{i}.png": f"x{i}".encode() for i in range(21)}
    repo = (
        RepoFactory(tmp_path / "trunc")
        .add_index("5", objects)
        .add_instance("Vanilla", client_version=VERSION, index="5")
        .build()
    )
    work = tmp_path / "trunc-work"
    work.mkdir()
    monkeypatch.chdir(work)
    _checkout(capsys, repo)
    for i in range(21):
        (work / f"assets/minecraft/textures/block/t{i}.png").write_bytes(b"changed")

    code, out, _ = _run(capsys, "status")
    assert code == EXIT_OK
    assert "文件：21 个，其中 21 个已修改、0 个缺失" in out
    assert "…（共 21 项，用 --all 显示全部）" in out

    code, out_all, _ = _run(capsys, "status", "--all")
    assert code == EXIT_OK
    assert "…（共 21 项" not in out_all
    assert out_all.count("assets/minecraft/textures/block/t") >= 21


def test_status_rejects_json(repo: Path, work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["status", "--json"])

    assert excinfo.value.code == EXIT_USAGE
    assert "无法识别的参数：--json" in capsys.readouterr().err


def test_status_shows_scope_variants(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))

    _run(capsys, "checkout", VERSION, "--only", "sounds,textures")
    code, out, _ = _run(capsys, "status")
    assert code == EXIT_OK
    assert "检出范围：仅 sounds、textures" in out

    _run(capsys, "checkout", VERSION, "--exclude", "sounds")
    code, out, _ = _run(capsys, "status")
    assert code == EXIT_OK
    assert "检出范围：全部，排除 sounds" in out

    _run(capsys, "checkout", VERSION, "--only", "textures", "--exclude", "textures/block")
    code, out, _ = _run(capsys, "status")
    assert code == EXIT_OK
    assert "检出范围：仅 textures，排除 textures/block" in out


def test_status_shows_zero_match_scope_with_empty_files(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _checkout(capsys, repo)
    _run(capsys, "checkout", VERSION, "--only", "nope")

    code, out, _ = _run(capsys, "status")

    assert code == EXIT_OK
    assert "检出范围：仅 nope" in out
    assert "文件：0 个，其中 0 个已修改、0 个缺失" in out


def test_status_shows_legacy_scope_as_unrecorded(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _checkout(capsys, repo)
    path = _state(work)
    data = json.loads(path.read_text(encoding="utf-8"))
    del data["scope"]
    path.write_text(json.dumps(data), encoding="utf-8")

    code, out, _ = _run(capsys, "status")

    assert code == EXIT_OK
    assert "检出范围：未记录" in out


def test_status_scope_is_not_truncated_and_ignores_all(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _checkout(capsys, repo)
    prefixes = [f"r{i:02d}" for i in range(8)]
    _run(capsys, "checkout", VERSION, "--only", ",".join(prefixes))

    code, out, _ = _run(capsys, "status")
    code_all, out_all, _ = _run(capsys, "status", "--all")

    expected = "检出范围：仅 " + "、".join(prefixes)
    assert code == code_all == EXIT_OK
    assert expected in out
    assert expected in out_all
    assert "等 8 个范围" not in out


def test_status_rejects_invalid_scope_type(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _checkout(capsys, repo)
    path = _state(work)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["scope"] = {"only": "textures", "exclude": []}
    path.write_text(json.dumps(data), encoding="utf-8")

    code, _, err = _run(capsys, "status")

    assert code == EXIT_CORRUPT
    assert "scope" in err
