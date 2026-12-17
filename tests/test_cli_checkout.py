"""`checkout` 端到端行为：全量、增量、保护、接管与各类退出码。"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from helpers.repo_factory import RepoFactory
from mcasset import cli, paths, walk, workspace
from mcasset import repo as repo_mod
from mcasset.errors import (
    EXIT_DIR_CONFLICT,
    EXIT_INSTANCE_REQUIRED,
    EXIT_NO_SPACE,
    EXIT_OK,
    EXIT_USAGE,
    EXIT_VERSION_NOT_FOUND,
)

JAR_V1 = {
    "assets/minecraft/textures/block/stone.png": b"stone-1",
    "assets/minecraft/sounds/a.ogg": b"sound-a",
    "assets/minecraft/lang/en_us.json": b'{"a":1}',
}
JAR_V2 = {
    "assets/minecraft/textures/block/stone.png": b"stone-2",
    "assets/minecraft/textures/item/stick.png": b"stick",
    "assets/minecraft/lang/en_us.json": b'{"a":1}',
}


def _build_repo(tmp_path: Path) -> Path:
    return (
        RepoFactory(tmp_path / "repo")
        .add_index("5", {"minecraft/sounds/b.ogg": b"object-b"})
        .add_index("26", {})
        .add_instance("Vanilla", client_version="1.20.1", index="5", jar_files=JAR_V1)
        .add_instance("Modern", client_version="1.21.8", index="26", jar_files=JAR_V2)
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
def workspace_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    target = tmp_path / "ws"
    target.mkdir()
    monkeypatch.chdir(target)
    return target


# --- 全量与增量 ---------------------------------------------------------------


def test_first_checkout_writes_everything(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(capsys, "cfg", str(repo))[0] == EXIT_OK

    code, out, _ = _run(capsys, "checkout", "1.20.1")

    assert code == EXIT_OK
    assert "正在生成清单" in out
    assert "已检出 4 个文件" in out
    assert (workspace_dir / "assets/minecraft/textures/block/stone.png").read_bytes() == b"stone-1"
    assert (workspace_dir / "assets/minecraft/sounds/b.ogg").read_bytes() == b"object-b"
    state = workspace.load_state(str(workspace_dir))
    assert state is not None
    assert len(state.files) == 4
    assert state.version == "1.20.1"


def test_second_checkout_is_idempotent(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1")
    before = os.stat(workspace.state_path(str(workspace_dir)))

    code, out, _ = _run(capsys, "checkout", "1.20.1")

    assert code == EXIT_OK
    assert "复用清单" in out
    assert "新增 0 个，更新 0 个，移除 0 个，跳过 0 个" in out
    assert "没有需要处理的文件。" in out
    after = os.stat(workspace.state_path(str(workspace_dir)))
    assert (before.st_mtime_ns, before.st_size) == (after.st_mtime_ns, after.st_size)


def test_incremental_switch_counts_and_content(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1")

    code, out, _ = _run(capsys, "checkout", "1.21.8")

    assert code == EXIT_OK
    assert "当前版本：1.20.1 → 1.21.8" in out
    assert "新增 1 个，更新 1 个，移除 2 个，跳过 0 个" in out
    assert not (workspace_dir / "assets/minecraft/sounds/a.ogg").exists()
    assert not (workspace_dir / "assets/minecraft/sounds/b.ogg").exists()
    assert (workspace_dir / "assets/minecraft/textures/item/stick.png").read_bytes() == b"stick"
    assert (workspace_dir / "assets/minecraft/textures/block/stone.png").read_bytes() == b"stone-2"


def test_incremental_matches_fresh_checkout(
    repo: Path, workspace_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1")
    _run(capsys, "checkout", "1.21.8")

    fresh = tmp_path / "fresh"
    fresh.mkdir()
    os.chdir(fresh)
    _run(capsys, "checkout", "1.21.8")

    def snapshot(root: Path) -> dict[str, str]:
        return {
            path: paths.sha1_file(root / path)
            for path in workspace.load_state(str(root)).files  # type: ignore[union-attr]
        }

    assert snapshot(workspace_dir) == snapshot(fresh)


# --- 用户改动保护 -------------------------------------------------------------


def test_modified_files_are_skipped_then_forced(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1")
    edited = workspace_dir / "assets/minecraft/textures/block/stone.png"
    edited.write_bytes(b"my-edit-longer")

    code, out, err = _run(capsys, "checkout", "1.21.8")

    assert code == EXIT_OK
    assert "跳过 1 个" in out
    assert "1 个文件已被修改，未覆盖" in err
    assert edited.read_bytes() == b"my-edit-longer"

    code, out, _ = _run(capsys, "checkout", "1.21.8", "--force")

    assert code == EXIT_OK
    assert "跳过 0 个" in out
    assert edited.read_bytes() == b"stone-2"


def test_modified_file_is_not_deleted(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1")
    edited = workspace_dir / "assets/minecraft/sounds/a.ogg"
    edited.write_bytes(b"my-edit-longer")

    code, _, err = _run(capsys, "checkout", "1.21.8")

    assert code == EXIT_OK
    assert "未删除" in err
    assert edited.exists()


# --- 目录状态 -----------------------------------------------------------------


def test_non_empty_directory_exits_7(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    (workspace_dir / "notes.txt").write_text("x", encoding="utf-8")

    code, _, err = _run(capsys, "checkout", "1.20.1")

    assert code == EXIT_DIR_CONFLICT
    assert "错误：" in err
    assert not (workspace_dir / "assets").exists()


def test_dir_conflict_precedes_manifest_build(
    repo: Path, workspace_dir: Path, home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """目录冲突判在清单生成之前：清单要读整份 jar，先判目录可省掉白算。"""
    _run(capsys, "cfg", str(repo))
    (workspace_dir / "notes.txt").write_text("x", encoding="utf-8")

    code, _, _ = _run(capsys, "checkout", "1.20.1")

    assert code == EXIT_DIR_CONFLICT
    assert not (home / "manifests").exists()


def test_adopt_keeps_foreign_files(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    keep = workspace_dir / "notes.txt"
    keep.write_text("x", encoding="utf-8")

    code, _, _ = _run(capsys, "checkout", "1.20.1", "--adopt")

    assert code == EXIT_OK
    assert keep.exists()
    assert (workspace_dir / "assets/minecraft/textures/block/stone.png").exists()


def test_adopt_overwrites_same_path(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    target = workspace_dir / "assets/minecraft/textures/block/stone.png"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"old")

    code, out, _ = _run(capsys, "checkout", "1.20.1", "--adopt")

    assert code == EXIT_OK
    assert target.read_bytes() == b"stone-1"
    assert "接管目录，1 个既有文件" in out


def test_interrupted_first_checkout_reruns(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    (workspace_dir / ".mcasset").mkdir()
    partial = workspace_dir / "assets/minecraft/textures/block/stone.png"
    partial.parent.mkdir(parents=True)
    partial.write_bytes(b"half")

    code, out, _ = _run(capsys, "checkout", "1.20.1")

    assert code == EXIT_OK
    assert "已检出 4 个文件" in out
    assert partial.read_bytes() == b"stone-1"


def test_state_from_other_repo_exits_7(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    workspace.save_state(
        str(workspace_dir),
        workspace.State(repo="D:/Other/.minecraft", version="1.0", index="1", checked_out_at="t"),
    )

    code, _, err = _run(capsys, "checkout", "1.20.1")

    assert code == EXIT_DIR_CONFLICT
    assert "另一个仓库" in err


# --- 范围限定 -----------------------------------------------------------------


def test_only_textures_limits_target(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))

    code, out, _ = _run(capsys, "checkout", "1.20.1", "--only", "textures")

    assert code == EXIT_OK
    assert "已检出 1 个文件" in out
    assert (workspace_dir / "assets/minecraft/textures/block/stone.png").exists()
    assert not (workspace_dir / "assets/minecraft/sounds/a.ogg").exists()
    state = workspace.load_state(str(workspace_dir))
    assert state is not None and list(state.files) == ["assets/minecraft/textures/block/stone.png"]


def test_scoped_switch_removes_out_of_scope_files(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1")

    code, _, _ = _run(capsys, "checkout", "1.21.8", "--only", "textures")

    assert code == EXIT_OK
    assert (workspace_dir / "assets/minecraft/textures/item/stick.png").exists()
    assert not (workspace_dir / "assets/minecraft/sounds/a.ogg").exists()
    assert not (workspace_dir / "assets/minecraft/sounds/b.ogg").exists()
    state = workspace.load_state(str(workspace_dir))
    assert state is not None
    assert set(state.files) == {
        "assets/minecraft/textures/block/stone.png",
        "assets/minecraft/textures/item/stick.png",
    }


def test_scoped_checkout_prunes_same_version(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1")

    code, out, _ = _run(capsys, "checkout", "1.20.1", "--only", "textures")

    assert code == EXIT_OK
    assert "新增 0 个，更新 0 个，移除 3 个，跳过 0 个" in out
    state = workspace.load_state(str(workspace_dir))
    assert state is not None
    assert list(state.files) == ["assets/minecraft/textures/block/stone.png"]


def test_scoped_checkout_keeps_modified_out_of_scope(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1")
    edited = workspace_dir / "assets/minecraft/sounds/a.ogg"
    edited.write_bytes(b"my-edit-longer")

    code, out, err = _run(capsys, "checkout", "1.20.1", "--only", "textures")

    assert code == EXIT_OK
    assert "移除 2 个，跳过 1 个" in out
    assert "未删除" in err
    assert edited.read_bytes() == b"my-edit-longer"


def test_scope_note_printed(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))

    _, out, _ = _run(capsys, "checkout", "1.20.1", "--only", "textures")
    assert "注意：范围限定生效，工作区只保留 textures 内的文件。" in out

    _, out, _ = _run(capsys, "checkout", "1.20.1", "--exclude", "sounds")
    assert "注意：范围限定生效，工作区已移除 sounds 范围内的文件。" in out

    _, out, _ = _run(
        capsys, "checkout", "1.20.1", "--only", "textures", "--exclude", "textures/block"
    )
    assert (
        "注意：范围限定生效，工作区只保留 textures 内、且不在 textures/block 范围内的文件。" in out
    )


def test_no_scope_note_without_scope(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))

    _, out, _ = _run(capsys, "checkout", "1.20.1")

    assert "范围限定生效" not in out


def test_unknown_scope_warns(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))

    code, _, err = _run(capsys, "checkout", "1.20.1", "--only", "texture")

    assert code == EXIT_OK
    assert "未匹配任何文件" in err


def test_empty_scope_is_usage_error(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))

    code, _, err = _run(capsys, "checkout", "1.20.1", "--only", "")

    assert code == EXIT_USAGE
    assert "取值为空" in err


# --- 解析与退出码 -------------------------------------------------------------


def test_unknown_version_exits_4(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))

    code, _, err = _run(capsys, "checkout", "9.9.9")

    assert code == EXIT_VERSION_NOT_FOUND
    assert "未找到" in err
    assert "1.20.1" in err


def test_ambiguous_prefix_exits_4(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))

    code, _, err = _run(capsys, "checkout", "1.2")

    assert code == EXIT_VERSION_NOT_FOUND
    assert "候选" in err


def test_index_id_resolves_version(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))

    code, out, _ = _run(capsys, "checkout", "26")

    assert code == EXIT_OK
    assert "已检出 3 个文件" in out


def test_inconsistent_version_requires_instance(
    tmp_path: Path, home: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = (
        RepoFactory(tmp_path / "repo")
        .add_index("5")
        .add_instance(
            "A", client_version="1.20.1", index="5", jar_files={"assets/minecraft/a.png": b"1"}
        )
        .add_instance(
            "B", client_version="1.20.1", index="5", jar_files={"assets/minecraft/a.png": b"2222"}
        )
        .build()
    )
    _run(capsys, "cfg", str(repo))

    code, _, err = _run(capsys, "checkout", "1.20.1")

    assert code == EXIT_INSTANCE_REQUIRED
    assert "--instance" in err


def test_unknown_instance_exits_9(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))

    code, _, err = _run(capsys, "checkout", "1.20.1", "--instance", "Nope")

    assert code == EXIT_INSTANCE_REQUIRED
    assert "没有名为 Nope 的实例" in err


def test_named_instance_is_read_instead_of_default(
    tmp_path: Path, home: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """指定非默认实例时，读的是该实例自己的 jar 与版本 json。"""
    repo = (
        RepoFactory(tmp_path / "repo")
        .add_index("5", {"minecraft/sounds/b.ogg": b"object-b"})
        .add_instance("Copy", client_version="1.20.1", index="5", jar_files=JAR_V1)
        .add_instance("Vanilla", client_version="1.20.1", index="5", jar_files=JAR_V1)
        .build()
    )
    _run(capsys, "cfg", str(repo))

    code, out, _ = _run(capsys, "checkout", "1.20.1", "--instance", "Vanilla")

    assert code == EXIT_OK
    assert "已检出 4 个文件" in out
    state = workspace.load_state(str(workspace_dir))
    assert state is not None
    assert state.version == "1.20.1"
    assert state.index == "5"


def test_checkout_follows_scanned_jar_path(
    tmp_path: Path, home: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """索引从扫描记录的 `jar_path` 指向的版本 json 解析，而不是按实例名重拼。"""
    repo = (
        RepoFactory(tmp_path / "repo")
        .add_index("5", {"minecraft/sounds/b.ogg": b"object-b"})
        .add_index("26", {})
        .add_instance("A", client_version="1.20.1", index="5", jar_files=JAR_V1)
        .add_instance("B", client_version="1.21.8", index="26", jar_files=JAR_V2)
        .build()
    )
    _run(capsys, "cfg", str(repo))
    scan_file = home / "repo-scan.json"
    data = json.loads(scan_file.read_text(encoding="utf-8"))
    data["versions"]["1.20.1"]["jar_path"] = "versions/B/B.jar"
    scan_file.write_text(json.dumps(data), encoding="utf-8")

    code, _, err = _run(capsys, "checkout", "1.20.1")

    assert code == EXIT_OK
    assert "扫描为 5，当前为 26" in err
    assert (workspace_dir / "assets/minecraft/textures/item/stick.png").exists()
    assert not (workspace_dir / "assets/minecraft/sounds/a.ogg").exists()


def test_missing_manifest_flag_triggers_rebuild(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1")

    code, out, _ = _run(capsys, "checkout", "1.20.1", "--rebuild")

    assert code == EXIT_OK
    assert "清单已过期，正在重建" in out


def test_stale_manifest_detected(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1")
    jar = repo / "versions" / "Vanilla" / "Vanilla.jar"
    os.utime(jar, ns=(jar.stat().st_mtime_ns + 10_000_000_000,) * 2)

    code, out, _ = _run(capsys, "checkout", "1.20.1")

    assert code == EXIT_OK
    assert "清单已过期，正在重建" in out


# --- 空间与预演 ---------------------------------------------------------------


def test_no_space_exits_6_without_writing(
    repo: Path,
    workspace_dir: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _run(capsys, "cfg", str(repo))
    monkeypatch.setattr(paths, "free_bytes", lambda _path: 1)

    code, _, err = _run(capsys, "checkout", "1.20.1")

    assert code == EXIT_NO_SPACE
    assert "剩余空间不足" in err
    assert not (workspace_dir / ".mcasset").exists()
    assert not (workspace_dir / "assets").exists()


def test_dry_run_writes_nothing(
    repo: Path, workspace_dir: Path, home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))

    code, out, _ = _run(capsys, "checkout", "1.20.1", "--dry-run")

    assert code == EXIT_OK
    assert "已检出 4 个文件" in out
    assert "（预演，未写入任何文件）" in out
    assert not (workspace_dir / ".mcasset").exists()
    assert not (workspace_dir / "assets").exists()
    assert not (home / "manifests").exists()


# --- 参数与提示 ---------------------------------------------------------------


def test_unknown_flag_exits_1(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))

    with pytest.raises(SystemExit) as excinfo:
        _run(capsys, "checkout", "--not-a-flag")

    assert excinfo.value.code == EXIT_USAGE
    assert "错误：" in capsys.readouterr().err


def test_missing_version_argument_exits_1(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))

    with pytest.raises(SystemExit) as excinfo:
        _run(capsys, "checkout")

    assert excinfo.value.code == EXIT_USAGE
    assert "错误：" in capsys.readouterr().err


def test_shared_index_note(
    tmp_path: Path, home: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = (
        RepoFactory(tmp_path / "repo")
        .add_index("5")
        .add_instance(
            "A", client_version="1.20.1", index="5", jar_files={"assets/minecraft/a.png": b"1"}
        )
        .add_instance(
            "B", client_version="1.20.2", index="5", jar_files={"assets/minecraft/a.png": b"1"}
        )
        .build()
    )
    _run(capsys, "cfg", str(repo))

    _, out, _ = _run(capsys, "checkout", "1.20.1")

    assert "注意：1.20.1 与 1.20.2 使用同一资源索引（5）" in out


def test_index_drift_warns(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    scan_path = Path(repo_mod.scan_file())
    payload = json.loads(scan_path.read_text(encoding="utf-8"))
    payload["versions"]["1.20.1"]["index"] = None
    payload["versions"]["1.20.1"]["index_error"] = ["5.json"]
    scan_path.write_text(json.dumps(payload), encoding="utf-8")

    code, _, err = _run(capsys, "checkout", "1.20.1")

    assert code == EXIT_OK
    assert "缺少资源索引" in err
    assert "当前解析结果（5）" in err


def test_skip_protection_survives_rerun(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1")
    edited = workspace_dir / "assets/minecraft/textures/block/stone.png"
    edited.write_bytes(b"my-edit-longer")

    first = _run(capsys, "checkout", "1.21.8")[1]
    second = _run(capsys, "checkout", "1.21.8")[1]

    assert "跳过 1 个" in first
    assert "跳过 1 个" in second
    assert "新增 0 个" in second
    assert edited.read_bytes() == b"my-edit-longer"


def test_repeated_scope_flags(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """重复给出的范围等价于逗号列表，且不受 shell 分词影响。"""
    _run(capsys, "cfg", str(repo))

    code, out, _ = _run(capsys, "checkout", "1.20.1", "--only", "textures", "--only", "lang")

    assert code == EXIT_OK
    assert "已检出 2 个文件" in out
    assert "工作区只保留 textures、lang 内的文件" in out


def test_fullwidth_comma_is_usage_error(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """全角逗号不会被切分，静默成空范围比报错更危险，这里直接拒绝。"""
    _run(capsys, "cfg", str(repo))

    code, _, err = _run(capsys, "checkout", "1.20.1", "--only", "textures，lang")

    assert code == EXIT_USAGE
    assert "全角逗号" in err
    assert not (workspace_dir / "assets").exists()


def test_extra_positional_gives_hint(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))

    with pytest.raises(SystemExit) as excinfo:
        _run(capsys, "checkout", "1.20.1", "--only", "textures", "lang")

    assert excinfo.value.code == EXIT_USAGE
    err = capsys.readouterr().err
    assert "逗号后不要留空格" in err


# --- 空目录清理与遗留扫描 -----------------------------------------------------


def _strip_pruned_flag(workspace_dir: Path) -> None:
    state_file = Path(workspace.state_path(str(workspace_dir)))
    payload = json.loads(state_file.read_text(encoding="utf-8"))
    payload.pop("empty_dirs_pruned", None)
    state_file.write_text(json.dumps(payload), encoding="utf-8")


def test_scoped_checkout_removes_empty_directories(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1")

    code, _, _ = _run(capsys, "checkout", "1.20.1", "--only", "textures")

    assert code == EXIT_OK
    assert (workspace_dir / "assets/minecraft/textures").is_dir()
    assert not (workspace_dir / "assets/minecraft/sounds").exists()
    assert not (workspace_dir / "assets/minecraft/lang").exists()


def test_scoped_checkout_keeps_directory_with_modified_file(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1")
    edited = workspace_dir / "assets/minecraft/sounds/a.ogg"
    edited.write_bytes(b"my-edit-longer")

    code, out, _ = _run(capsys, "checkout", "1.20.1", "--only", "textures")

    assert code == EXIT_OK
    assert "跳过 1 个" in out
    assert edited.exists()
    assert (workspace_dir / "assets/minecraft/sounds").is_dir()
    assert not (workspace_dir / "assets/minecraft/sounds/b.ogg").exists()


def test_empty_directory_kept_by_user_content(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1")
    note = workspace_dir / "assets/minecraft/lang/notes.txt"
    note.write_text("mine", encoding="utf-8")

    code, _, _ = _run(capsys, "checkout", "1.20.1", "--only", "textures")

    assert code == EXIT_OK
    assert note.read_text(encoding="utf-8") == "mine"
    assert (workspace_dir / "assets/minecraft/lang").is_dir()


def test_dropped_records_clean_empty_directories(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1")
    (workspace_dir / "assets/minecraft/lang/en_us.json").unlink()

    code, _, _ = _run(capsys, "checkout", "1.20.1", "--only", "textures")

    assert code == EXIT_OK
    assert not (workspace_dir / "assets/minecraft/lang").exists()


def test_force_removes_modified_file_and_empty_directory(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1")
    edited = workspace_dir / "assets/minecraft/sounds/a.ogg"
    edited.write_bytes(b"my-edit-longer")
    _run(capsys, "checkout", "1.20.1", "--only", "textures")

    code, _, _ = _run(capsys, "checkout", "1.20.1", "--only", "textures", "--force")

    assert code == EXIT_OK
    assert not edited.exists()
    assert not (workspace_dir / "assets/minecraft/sounds").exists()


def test_empty_scope_removes_all_resource_directories(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1")

    code, _, _ = _run(capsys, "checkout", "1.20.1", "--only", "missing")

    assert code == EXIT_OK
    assert not (workspace_dir / "assets").exists()
    assert (workspace_dir / ".mcasset").is_dir()
    state = workspace.load_state(str(workspace_dir))
    assert state is not None and state.files == {}


def test_dry_run_does_not_touch_directories_or_state(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1")
    state_file = Path(workspace.state_path(str(workspace_dir)))
    before = state_file.stat().st_mtime_ns

    code, _, _ = _run(capsys, "checkout", "1.21.8", "--only", "textures", "--dry-run")

    assert code == EXIT_OK
    assert (workspace_dir / "assets/minecraft/sounds").is_dir()
    assert state_file.stat().st_mtime_ns == before


def test_legacy_state_sweeps_empty_dirs_once(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1")
    _strip_pruned_flag(workspace_dir)
    orphan = workspace_dir / "assets/minecraft/orphan/empty"
    orphan.mkdir(parents=True)

    code, _, _ = _run(capsys, "checkout", "1.20.1")

    assert code == EXIT_OK
    assert not (workspace_dir / "assets/minecraft/orphan").exists()
    state = workspace.load_state(str(workspace_dir))
    assert state is not None and state.empty_dirs_pruned is True

    fresh_empty = workspace_dir / "assets/minecraft/user-empty"
    fresh_empty.mkdir()
    state_file = Path(workspace.state_path(str(workspace_dir)))
    before = state_file.stat().st_mtime_ns
    code, _, _ = _run(capsys, "checkout", "1.20.1")
    assert code == EXIT_OK
    assert fresh_empty.is_dir()
    assert state_file.stat().st_mtime_ns == before


def test_fresh_workspace_marks_pruned_without_scan(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))

    code, _, _ = _run(capsys, "checkout", "1.20.1")

    assert code == EXIT_OK
    state = workspace.load_state(str(workspace_dir))
    assert state is not None and state.empty_dirs_pruned is True


def test_interrupted_checkout_triggers_legacy_sweep(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    (workspace_dir / ".mcasset").mkdir()
    (workspace_dir / "assets/minecraft/orphan").mkdir(parents=True)

    code, _, _ = _run(capsys, "checkout", "1.20.1")

    assert code == EXIT_OK
    assert not (workspace_dir / "assets/minecraft/orphan").exists()


def test_adopt_sweeps_empty_dirs_under_assets(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    (workspace_dir / "notes.txt").write_text("mine", encoding="utf-8")
    (workspace_dir / "assets/minecraft/user-empty").mkdir(parents=True)

    code, _, _ = _run(capsys, "checkout", "1.20.1", "--adopt")

    assert code == EXIT_OK
    assert (workspace_dir / "notes.txt").read_text(encoding="utf-8") == "mine"
    assert not (workspace_dir / "assets/minecraft/user-empty").exists()
    state = workspace.load_state(str(workspace_dir))
    assert state is not None and state.empty_dirs_pruned is True


def test_incremental_checkout_does_not_scan_directories(
    repo: Path,
    workspace_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1")

    def boom(_root: object) -> list[str]:
        raise AssertionError("增量检出不应扫描目录")

    monkeypatch.setattr(walk, "iter_dirs", boom)

    code, _, _ = _run(capsys, "checkout", "1.20.1", "--only", "textures")

    assert code == EXIT_OK
    assert not (workspace_dir / "assets/minecraft/sounds").exists()


# --- 检出范围记录 -------------------------------------------------------------


def _scope(workspace_dir: Path) -> object:
    payload = json.loads(Path(workspace.state_path(str(workspace_dir))).read_text(encoding="utf-8"))
    return payload["scope"]


def test_checkout_records_full_scope(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))

    code, _, _ = _run(capsys, "checkout", "1.20.1")

    assert code == EXIT_OK
    assert _scope(workspace_dir) == {"only": [], "exclude": []}


def test_checkout_records_normalized_sorted_scope(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))

    _run(capsys, "checkout", "1.20.1", "--only", "textures,sounds", "--exclude", "textures/block")
    assert _scope(workspace_dir) == {"only": ["sounds", "textures"], "exclude": ["textures/block"]}

    _run(capsys, "checkout", "1.20.1", "--only", "assets/minecraft/sounds/,textures")
    assert _scope(workspace_dir) == {"only": ["sounds", "textures"], "exclude": []}


def test_checkout_records_exclude_only_and_zero_match(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))

    _run(capsys, "checkout", "1.20.1", "--exclude", "sounds")
    assert _scope(workspace_dir) == {"only": [], "exclude": ["sounds"]}

    _run(capsys, "checkout", "1.20.1", "--only", "nope")
    assert _scope(workspace_dir) == {"only": ["nope"], "exclude": []}


def test_checkout_records_nested_and_top_level_scope(
    tmp_path: Path, home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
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
                "assets/minecraft/textures/block/a.png": b"a",
                "assets/minecraft/textures/item/b.png": b"b",
            },
        )
        .build()
    )
    work = tmp_path / "top-work"
    work.mkdir()
    monkeypatch.chdir(work)
    _run(capsys, "cfg", str(repo))

    _run(capsys, "checkout", "1.20.1", "--only", "sounds.json")
    assert _scope(work) == {"only": ["sounds.json"], "exclude": []}

    _run(capsys, "checkout", "1.20.1", "--only", "textures/block")
    assert _scope(work) == {"only": ["textures/block"], "exclude": []}


def test_checkout_dry_run_and_failure_keep_scope(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1", "--only", "textures")
    before = Path(workspace.state_path(str(workspace_dir))).read_bytes()

    code, _, _ = _run(capsys, "checkout", "1.21.8", "--only", "lang", "--dry-run")
    assert code == EXIT_OK
    assert Path(workspace.state_path(str(workspace_dir))).read_bytes() == before

    code, _, _ = _run(capsys, "checkout", "9.9.9")
    assert code == EXIT_VERSION_NOT_FOUND
    assert Path(workspace.state_path(str(workspace_dir))).read_bytes() == before


def test_checkout_skip_and_adopt_keep_declared_scope(
    repo: Path,
    workspace_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1")
    modified = workspace_dir / "assets/minecraft/sounds/a.ogg"
    modified.write_bytes(b"modified-sound")

    code, out, _ = _run(capsys, "checkout", "1.20.1", "--only", "textures")
    assert code == EXIT_OK
    assert "跳过 1 个" in out
    assert _scope(workspace_dir) == {"only": ["textures"], "exclude": []}
    state = workspace.load_state(str(workspace_dir))
    assert state is not None
    assert "assets/minecraft/sounds/a.ogg" in state.files

    adopted = workspace_dir.parent / "adopt-ws"
    adopted.mkdir()
    monkeypatch.chdir(adopted)
    existing = adopted / "assets/minecraft/textures/block/stone.png"
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"old")
    code, _out, _ = _run(capsys, "checkout", "1.20.1", "--only", "textures", "--adopt")
    assert code == EXIT_OK
    assert _scope(adopted) == {"only": ["textures"], "exclude": []}


def test_checkout_writes_scope_into_legacy_state(
    repo: Path, workspace_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "cfg", str(repo))
    _run(capsys, "checkout", "1.20.1")
    path = Path(workspace.state_path(str(workspace_dir)))
    data = json.loads(path.read_text(encoding="utf-8"))
    del data["scope"]
    path.write_text(json.dumps(data), encoding="utf-8")

    code, _, _ = _run(capsys, "checkout", "1.20.1", "--only", "textures")

    assert code == EXIT_OK
    assert _scope(workspace_dir) == {"only": ["textures"], "exclude": []}
