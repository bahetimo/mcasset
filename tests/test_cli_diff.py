"""`diff` 端到端行为：两版本、工作区、部分检出、范围、1.13 与退出码。"""

from __future__ import annotations

from pathlib import Path

import pytest

from helpers.repo_factory import RepoFactory
from mcasset import cli, workspace
from mcasset.app import steps
from mcasset.errors import EXIT_OK, EXIT_USAGE
from mcasset.repo import VersionRecord

JAR_A = {
    "assets/minecraft/textures/block/stone.png": b"stone-a",
    "assets/minecraft/textures/block/dirt.png": b"dirt-a",
    "assets/minecraft/sounds/a.ogg": b"sound-a",
    "assets/minecraft/lang/en_us.json": b'{"a":1}',
}
JAR_B = {
    "assets/minecraft/textures/block/stone.png": b"stone-b",
    "assets/minecraft/textures/item/stick.png": b"stick-b",
    "assets/minecraft/sounds/a.ogg": b"sound-a",
    "assets/minecraft/lang/en_us.json": b'{"a":1}',
}


def _run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = cli.main(list(argv))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def _build_repo(tmp_path: Path) -> Path:
    return (
        RepoFactory(tmp_path / "repo")
        .add_index("5", {"minecraft/sounds/b.ogg": b"object-b"})
        .add_index("26", {"minecraft/sounds/c.ogg": b"object-c"})
        .add_instance("Vanilla", client_version="1.20.1", index="5", jar_files=JAR_A)
        .add_instance("Modern", client_version="1.21.8", index="26", jar_files=JAR_B)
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


# --- T8 两版本 CLI -------------------------------------------------------------


def test_diff_versions_counts_and_lists(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))

    code, out, err = _run(capsys, "diff", "1.20.1", "1.21.8")

    assert code == EXIT_OK
    assert "比较：1.20.1（索引 5）→ 1.21.8（索引 26）" in out
    assert "仅 1.20.1 有：2 个" in out
    assert "仅 1.21.8 有：2 个" in out
    assert "两侧同名但内容不同：1 个" in out
    assert "两侧相同：2 个" in out
    assert "assets/minecraft/textures/block/dirt.png" in out
    assert "assets/minecraft/sounds/b.ogg" in out
    assert "assets/minecraft/textures/item/stick.png" in out
    assert "assets/minecraft/sounds/c.ogg" in out
    assert "assets/minecraft/textures/block/stone.png" in out
    assert "同一资源索引" not in out
    assert err == ""


def test_diff_versions_same_index_does_not_short_circuit(
    tmp_path: Path, home: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = (
        RepoFactory(tmp_path / "same")
        .add_index("5")
        .add_instance(
            "A",
            client_version="1.20.1",
            index="5",
            jar_files={"assets/minecraft/textures/a.png": b"a"},
        )
        .add_instance(
            "B",
            client_version="1.20.2",
            index="5",
            jar_files={"assets/minecraft/textures/a.png": b"b"},
        )
        .build()
    )
    _run(capsys, "cfg", str(repo))

    code, out, _ = _run(capsys, "diff", "1.20.1", "1.20.2")

    assert code == EXIT_OK
    assert "两侧同名但内容不同：1 个" in out
    assert "注意：两个版本使用同一资源索引（5），索引资源相同；jar 内资源可能不同。" in out
    assert "assets/minecraft/textures/a.png" in out


def test_diff_same_version_rejected(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))

    code, _, err = _run(capsys, "diff", "1.20.1", "1.20.1")

    assert code == EXIT_USAGE
    assert "两个版本相同（1.20.1），没有可比较的差异。" in err
    assert "mcasset diff 1.20.1" in err


def test_diff_instance_switch_combination(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))

    code, _, err = _run(capsys, "diff", "1.20.1", "1.21.8", "--instance", "Vanilla")
    assert code == EXIT_USAGE
    assert "--instance-a / --instance-b" in err

    code, _, err = _run(capsys, "diff", "1.20.1", "--instance-a", "Vanilla")
    assert code == EXIT_USAGE
    assert "只接受 --instance" in err


def test_pick_instance_flag_is_used_in_hint() -> None:
    record = VersionRecord(
        index="5",
        index_error=None,
        instances=["A", "B"],
        consistent=False,
        reason="jar 不同",
        selected="A",
        jar_path="versions/A/A.jar",
        jar_size=0,
    )

    with pytest.raises(Exception) as excinfo:
        steps.pick_instance(None, "1.20.1", record, flag="--instance-a")
    assert "--instance-a" in excinfo.value.hint

    with pytest.raises(Exception) as excinfo:
        steps.pick_instance(None, "1.20.1", record)
    assert "--instance" in excinfo.value.hint


