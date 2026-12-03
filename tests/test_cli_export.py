"""`export` 端到端行为：仓库导出、工作区导出、输出冲突与预演。"""

from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

import pytest

from helpers.repo_factory import RepoFactory
from mcasset import cli, manifest, paths, workspace
from mcasset.errors import EXIT_OK, EXIT_OUTPUT_EXISTS, EXIT_PARTIAL, EXIT_USAGE

JAR_V1 = {
    "assets/minecraft/textures/block/stone.png": b"stone-1",
    "assets/minecraft/sounds/a.ogg": b"sound-a",
    "assets/minecraft/lang/en_us.json": b'{"a":1}',
}


def _build_repo(tmp_path: Path) -> Path:
    return (
        RepoFactory(tmp_path / "repo")
        .add_index("5", {"minecraft/sounds/b.ogg": b"object-b"})
        .add_instance("Vanilla", client_version="1.20.1", index="5", jar_files=JAR_V1)
        .build()
    )


def _run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = cli.main(list(argv))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


@pytest.fixture
def repo(tmp_path: Path, home: Path) -> Path:
    return _build_repo(tmp_path)


@pytest.fixture
def work(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    target = tmp_path / "work"
    target.mkdir()
    monkeypatch.chdir(target)
    return target


def test_export_repo_full(repo: Path, work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert _run(capsys, "cfg", str(repo))[0] == EXIT_OK

    code, out, _ = _run(capsys, "export", "1.20.1")

    assert code == EXIT_OK
    assert "正在生成清单" in out
    assert "已导出 4 个文件" in out
    output = work / "1.20.1.zip"
    assert output.is_file()
    with zipfile.ZipFile(output) as archive:
        names = archive.namelist()
        assert names == sorted(names)
        assert "assets/minecraft/textures/block/stone.png" in names
        assert "assets/minecraft/sounds/b.ogg" in names
        assert all(info.date_time == (1980, 1, 1, 0, 0, 0) for info in archive.infolist())
        assert all(info.compress_type == zipfile.ZIP_STORED for info in archive.infolist())
        assert not any(info.is_dir() for info in archive.infolist())
        assert archive.read("assets/minecraft/textures/block/stone.png") == b"stone-1"


def test_export_reuses_manifest(repo: Path, work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "export", "1.20.1")

    code, out, _ = _run(capsys, "export", "1.20.1", "--force")

    assert code == EXIT_OK
    assert "复用清单" in out


def test_export_only_textures(repo: Path, work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _run(capsys, "cfg", str(repo))

    code, out, _ = _run(capsys, "export", "1.20.1", "--only", "textures")

    assert code == EXIT_OK
    assert "范围限定生效" in out
    with zipfile.ZipFile(work / "1.20.1.zip") as archive:
        assert all(name.startswith("assets/minecraft/textures/") for name in archive.namelist())


def test_export_refuses_existing_output(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    (work / "1.20.1.zip").write_bytes(b"old")

    code, _, err = _run(capsys, "export", "1.20.1")

    assert code == EXIT_OUTPUT_EXISTS
    assert "输出文件已存在" in err
    assert (work / "1.20.1.zip").read_bytes() == b"old"

    assert _run(capsys, "export", "1.20.1", "--force")[0] == EXIT_OK
    with zipfile.ZipFile(work / "1.20.1.zip") as archive:
        assert "assets/minecraft/textures/block/stone.png" in archive.namelist()


def test_export_workspace(repo: Path, work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1")

    code, out, _ = _run(capsys, "export")

    assert code == EXIT_OK
    assert "以当前工作区为源：1.20.1" in out
    state = workspace.load_state(str(work))
    assert state is not None
    with zipfile.ZipFile(work / "1.20.1.zip") as archive:
        assert set(archive.namelist()) == set(state.files)


def test_export_workspace_modified(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1")
    target = work / "assets/minecraft/textures/block/stone.png"
    target.write_bytes(b"changed-longer")

    code, _, err = _run(capsys, "export")

    assert code == EXIT_OK
    assert "1 个文件已被修改" in err
    with zipfile.ZipFile(work / "1.20.1.zip") as archive:
        assert archive.read("assets/minecraft/textures/block/stone.png") == b"changed-longer"


def test_export_workspace_missing(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1")
    (work / "assets/minecraft/sounds/a.ogg").unlink()

    code, out, err = _run(capsys, "export")

    assert code == EXIT_OK
    assert "1 个文件在工作区中缺失" in err
    assert "（4 条" in out
    assert "已导出 3 个文件" in out
    with zipfile.ZipFile(work / "1.20.1.zip") as archive:
        assert "assets/minecraft/sounds/a.ogg" not in archive.namelist()


def test_export_workspace_without_state(work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, _, err = _run(capsys, "export")

    assert code == EXIT_USAGE
    assert "不是已检出的工作区" in err


def test_export_workspace_rejects_instance(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1")

    code, _, err = _run(capsys, "export", "--instance", "Vanilla")

    assert code == EXIT_USAGE
    assert "--instance" in err


def test_export_dry_run(repo: Path, work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _run(capsys, "cfg", str(repo))

    code, out, _ = _run(capsys, "export", "1.20.1", "--dry-run")

    assert code == EXIT_OK
    assert "预计输出" in out
    assert "（预演，未写入任何文件）" in out
    assert not (work / "1.20.1.zip").exists()
    assert not (work / "1.20.1.zip.part").exists()


def test_export_compress(repo: Path, work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _run(capsys, "cfg", str(repo))

    assert _run(capsys, "export", "1.20.1", "--compress")[0] == EXIT_OK

    with zipfile.ZipFile(work / "1.20.1.zip") as archive:
        assert all(info.compress_type == zipfile.ZIP_DEFLATED for info in archive.infolist())


def test_export_matches_checkout(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    export_dir = tmp_path / "export"
    export_dir.mkdir()
    checkout_dir = tmp_path / "checkout"
    checkout_dir.mkdir()

    monkeypatch.chdir(export_dir)
    assert _run(capsys, "export", "1.20.1")[0] == EXIT_OK
    monkeypatch.chdir(checkout_dir)
    assert _run(capsys, "checkout", "1.20.1")[0] == EXIT_OK

    state = workspace.load_state(str(checkout_dir))
    assert state is not None
    with zipfile.ZipFile(export_dir / "1.20.1.zip") as archive:
        assert set(archive.namelist()) == set(state.files)
        for name in state.files:
            digest = hashlib.sha1(archive.read(name)).hexdigest()
            assert hashlib.sha1((checkout_dir / name).read_bytes()).hexdigest() == digest


def test_export_rejects_unsafe_manifest(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    assert _run(capsys, "export", "1.20.1")[0] == EXIT_OK

    cache = manifest.cache_path("1.20.1")
    data = json.loads(paths.read_text(cache))
    data["files"]["assets/minecraft/../../evil.png"] = {
        "hash": "0" * 40,
        "size": 1,
        "from": "objects",
    }
    paths.write_json(cache, data)

    code, _, err = _run(capsys, "export", "1.20.1", "--force")

    assert code == EXIT_PARTIAL
    assert "路径不合法" in err


def _repo_snapshot(root: Path) -> list[tuple[str, int, int]]:
    return sorted(
        (
            str(path.relative_to(root)).replace("\\", "/"),
            path.stat().st_size,
            path.stat().st_mtime_ns,
        )
        for path in root.rglob("*")
        if path.is_file()
    )


def test_export_leaves_repo_untouched(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    before = _repo_snapshot(repo)

    assert _run(capsys, "export", "1.20.1")[0] == EXIT_OK

    assert _repo_snapshot(repo) == before
