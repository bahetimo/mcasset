"""路径包含的端到端行为：清单、状态、链接与标记路径。"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from helpers.links import dir_link
from helpers.repo_factory import RepoFactory
from mcasset import cli, manifest, workspace
from mcasset.errors import EXIT_CORRUPT, EXIT_OK, EXIT_PARTIAL

JAR = {
    "assets/minecraft/textures/block/stone.png": b"stone-1",
    "assets/minecraft/lang/en_us.json": b'{"a":1}',
}


def _repo(
    tmp_path: Path,
    *,
    index: dict[str, bytes] | None = None,
    jar: dict[str, bytes] | None = None,
) -> Path:
    return (
        RepoFactory(tmp_path / "repo")
        .add_index("5", index or {})
        .add_instance("Vanilla", client_version="1.20.1", index="5", jar_files=jar or JAR)
        .build()
    )


def _run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = cli.main(list(argv))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


@pytest.fixture
def work(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    target = tmp_path / "nested" / "ws"
    target.mkdir(parents=True)
    monkeypatch.chdir(target)
    return target


@pytest.fixture
def repo(tmp_path: Path, home: Path) -> Path:
    return _repo(tmp_path)


def test_checkout_rejects_unsafe_manifest_at_build(
    tmp_path: Path,
    home: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = _repo(tmp_path, index={"minecraft/../../../evil-index.txt": b"evil"})
    work = tmp_path / "ws"
    work.mkdir()
    monkeypatch.chdir(work)
    code, _, _ = _run(capsys, "cfg", str(repo))
    assert code == EXIT_OK
    code, _, err = _run(capsys, "checkout", "1.20.1")

    assert code == EXIT_PARTIAL
    assert "清单中的路径不合法" in err
    assert not (work / workspace.STATE_DIR).exists()


def test_checkout_rejects_unsafe_cached_manifest(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _, _ = _run(capsys, "cfg", str(repo))
    assert code == EXIT_OK
    code, _, _ = _run(capsys, "checkout", "1.20.1")
    assert code == EXIT_OK

    cache = manifest.cache_path("1.20.1")
    cached = manifest.load(cache)
    assert cached is not None
    cached.files["assets/minecraft/../../../evil-cache.txt"] = manifest.Entry("h", 1, "jar")
    manifest.save(cache, cached)

    code, _, err = _run(capsys, "checkout", "1.20.1")

    assert code == EXIT_PARTIAL
    assert "assets/minecraft/../../../evil-cache.txt" in err


def test_checkout_rejects_unsafe_state_record(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _, _ = _run(capsys, "cfg", str(repo))
    assert code == EXIT_OK
    code, _, _ = _run(capsys, "checkout", "1.20.1")
    assert code == EXIT_OK

    victim = work.parent.parent / "victim.txt"
    victim.write_bytes(b"safe")
    state_file = work / workspace.STATE_DIR / workspace.STATE_NAME
    data = json.loads(state_file.read_text(encoding="utf-8"))
    data["files"]["../../victim.txt"] = {"hash": "h", "size": 4, "mtime_ns": 1}
    state_file.write_text(json.dumps(data), encoding="utf-8")

    code, _, err = _run(capsys, "checkout", "1.20.1")

    assert code == EXIT_CORRUPT
    assert "../../victim.txt" in err
    assert victim.read_bytes() == b"safe"


def test_checkout_rejects_write_through_junction(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _, _ = _run(capsys, "cfg", str(repo))
    assert code == EXIT_OK
    code, _, _ = _run(capsys, "checkout", "1.20.1")
    assert code == EXIT_OK

    outside = work.parent / "outside"
    outside.mkdir()
    shutil.rmtree(work / "assets" / "minecraft" / "textures")
    dir_link(work / "assets" / "minecraft" / "textures", outside)

    code, _, err = _run(capsys, "checkout", "1.20.1")

    assert code == EXIT_PARTIAL
    assert "经链接指向工作区之外" in err
    assert not (outside / "block" / "stone.png").exists()


def test_checkout_rejects_remove_through_junction(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _, _ = _run(capsys, "cfg", str(repo))
    assert code == EXIT_OK
    code, _, _ = _run(capsys, "checkout", "1.20.1")
    assert code == EXIT_OK

    outside = work.parent / "outside-remove"
    outside.mkdir()
    victim = outside / "victim.txt"
    victim.write_bytes(b"victim")
    dir_link(work / "assets" / "minecraft" / "textures" / "legacy", outside)

    state_file = work / workspace.STATE_DIR / workspace.STATE_NAME
    data = json.loads(state_file.read_text(encoding="utf-8"))
    data["files"]["assets/minecraft/textures/legacy/victim.txt"] = {
        "hash": "h",
        "size": victim.stat().st_size,
        "mtime_ns": victim.stat().st_mtime_ns,
    }
    state_file.write_text(json.dumps(data), encoding="utf-8")

    code, _, err = _run(capsys, "checkout", "1.20.1")

    assert code == EXIT_PARTIAL
    assert "经链接指向工作区之外" in err
    assert victim.read_bytes() == b"victim"


def test_checkout_link_escape_creates_no_marker_even_in_dry_run(
    repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    work = tmp_path / "fresh"
    work.mkdir()
    outside = tmp_path / "fresh-outside"
    outside.mkdir()
    (work / "assets" / "minecraft").mkdir(parents=True)
    dir_link(work / "assets" / "minecraft" / "textures", outside)
    monkeypatch.chdir(work)
    code, _, _ = _run(capsys, "cfg", str(repo))
    assert code == EXIT_OK

    code, _, err = _run(capsys, "checkout", "--adopt", "1.20.1")
    assert code == EXIT_PARTIAL
    assert "经链接指向工作区之外" in err
    assert not (work / workspace.STATE_DIR).exists()
    assert not any(outside.iterdir())

    code, _, err = _run(capsys, "checkout", "--adopt", "--dry-run", "1.20.1")
    assert code == EXIT_PARTIAL
    assert "经链接指向工作区之外" in err
    assert not (work / workspace.STATE_DIR).exists()


def test_clean_rejects_delete_through_junction(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _, _ = _run(capsys, "cfg", str(repo))
    assert code == EXIT_OK
    code, _, _ = _run(capsys, "checkout", "1.20.1")
    assert code == EXIT_OK

    outside = work.parent / "outside"
    outside.mkdir()
    shutil.rmtree(work / "assets" / "minecraft" / "textures")
    dir_link(work / "assets" / "minecraft" / "textures", outside)
    (outside / "block").mkdir()
    victim = outside / "block" / "stone.png"
    victim.write_bytes(b"stone-1")

    code, _, err = _run(capsys, "clean", "--force")

    assert code == EXIT_CORRUPT
    assert "经链接指向工作区之外" in err
    assert victim.read_bytes() == b"stone-1"


def test_marker_junction_blocks_checkout_and_clean(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _, _ = _run(capsys, "cfg", str(repo))
    assert code == EXIT_OK
    code, _, _ = _run(capsys, "checkout", "1.20.1")
    assert code == EXIT_OK

    outside = work.parent / "state-outside"
    shutil.move(str(work / workspace.STATE_DIR), str(outside))
    dir_link(work / workspace.STATE_DIR, outside)
    state_before = (outside / workspace.STATE_NAME).read_bytes()

    code, _, err = _run(capsys, "checkout", "1.20.1")
    assert code == EXIT_PARTIAL
    assert ".mcasset/state.json" in err
    assert (outside / workspace.STATE_NAME).read_bytes() == state_before

    code, _, err = _run(capsys, "clean", "--dry-run")
    assert code == EXIT_CORRUPT
    assert ".mcasset/state.json" in err
    assert (outside / workspace.STATE_NAME).read_bytes() == state_before


def test_legacy_sweep_skips_junction(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _, _ = _run(capsys, "cfg", str(repo))
    assert code == EXIT_OK
    code, _, _ = _run(capsys, "checkout", "1.20.1")
    assert code == EXIT_OK
    state_file = work / workspace.STATE_DIR / workspace.STATE_NAME
    payload = json.loads(state_file.read_text(encoding="utf-8"))
    payload.pop("empty_dirs_pruned", None)
    state_file.write_text(json.dumps(payload), encoding="utf-8")

    outside = work.parent / "outside-sweep"
    (outside / "outside-empty").mkdir(parents=True)
    dir_link(work / "assets/minecraft/linked", outside)

    code, _, _ = _run(capsys, "checkout", "1.20.1")

    assert code == EXIT_OK
    assert (outside / "outside-empty").is_dir()
    assert (work / "assets/minecraft/linked").is_dir()
