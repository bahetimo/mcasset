"""`diff` 的验收方法：工作区分类与只读、子包推断、跨 1.13 提示。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from helpers.acceptance_cli import run
from helpers.repo_factory import RepoFactory
from mcasset import paths
from mcasset.errors import EXIT_OK

STONE = "assets/minecraft/textures/block/stone.png"
APPLE = "assets/minecraft/textures/item/apple.png"
LANG = "assets/minecraft/lang/en_us.json"


def test_workspace_diff_classifies_and_stays_read_only(
    repo: Path, ws: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    assert run(capsys, "checkout", "1.20.1")[0] == EXIT_OK
    state = ws / ".mcasset" / "state.json"
    stamp = state.stat().st_mtime_ns
    (ws / STONE).write_bytes(b"changed")
    (ws / APPLE).unlink()
    extra = "assets/minecraft/textures/block/extra.png"
    (ws / extra).write_bytes(b"extra")

    code, out, _err = run(capsys, "diff", "1.20.1")
    assert code == EXIT_OK
    assert "仅工作区有：1 个" in out
    assert "仅 1.20.1 有：1 个" in out
    assert "同名但内容不同：1 个" in out
    assert APPLE in out and extra in out
    assert state.stat().st_mtime_ns == stamp
    assert (ws / STONE).read_bytes() == b"changed"
    assert (ws / LANG).exists()


def test_workspace_diff_infers_the_subpackage(
    repo: Path, ws: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    assert run(capsys, "checkout", "1.20.1", "--only", "textures/block")[0] == EXIT_OK
    code, out, _err = run(capsys, "diff", "1.20.1")
    assert code == EXIT_OK
    assert "只比较工作区已有范围：textures" in out
    assert "仅 1.20.1 有：1 个" in out
    assert APPLE in out
    assert "assets/minecraft/sounds.json" not in out

    code, out, _err = run(capsys, "diff", "1.20.1", "--only", "textures/block")
    assert code == EXIT_OK
    assert "仅 1.20.1 有：0 个" in out
    assert APPLE not in out


def test_cross_1_13_hint_follows_the_diff(
    ws: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = tmp_path / "legacy"
    (
        RepoFactory(repo)
        .add_index(
            "1",
            {
                "minecraft/textures/blocks/stone.png": b"stone",
                "minecraft/textures/items/stick.png": b"stick",
            },
        )
        .add_index(
            "2",
            {
                "minecraft/textures/block/stone.png": b"stone",
                "minecraft/textures/item/stick.png": b"stick",
            },
        )
        .add_instance("Old", client_version="1.12.2", index="1")
        .add_instance("New", client_version="1.20.1", index="2")
        .build()
    )
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    code, out, _err = run(capsys, "diff", "1.12.2", "1.20.1")
    assert code == EXIT_OK
    blocks = [
        line for line in out.splitlines() if "textures/blocks" in line and "textures/block" in line
    ]
    items = [
        line for line in out.splitlines() if "textures/items" in line and "textures/item" in line
    ]
    assert blocks and items
    assert out.index(blocks[0]) < out.index(items[0])

    only_one_side = tmp_path / "one-side"
    (
        RepoFactory(only_one_side)
        .add_index("31", {"minecraft/textures/blocks/stone.png": b"stone"})
        .add_index("32", {"minecraft/textures/block/stone.png": b"stone"})
        .add_instance("Old", client_version="1.12.2", index="31")
        .add_instance("New", client_version="1.20.1", index="32")
        .build()
    )
    assert run(capsys, "cfg", str(only_one_side))[0] == EXIT_OK
    code, out, _err = run(capsys, "diff", "1.12.2", "1.20.1")
    assert code == EXIT_OK
    assert not [
        line for line in out.splitlines() if "textures/items" in line and "textures/item" in line
    ]


def test_case_only_directory_rename_is_not_a_difference(
    repo: Path,
    ws: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(paths, "CASE_INSENSITIVE", True)
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    assert run(capsys, "checkout", "1.20.1")[0] == EXIT_OK
    state = ws / ".mcasset" / "state.json"
    stamp = state.stat().st_mtime_ns

    textures = ws / "assets" / "minecraft" / "textures"
    staged = textures.with_name("textures-rename")
    os.rename(textures, staged)
    os.rename(staged, textures.with_name("Textures"))

    code, out, _err = run(capsys, "diff", "1.20.1")
    assert code == EXIT_OK
    assert "仅工作区有：0 个" in out
    assert "仅 1.20.1 有：0 个" in out
    assert "同名但内容不同：0 个" in out
    assert STONE not in out

    stone = ws / "assets" / "minecraft" / "Textures" / "block" / "stone.png"
    before = stone.stat().st_mtime_ns
    code, out, _err = run(capsys, "checkout", "1.20.1")
    assert code == EXIT_OK
    assert "新增 0 个，更新 0 个，移除 0 个，跳过 0 个" in out
    assert stone.stat().st_mtime_ns == before
    assert state.stat().st_mtime_ns == stamp