# --- T9 工作区模式 -------------------------------------------------------------


def test_diff_workspace_classification_and_readonly(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1")
    stone = work / "assets/minecraft/textures/block/stone.png"
    stone.write_bytes(b"stone-changed")
    (work / "assets/minecraft/textures/block/dirt.png").unlink()
    (work / "assets/minecraft/textures/block/custom.png").write_bytes(b"custom")
    (work / "assets/minecraft/textures/item/stick.png").parent.mkdir(parents=True)
    (work / "assets/minecraft/textures/item/stick.png").write_bytes(b"manual-stick")

    state_before = Path(workspace.state_path(str(work))).read_bytes()
    stone_before = stone.stat().st_mtime_ns

    code, out, _ = _run(capsys, "diff", "1.21.8")

    assert code == EXIT_OK
    assert "比较：当前工作区（1.20.1，索引 5）→ 1.21.8（索引 26）" in out
    assert "仅工作区有：2 个" in out
    assert "仅 1.21.8 有：1 个" in out
    assert "同名但内容不同：2 个" in out
    assert "工作区与版本相同：2 个" in out
    assert "assets/minecraft/textures/block/custom.png" in out
    assert "assets/minecraft/sounds/b.ogg" in out
    assert "assets/minecraft/sounds/c.ogg" in out
    assert "assets/minecraft/textures/item/stick.png" in out
    assert "assets/minecraft/textures/block/dirt.png" not in out
    assert "工作区侧 1 个文件已改动" in out
    assert "2 个文件没有快照记录，检出时不会被删除；其中 1 个与目标同路径，会被覆盖。" in out
    assert "仅工作区有的文件中，1 个有快照记录且未改动，检出时会移除。" in out
    assert Path(workspace.state_path(str(work))).read_bytes() == state_before
    assert stone.stat().st_mtime_ns == stone_before
    assert stone.read_bytes() == b"stone-changed"


# --- T10 部分检出与子包 --------------------------------------------------------


def test_diff_partial_checkout_uses_subpackages(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1", "--only", "textures,sounds")

    code, out, _ = _run(capsys, "diff", "1.20.1")

    assert code == EXIT_OK
    assert "注意：工作区未显式指定范围，目标侧只比较工作区已有范围：sounds、textures。" in out
    assert "仅 1.20.1 有：0 个" in out
    assert "工作区与版本相同：4 个" in out
    assert "assets/minecraft/lang/en_us.json" not in out


def test_diff_partial_checkout_block_still_whole_textures(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1", "--only", "textures/block")

    code, out, _ = _run(capsys, "diff", "1.20.1")

    assert code == EXIT_OK
    assert "目标侧只比较工作区已有范围：textures。" in out
    assert "工作区与版本相同：2 个" in out

    code, out, _ = _run(capsys, "diff", "1.20.1", "--only", "textures/block")
    assert code == EXIT_OK
    assert "范围限定生效，只比较 textures/block 内的文件。" in out
    assert "目标侧只比较工作区已有范围" not in out


def test_diff_top_level_file_is_kept_exact(
    tmp_path: Path, home: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = (
        RepoFactory(tmp_path / "top")
        .add_index("5")
        .add_instance(
            "Vanilla",
            client_version="1.20.1",
            index="5",
            jar_files={
                "assets/minecraft/sounds.json": b"{}",
                "assets/minecraft/textures/a.png": b"a",
            },
        )
        .build()
    )
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1", "--only", "sounds.json")

    code, out, _ = _run(capsys, "diff", "1.20.1")

    assert code == EXIT_OK
    assert "目标侧只比较工作区已有范围：sounds.json。" in out
    assert "工作区与版本相同：1 个" in out
    assert "assets/minecraft/textures/a.png" not in out


# --- T11 显式范围 --------------------------------------------------------------


def test_diff_explicit_range_and_unmatched_warning(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))

    code, out, err = _run(capsys, "diff", "1.20.1", "1.21.8", "--only", "textures/block")
    assert code == EXIT_OK
    assert "范围限定生效，只比较 textures/block 内的文件。" in out
    assert "仅 1.20.1 有：1 个" in out
    assert "仅 1.21.8 有：0 个" in out
    assert "两侧同名但内容不同：1 个" in out
    assert "assets/minecraft/sounds/a.ogg" not in out

    code, out, err = _run(capsys, "diff", "1.20.1", "1.21.8", "--only", "nope")
    assert code == EXIT_OK
    assert "仅 1.20.1 有：0 个" in out
    assert '警告：范围 "nope" 未匹配任何文件。' in err

    code, out, err = _run(capsys, "diff", "1.20.1", "1.21.8", "--exclude", "sounds")
    assert code == EXIT_OK
    assert "范围限定生效，已排除 sounds 范围内的文件。" in out
    assert "仅 1.20.1 有：1 个" in out
    assert "仅 1.21.8 有：1 个" in out
    assert "assets/minecraft/sounds/a.ogg" not in out


# --- T12 1.13 提示 -------------------------------------------------------------


def test_diff_113_rename_hints(
    tmp_path: Path, home: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = (
        RepoFactory(tmp_path / "oldnew")
        .add_index("1.12")
        .add_index("5")
        .add_instance(
            "Old",
            client_version="1.12.2",
            index="1.12",
            jar_files={
                "assets/minecraft/textures/blocks/stone.png": b"old",
                "assets/minecraft/textures/items/stick.png": b"old",
            },
        )
        .add_instance(
            "New",
            client_version="1.20.1",
            index="5",
            jar_files={
                "assets/minecraft/textures/block/stone.png": b"new",
                "assets/minecraft/textures/item/stick.png": b"new",
            },
        )
        .build()
    )
    _run(capsys, "cfg", str(repo))

    code, out, _ = _run(capsys, "diff", "1.12.2", "1.20.1")

    assert code == EXIT_OK
    assert "textures/blocks（旧）1 条" in out
    assert "textures/block（新）1 条" in out
    assert "textures/items（旧）1 条" in out
    assert "textures/item（新）1 条" in out
    assert out.index("textures/blocks（旧）") < out.index("textures/items（旧）")


# --- T13 截断 ------------------------------------------------------------------


def test_diff_list_truncation(
    tmp_path: Path, home: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    files = {f"assets/minecraft/textures/block/f{index:02d}.png": b"x" for index in range(21)}
    repo = (
        RepoFactory(tmp_path / "many")
        .add_index("5")
        .add_index("26")
        .add_instance("A", client_version="1.20.1", index="5", jar_files=files)
        .add_instance("B", client_version="1.21.8", index="26")
        .build()
    )
    _run(capsys, "cfg", str(repo))

    code, out, _ = _run(capsys, "diff", "1.20.1", "1.21.8")
    assert code == EXIT_OK
    assert "…（共 21 项，用 --all 显示全部）" in out
    assert "assets/minecraft/textures/block/f20.png" not in out

    code, out, _ = _run(capsys, "diff", "1.20.1", "1.21.8", "--all")
    assert code == EXIT_OK
    assert "…（共 21 项，用 --all 显示全部）" not in out
    assert "assets/minecraft/textures/block/f20.png" in out


# --- T14 退出码 ----------------------------------------------------------------


def test_diff_without_config(work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, _, err = _run(capsys, "diff", "1.20.1", "1.21.8")

    assert code == 2
    assert "尚未配置仓库" in err


def test_diff_version_not_found(repo: Path, work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _run(capsys, "cfg", str(repo))

    code, _, err = _run(capsys, "diff", "9.9.9", "1.20.1")

    assert code == 4
    assert '版本 "9.9.9" 未找到' in err


def test_diff_workspace_without_state(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))

    code, _, err = _run(capsys, "diff", "1.20.1")

    assert code == 1
    assert "当前目录不是已检出的工作区，无法比较。" in err


def test_diff_workspace_state_corrupt(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    state = Path(workspace.state_path(str(work)))
    state.parent.mkdir(parents=True)
    state.write_text("{oops", encoding="utf-8")

    code, _, err = _run(capsys, "diff", "1.20.1")

    assert code == 11
    assert "状态文件" in err


def test_diff_workspace_repo_mismatch(
    repo: Path, work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    workspace.save_state(
        str(work),
        workspace.State(
            repo="D:/Other/.minecraft",
            version="1.20.1",
            index="5",
            checked_out_at="t",
            files={},
        ),
    )

    code, _, err = _run(capsys, "diff", "1.20.1")

    assert code == 7
    assert "另一个仓库" in err
