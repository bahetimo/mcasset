"""路径与版本号的验收方法：中文与空格路径、路径包含、`--version`。"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from helpers.acceptance_cli import run
from helpers.acceptance_repo import OBJECTS_V1, build_repo
from helpers.repo_factory import RepoFactory
from mcasset import __version__
from mcasset.errors import EXIT_OK, EXIT_PARTIAL

SAMPLE = [
    "assets/minecraft/textures/block/stone.png",
    "assets/minecraft/textures/block/dirt.png",
    "assets/minecraft/textures/item/apple.png",
    "assets/minecraft/sounds/a.ogg",
    "assets/minecraft/lang/en_us.json",
]


def test_chinese_and_space_paths_work(
    tmp_path: Path,
    home: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "中文 目录"
    repo = build_repo(root / "仓库 中文", instance="中文 实例")
    work = root / "工作 区"
    work.mkdir(parents=True)
    monkeypatch.chdir(work)

    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    assert run(capsys, "list", "--all")[0] == EXIT_OK
    assert run(capsys, "checkout", "1.20.1")[0] == EXIT_OK
    for item in SAMPLE:
        expected = OBJECTS_V1[item.removeprefix("assets/")]
        assert (work / item).read_bytes() == expected
    code, out, err = run(capsys, "checkout", "1.20.1", "--only", "textures")
    assert code == EXIT_OK
    assert "\ufffd" not in out + err


def test_parent_directory_escapes_are_refused(
    ws: Path, home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    for entry in (
        "assets/minecraft/../../../evil.png",
        "assets/minecraft/../../evil.png",
    ):
        repo = tmp_path / f"repo-{entry.count('..')}"
        RepoFactory(repo).add_index("5", {}).add_instance(
            "Vanilla",
            client_version="1.20.1",
            index="5",
            jar_files={entry: b"evil"},
        ).build()
        assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
        code, out, err = run(capsys, "checkout", "1.20.1")
        assert code == EXIT_PARTIAL
        assert "路径" in out + err
        assert not list(tmp_path.rglob("evil.png"))


def test_version_is_visible(ws: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out, err = run(capsys, "--version")
    assert code == EXIT_OK
    assert out.strip() == f"mcasset {__version__}"
    assert err == ""
