"""`clean` 端到端：四类计数、退出码、预演、截断与只删不改。"""

from __future__ import annotations

import json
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
STONE = "assets/minecraft/textures/block/stone.png"
DIRT = "assets/minecraft/textures/block/dirt.png"
LANG = "assets/minecraft/lang/zh_cn.json"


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


def test_clean_removes_whole_snapshot(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _checkout(capsys, repo)

    code, out, err = _run(capsys, "clean")

    assert code == EXIT_OK
    assert "清理快照：1.20.1（索引 5）" in out
    assert "已删除 3 个，强制删除 0 个，跳过 0 个，缺失 0 个" in out
    assert "释放 16 B，耗时" in out
    assert "注意：已删除 .mcasset/，该目录不再受本工具管理。" in out
    assert "（预演" not in out
    assert err == ""
    assert not (work / "assets").exists()
    assert not (work / workspace.STATE_DIR).exists()


def test_clean_keeps_user_files(repo: Path, work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _checkout(capsys, repo)
    (work / "notes.txt").write_bytes(b"mine")
    (work / "assets/minecraft/textures/block/my.png").write_bytes(b"my")

    code, _, _ = _run(capsys, "clean")

    assert code == EXIT_OK
    assert (work / "notes.txt").read_bytes() == b"mine"
    assert (work / "assets/minecraft/textures/block/my.png").read_bytes() == b"my"


def test_clean_keeps_directory_holding_user_empty_dir(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _checkout(capsys, repo)
    (work / "assets/minecraft/textures/block/mine").mkdir()

    code, _, _ = _run(capsys, "clean")

    assert code == EXIT_OK
    assert (work / "assets/minecraft/textures/block").is_dir()
    assert (work / "assets/minecraft/textures/block/mine").is_dir()


def test_clean_skips_modified_by_default(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _checkout(capsys, repo)
    target = work / STONE
    target.write_bytes(b"changed")
    mtime = target.stat().st_mtime_ns

    code, out, err = _run(capsys, "clean")

    assert code == EXIT_OK
    assert "已删除 2 个，强制删除 0 个，跳过 1 个，缺失 0 个" in out
    assert "释放 11 B，耗时" in out
    assert "注意：已删除 .mcasset/，该目录不再受本工具管理。" in out
    assert "警告：1 个文件已被修改，未删除：" in err
    assert f"  {STONE}" in err
    assert "如需删除，加 --force 重新执行。" in err
    assert target.read_bytes() == b"changed"
    assert target.stat().st_mtime_ns == mtime


def test_clean_force_deletes_modified(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _checkout(capsys, repo)
    target = work / STONE
    target.write_bytes(b"changed")

    code, out, err = _run(capsys, "clean", "--force")

    assert code == EXIT_OK
    assert "已删除 2 个，强制删除 1 个，跳过 0 个，缺失 0 个" in out
    assert "释放 18 B，耗时" in out
    assert "注意：1 个被修改过的文件已随 --force 删除：" in out
    assert f"  {STONE}" in out
    assert "警告" not in err
    assert not target.exists()


def test_clean_counts_missing(repo: Path, work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _checkout(capsys, repo)
    (work / LANG).unlink()

    code, out, _ = _run(capsys, "clean")

    assert code == EXIT_OK
    assert "已删除 2 个，强制删除 0 个，跳过 0 个，缺失 1 个" in out


def test_clean_without_state(repo: Path, work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, _, err = _run(capsys, "clean")

    assert code == EXIT_USAGE
    assert "错误：当前目录不是已检出的工作区。" in err
    assert "没有可清理的快照；如需清空目录，请手工删除。" in err


def test_clean_residual_marker(repo: Path, work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (work / workspace.STATE_DIR).mkdir()
    (work / "assets").mkdir()
    (work / "assets/keep.txt").write_bytes(b"keep")

    code, out, err = _run(capsys, "clean")

    assert code == EXIT_OK
    assert out == ""
    assert "警告：当前目录的检出未完成（存在 .mcasset/，但没有状态记录）。" in err
    assert "已删除残留的 .mcasset/；没有状态记录的资源文件未被清理。" in err
    assert "如需清空，请手工删除本目录内容。" in err
    assert not (work / workspace.STATE_DIR).exists()
    assert (work / "assets/keep.txt").read_bytes() == b"keep"


def test_clean_residual_with_extra_content(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (work / workspace.STATE_DIR).mkdir()
    (work / workspace.STATE_DIR / "extra.txt").write_bytes(b"extra")

    code, _, err = _run(capsys, "clean")

    assert code == EXIT_OK
    assert "`.mcasset/` 里还有其他内容，目录标记保留；没有状态记录的资源文件未被清理。" in err
    assert (work / workspace.STATE_DIR / "extra.txt").exists()


def test_clean_corrupt_and_too_new(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _checkout(capsys, repo)
    path = _state(work)

    path.write_text("{", encoding="utf-8")
    code, _, err = _run(capsys, "clean")
    assert code == EXIT_CORRUPT
    assert "工作区状态文件无法解析" in err

    path.write_text(json.dumps({"schema": 99}), encoding="utf-8")
    code, _, err = _run(capsys, "clean")
    assert code == EXIT_SCHEMA_TOO_NEW
    assert "格式版本为 99" in err

    assert (work / STONE).exists()


def test_clean_rejects_escaping_path(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _checkout(capsys, repo)
    path = _state(work)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["files"]["assets/minecraft/../../evil.png"] = data["files"].pop(LANG)
    path.write_text(json.dumps(data), encoding="utf-8")

    code, _, err = _run(capsys, "clean")

    assert code == EXIT_CORRUPT
    assert "错误：状态记录的路径 assets/minecraft/../../evil.png 不在工作区内。" in err
    assert "本次未删除任何文件" in err
    assert (work / STONE).exists()
    assert (work / DIRT).exists()


def test_clean_dry_run_touches_nothing(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _checkout(capsys, repo)
    state = _state(work)
    before = state.read_bytes()
    state_mtime = state.stat().st_mtime_ns
    resources = {
        path: (path.stat().st_mtime_ns, path.read_bytes())
        for path in (work / "assets").rglob("*")
        if path.is_file()
    }

    code, out, err = _run(capsys, "clean", "--dry-run")

    assert code == EXIT_OK
    assert "将删除 3 个，强制删除 0 个，跳过 0 个，缺失 0 个" in out
    assert "将释放 16 B，耗时" in out
    assert "注意：将删除 .mcasset/，该目录不再受本工具管理。" in out
    assert "（预演，未删除任何文件）" in out
    assert err == ""
    assert state.read_bytes() == before
    assert state.stat().st_mtime_ns == state_mtime
    for path, (mtime, content) in resources.items():
        assert path.stat().st_mtime_ns == mtime
        assert path.read_bytes() == content


def test_clean_dry_run_predicts_non_empty_marker(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _checkout(capsys, repo)
    (work / workspace.STATE_DIR / "extra.txt").write_bytes(b"extra")

    code, out, _ = _run(capsys, "clean", "--dry-run")

    assert code == EXIT_OK
    assert "注意：.mcasset/ 里还有其他内容，目录标记保留。" in out
    assert _state(work).exists()
    assert (work / workspace.STATE_DIR / "extra.txt").exists()


def test_clean_replacement_directory_is_skipped(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _checkout(capsys, repo)
    target = work / STONE
    target.unlink()
    target.mkdir()

    code, out, _ = _run(capsys, "clean", "--dry-run", "--force")

    assert code == EXIT_OK
    assert "强制删除 0 个" in out
    assert "跳过 1 个" in out
    assert target.is_dir()


def test_clean_empty_record(repo: Path, work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _checkout(capsys, repo)
    path = _state(work)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["files"] = {}
    path.write_text(json.dumps(data), encoding="utf-8")

    code, out, err = _run(capsys, "clean")

    assert code == EXIT_OK
    assert "没有需要处理的文件。" in out
    assert "释放" not in out
    assert "注意：已删除 .mcasset/，该目录不再受本工具管理。" in out
    assert err == ""
    assert (work / STONE).exists()
    assert not (work / workspace.STATE_DIR).exists()


def test_clean_keeps_non_empty_state_dir(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _checkout(capsys, repo)
    (work / workspace.STATE_DIR / "extra.txt").write_bytes(b"extra")

    code, out, _ = _run(capsys, "clean")

    assert code == EXIT_OK
    assert "注意：.mcasset/ 里还有其他内容，目录标记保留。" in out
    assert not _state(work).exists()
    assert (work / workspace.STATE_DIR / "extra.txt").exists()


def test_clean_lists_are_sorted(
    tmp_path: Path, home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    objects = {
        "minecraft/textures/block/zeta.png": b"zeta",
        "minecraft/textures/block/alpha.png": b"alpha",
    }
    repo = (
        RepoFactory(tmp_path / "order")
        .add_index("5", objects)
        .add_instance("Vanilla", client_version=VERSION, index="5")
        .build()
    )
    work = tmp_path / "order-work"
    work.mkdir()
    monkeypatch.chdir(work)
    _checkout(capsys, repo)
    (work / "assets/minecraft/textures/block/zeta.png").write_bytes(b"changed")
    (work / "assets/minecraft/textures/block/alpha.png").write_bytes(b"changed")

    _, _, err = _run(capsys, "clean")

    alpha = err.index("  assets/minecraft/textures/block/alpha.png")
    zeta = err.index("  assets/minecraft/textures/block/zeta.png")
    assert alpha < zeta


def test_clean_truncates_skip_list(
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

    code, _, err = _run(capsys, "clean", "--dry-run")
    assert code == EXIT_OK
    assert "21 个文件已被修改，未删除：" in err
    assert "…（共 21 项，用 --all 显示全部）" in err
    assert err.count("  assets/minecraft/textures/block/t") == 20

    code, _, err_all = _run(capsys, "clean", "--dry-run", "--all")
    assert code == EXIT_OK
    assert "…（共 21 项" not in err_all
    assert err_all.count("  assets/minecraft/textures/block/t") == 21


def test_clean_unicode_and_space_path(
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

    code, out, err = _run(capsys, "clean")

    assert code == EXIT_OK
    assert "跳过 1 个" in out
    assert "  assets/minecraft/textures/block/中文 空格.png" in err
    assert (work / "assets/minecraft/textures/block/中文 空格.png").exists()


def test_clean_does_not_read_config_or_repo(
    repo: Path, work: Path, home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _checkout(capsys, repo)
    (home / "config.json").unlink()
    (home / "repo-scan.json").unlink()
    repo.rename(repo.with_name("repo-moved"))

    code, out, _ = _run(capsys, "clean")

    assert code == EXIT_OK
    assert "已删除 3 个" in out
    assert not (work / "assets").exists()


def test_clean_is_delete_only(repo: Path, work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _checkout(capsys, repo)
    target = work / STONE
    target.write_bytes(b"changed")
    mtime = target.stat().st_mtime_ns
    repo_files = {
        path: (path.stat().st_mtime_ns, path.stat().st_size)
        for path in repo.rglob("*")
        if path.is_file()
    }

    code, _, _ = _run(capsys, "clean")

    assert code == EXIT_OK
    assert target.stat().st_mtime_ns == mtime
    assert target.read_bytes() == b"changed"
    for path, (mtime_before, size) in repo_files.items():
        assert path.stat().st_mtime_ns == mtime_before
        assert path.stat().st_size == size


def test_clean_rejects_positional_and_unknown(
    work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    for argv in (
        ["clean", VERSION],
        ["clean", "--only", "textures"],
        ["clean", "--json"],
        ["clean", "--instance", "Vanilla"],
    ):
        with pytest.raises(SystemExit) as excinfo:
            cli.main(argv)
        assert excinfo.value.code == EXIT_USAGE
        assert "请运行 mcasset --help 查看用法。" in capsys.readouterr().err
