"""`workspace.py`：状态读写、目录判定与 8 类计划。"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import NamedTuple

import pytest

from mcasset import paths, workspace
from mcasset.errors import EXIT_CORRUPT, EXIT_PARTIAL, EXIT_SCHEMA_TOO_NEW, McassetError

REPO = "D:/Games/.minecraft"
PATH = "assets/minecraft/textures/block/stone.png"


class Target(NamedTuple):
    hash: str
    size: int
    source: str = "jar"


def _digest(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


def _put(root: Path, data: bytes, path: str = PATH) -> workspace.Record:
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    info = target.stat()
    return workspace.Record(_digest(data), info.st_size, info.st_mtime_ns)


def _state(records: dict[str, workspace.Record], repo: str = REPO) -> workspace.State:
    return workspace.State(
        repo=repo, version="1.20.1", index="5", checked_out_at="t", files=records
    )


# --- 目录判定 -----------------------------------------------------------------


def test_dir_status_empty_is_full(tmp_path: Path) -> None:
    assert (
        workspace.classify(str(tmp_path), REPO, workspace.load_state(str(tmp_path)))
        is workspace.DirStatus.FULL
    )


def test_dir_status_foreign_content(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("x", encoding="utf-8")
    assert (
        workspace.classify(str(tmp_path), REPO, workspace.load_state(str(tmp_path)))
        is workspace.DirStatus.FOREIGN
    )


def test_dir_status_marker_without_state_is_full(tmp_path: Path) -> None:
    (tmp_path / ".mcasset").mkdir()
    (tmp_path / "assets").mkdir()
    assert (
        workspace.classify(str(tmp_path), REPO, workspace.load_state(str(tmp_path)))
        is workspace.DirStatus.FULL
    )


def test_dir_status_incremental(tmp_path: Path) -> None:
    workspace.save_state(str(tmp_path), _state({}))
    assert (
        workspace.classify(str(tmp_path), REPO, workspace.load_state(str(tmp_path)))
        is workspace.DirStatus.INCREMENTAL
    )


def test_dir_status_repo_mismatch_is_case_insensitive(
    tmp_path: Path, case_insensitive_fs: bool
) -> None:
    if not case_insensitive_fs:
        pytest.skip("当前文件系统区分大小写")
    workspace.save_state(str(tmp_path), _state({}, repo="d:/games/.Minecraft"))
    assert (
        workspace.classify(str(tmp_path), REPO, workspace.load_state(str(tmp_path)))
        is workspace.DirStatus.INCREMENTAL
    )


def test_dir_status_repo_mismatch_folds_case_with_helper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(paths, "CASE_INSENSITIVE", True)
    workspace.save_state(str(tmp_path), _state({}, repo="d:/games/.Minecraft"))
    assert (
        workspace.classify(str(tmp_path), REPO, workspace.load_state(str(tmp_path)))
        is workspace.DirStatus.INCREMENTAL
    )


def test_dir_status_other_repo(tmp_path: Path) -> None:
    workspace.save_state(str(tmp_path), _state({}, repo="D:/Other/.minecraft"))
    assert (
        workspace.classify(str(tmp_path), REPO, workspace.load_state(str(tmp_path)))
        is workspace.DirStatus.REPO_MISMATCH
    )


def test_content_count_ignores_marker(tmp_path: Path) -> None:
    (tmp_path / ".mcasset").mkdir()
    (tmp_path / "a").mkdir()
    assert workspace.content_count(str(tmp_path)) == 1


# --- 状态读写 -----------------------------------------------------------------


def test_load_state_missing_returns_none(tmp_path: Path) -> None:
    assert workspace.load_state(str(tmp_path)) is None


def test_state_roundtrip(tmp_path: Path) -> None:
    record = _put(tmp_path, b"stone")
    workspace.save_state(str(tmp_path), _state({PATH: record}))

    loaded = workspace.load_state(str(tmp_path))

    assert loaded is not None
    assert loaded.files[PATH] == record


def test_scope_spec_normalizes_sorts_and_keeps_case() -> None:
    scope = workspace.ScopeSpec(("textures", "sounds", "textures", "Textures"), ("b", "a", "b"))

    assert scope.only == ("Textures", "sounds", "textures")
    assert scope.exclude == ("a", "b")


def test_scope_spec_lists_are_independent() -> None:
    scope = workspace.ScopeSpec(("textures",), ("textures",))

    assert scope.only == ("textures",)
    assert scope.exclude == ("textures",)


def test_state_scope_roundtrip(tmp_path: Path) -> None:
    state = _state({})
    state.scope = workspace.ScopeSpec(("textures", "sounds"), ("textures/block",))
    workspace.save_state(str(tmp_path), state)

    loaded = workspace.load_state(str(tmp_path))

    assert loaded is not None
    assert loaded.scope == workspace.ScopeSpec(("sounds", "textures"), ("textures/block",))
    payload = json.loads(Path(workspace.state_path(str(tmp_path))).read_text(encoding="utf-8"))
    assert payload["scope"] == {"only": ["sounds", "textures"], "exclude": ["textures/block"]}


def test_state_scope_full_checkout_writes_empty_arrays(tmp_path: Path) -> None:
    state = _state({})
    state.scope = workspace.ScopeSpec()
    workspace.save_state(str(tmp_path), state)

    payload = json.loads(Path(workspace.state_path(str(tmp_path))).read_text(encoding="utf-8"))

    assert payload["scope"] == {"only": [], "exclude": []}


def test_state_without_scope_omits_field(tmp_path: Path) -> None:
    workspace.save_state(str(tmp_path), _state({}))

    payload = json.loads(Path(workspace.state_path(str(tmp_path))).read_text(encoding="utf-8"))
    loaded = workspace.load_state(str(tmp_path))

    assert "scope" not in payload
    assert loaded is not None
    assert loaded.scope is None


def test_load_state_normalizes_unordered_scope(tmp_path: Path) -> None:
    path = Path(workspace.state_path(str(tmp_path)))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "schema": 1,
                "repo": REPO,
                "version": "1.20.1",
                "index": "5",
                "checked_out_at": "t",
                "scope": {"only": ["textures", "sounds", "textures"], "exclude": []},
                "files": {},
            }
        ),
        encoding="utf-8",
    )

    loaded = workspace.load_state(str(tmp_path))

    assert loaded is not None
    assert loaded.scope == workspace.ScopeSpec(("sounds", "textures"))


@pytest.mark.parametrize(
    "scope",
    [
        "textures",
        None,
        [],
        {},
        {"only": ["textures"]},
        {"exclude": []},
        {"only": "textures", "exclude": []},
        {"only": [], "exclude": "sounds"},
        {"only": [1], "exclude": []},
        {"only": [""], "exclude": []},
        {"only": [], "exclude": ["sounds", None]},
    ],
)
def test_load_state_rejects_invalid_scope(tmp_path: Path, scope: object) -> None:
    path = Path(workspace.state_path(str(tmp_path)))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "schema": 1,
                "repo": REPO,
                "version": "1.20.1",
                "index": "5",
                "checked_out_at": "t",
                "scope": scope,
                "files": {},
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(McassetError) as excinfo:
        workspace.load_state(str(tmp_path))

    assert excinfo.value.exit_code == EXIT_CORRUPT
    assert "scope" in excinfo.value.message


def test_load_state_ignores_unknown_scope_keys(tmp_path: Path) -> None:
    path = Path(workspace.state_path(str(tmp_path)))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "schema": 1,
                "repo": REPO,
                "version": "1.20.1",
                "index": "5",
                "checked_out_at": "t",
                "scope": {"only": ["textures"], "exclude": [], "future": 1},
                "files": {},
            }
        ),
        encoding="utf-8",
    )

    loaded = workspace.load_state(str(tmp_path))

    assert loaded is not None
    assert loaded.scope == workspace.ScopeSpec(("textures",))


def test_load_state_accepts_legacy_string(tmp_path: Path) -> None:
    path = workspace.state_path(str(tmp_path))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(
        json.dumps(
            {
                "schema": 1,
                "repo": REPO,
                "version": "1.20.1",
                "index": "5",
                "checked_out_at": "t",
                "files": {PATH: _digest(b"x")},
            }
        ),
        encoding="utf-8",
    )

    loaded = workspace.load_state(str(tmp_path))

    assert loaded is not None
    assert loaded.files[PATH] == workspace.Record(_digest(b"x"))
    assert loaded.empty_dirs_pruned is False


def test_state_empty_dirs_pruned_roundtrip(tmp_path: Path) -> None:
    state = _state({})
    state.empty_dirs_pruned = True
    workspace.save_state(str(tmp_path), state)

    loaded = workspace.load_state(str(tmp_path))

    assert loaded is not None
    assert loaded.empty_dirs_pruned is True
    payload = json.loads(Path(workspace.state_path(str(tmp_path))).read_text(encoding="utf-8"))
    assert payload["empty_dirs_pruned"] is True


def test_load_state_rejects_non_bool_empty_dirs_pruned(tmp_path: Path) -> None:
    path = Path(workspace.state_path(str(tmp_path)))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "schema": 1,
                "repo": REPO,
                "version": "1.20.1",
                "index": "5",
                "checked_out_at": "t",
                "empty_dirs_pruned": 1,
                "files": {},
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(McassetError) as excinfo:
        workspace.load_state(str(tmp_path))

    assert excinfo.value.exit_code == EXIT_CORRUPT
    assert "empty_dirs_pruned" in excinfo.value.message


def test_load_state_corrupt_exits_11(tmp_path: Path) -> None:
    path = Path(workspace.state_path(str(tmp_path)))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{oops", encoding="utf-8")
    with pytest.raises(McassetError) as excinfo:
        workspace.load_state(str(tmp_path))
    assert excinfo.value.exit_code == EXIT_CORRUPT


def test_load_state_schema_too_new_exits_10(tmp_path: Path) -> None:
    path = Path(workspace.state_path(str(tmp_path)))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"schema": 2, "files": {}}), encoding="utf-8")
    with pytest.raises(McassetError) as excinfo:
        workspace.load_state(str(tmp_path))
    assert excinfo.value.exit_code == EXIT_SCHEMA_TOO_NEW


def test_differs_ignores_checked_out_at() -> None:
    record = workspace.Record("h", 1, 2)
    old = _state({PATH: record})
    new = _state({PATH: record})
    new.checked_out_at = "other"
    assert not workspace.differs(old, new)


def test_differs_detects_record_change() -> None:
    old = _state({PATH: workspace.Record("h", 1, 2)})
    new = _state({PATH: workspace.Record("h", 1, 3)})
    assert workspace.differs(old, new)


def test_differs_detects_scope_change() -> None:
    old = _state({})
    old.scope = workspace.ScopeSpec(("textures",))
    new = _state({})
    new.scope = workspace.ScopeSpec(("sounds",))
    assert workspace.differs(old, new)


def test_differs_distinguishes_missing_scope_from_full() -> None:
    old = _state({})
    new = _state({})
    new.scope = workspace.ScopeSpec()
    assert workspace.differs(old, new)
    assert not workspace.differs(new, new)


def test_differs_detects_empty_dirs_pruned_change() -> None:
    old = _state({})
    new = _state({})
    new.empty_dirs_pruned = True
    assert workspace.differs(old, new)


# --- 计划分类 -----------------------------------------------------------------


def test_plan_adds_everything_without_state(tmp_path: Path) -> None:
    result = workspace.plan({PATH: Target("h", 5)}, None, str(tmp_path))
    assert (result.added, result.updated, result.removed, result.skipped) == (1, 0, 0, 0)
    assert result.required_bytes == 5


def test_plan_keeps_unchanged(tmp_path: Path) -> None:
    record = _put(tmp_path, b"stone")
    result = workspace.plan({PATH: Target(record.hash, 5)}, _state({PATH: record}), str(tmp_path))
    assert result.empty
    assert PATH in result.kept


def test_plan_updates_when_hash_differs(tmp_path: Path) -> None:
    record = _put(tmp_path, b"stone")
    result = workspace.plan({PATH: Target("other", 7)}, _state({PATH: record}), str(tmp_path))
    assert (result.updated, result.added) == (1, 0)
    assert result.writes[0].kind == "update"


def test_plan_restores_when_file_missing(tmp_path: Path) -> None:
    record = _put(tmp_path, b"stone")
    (tmp_path / PATH).unlink()
    result = workspace.plan({PATH: Target(record.hash, 5)}, _state({PATH: record}), str(tmp_path))
    assert result.added == 1
    assert result.writes[0].kind == "add"


def test_plan_skips_modified_file(tmp_path: Path) -> None:
    record = _put(tmp_path, b"stone")
    (tmp_path / PATH).write_bytes(b"STONEX")  # 体积变化，绕过 2 秒容差
    result = workspace.plan({PATH: Target("other", 5)}, _state({PATH: record}), str(tmp_path))
    assert result.skipped == 1
    assert result.updated == 0


def test_plan_force_overwrites_modified_file(tmp_path: Path) -> None:
    record = _put(tmp_path, b"stone")
    (tmp_path / PATH).write_bytes(b"STONEX")
    result = workspace.plan(
        {PATH: Target("other", 5)}, _state({PATH: record}), str(tmp_path), force=True
    )
    assert result.updated == 1
    assert result.skipped == 0


def test_plan_skips_modified_file_even_when_hash_matches(tmp_path: Path) -> None:
    record = _put(tmp_path, b"stone")
    (tmp_path / PATH).write_bytes(b"STONEX")
    result = workspace.plan({PATH: Target(record.hash, 5)}, _state({PATH: record}), str(tmp_path))
    assert result.skipped == 1
    assert PATH not in result.kept


def test_plan_removes_absent_target(tmp_path: Path) -> None:
    record = _put(tmp_path, b"stone")
    result = workspace.plan({}, _state({PATH: record}), str(tmp_path))
    assert result.removed == 1


def test_plan_drops_record_for_missing_file(tmp_path: Path) -> None:
    record = _put(tmp_path, b"stone")
    (tmp_path / PATH).unlink()
    result = workspace.plan({}, _state({PATH: record}), str(tmp_path))
    assert result.drops == [PATH]
    assert result.removed == 0


def test_plan_keeps_modified_file_out_of_removal(tmp_path: Path) -> None:
    record = _put(tmp_path, b"stone")
    (tmp_path / PATH).write_bytes(b"STONEX")
    result = workspace.plan({}, _state({PATH: record}), str(tmp_path))
    assert result.skipped == 1
    assert result.removed == 0


def test_plan_force_removes_modified_file(tmp_path: Path) -> None:
    record = _put(tmp_path, b"stone")
    (tmp_path / PATH).write_bytes(b"STONEX")
    result = workspace.plan({}, _state({PATH: record}), str(tmp_path), force=True)
    assert result.removed == 1
    assert result.skipped == 0


def test_plan_refreshes_metadata_on_touch(tmp_path: Path) -> None:
    record = _put(tmp_path, b"stone")
    target = tmp_path / PATH
    os.utime(target, ns=(record.mtime_ns + 5_000_000_000, record.mtime_ns + 5_000_000_000))

    result = workspace.plan({PATH: Target(record.hash, 5)}, _state({PATH: record}), str(tmp_path))

    assert result.empty
    assert result.kept[PATH].mtime_ns == record.mtime_ns + 5_000_000_000


def test_plan_removes_records_missing_from_target(tmp_path: Path) -> None:
    """目标集合就是目录应有的内容：不在其中的记录一律是移除候选。"""
    record = _put(tmp_path, b"stone")
    result = workspace.plan({}, _state({PATH: record}), str(tmp_path))
    assert result.removed == 1
    assert result.drops == []


# --- 状态合并 -----------------------------------------------------------------


def test_next_state_drops_records_outside_target(tmp_path: Path) -> None:
    textures = "assets/minecraft/textures/a.png"
    sounds = "assets/minecraft/sounds/a.ogg"
    old = _state({sounds: workspace.Record("old", 1, 1)}, repo=REPO)
    record = _put(tmp_path, b"stone", textures)
    result = workspace.plan({textures: Target(record.hash, record.size or 0)}, old, str(tmp_path))
    stats = {textures: (record.size or 0, record.mtime_ns or 0)}

    new = workspace.next_state(
        old,
        result,
        stats,
        repo=REPO,
        version="1.21.8",
        index="26",
        checked_out_at="now",
    )

    assert sounds not in new.files
    assert new.files[textures] == workspace.Record(record.hash, record.size, record.mtime_ns)
    assert new.version == "1.21.8"
    assert new.empty_dirs_pruned is True


def test_next_state_keeps_skipped_out_of_target(tmp_path: Path) -> None:
    """范围外被改动过的文件计入跳过，记录必须留下，否则下次会被当成初次写入。"""
    record = _put(tmp_path, b"stone")
    (tmp_path / PATH).write_bytes(b"STONEX")
    old = _state({PATH: record})

    result = workspace.plan({}, old, str(tmp_path))
    assert result.skipped == 1

    new = workspace.next_state(
        old, result, {}, repo=REPO, version="1.20.1", index="5", checked_out_at="now"
    )

    assert new.files[PATH] == record


def test_next_state_keeps_skipped_records(tmp_path: Path) -> None:
    record = _put(tmp_path, b"stone")
    (tmp_path / PATH).write_bytes(b"STONEX")
    old = _state({PATH: record})

    result = workspace.plan({PATH: Target("other", 6)}, old, str(tmp_path))
    assert result.skipped == 1

    new = workspace.next_state(
        old, result, {}, repo=REPO, version="1.21.8", index="26", checked_out_at="now"
    )

    assert new.files[PATH] == record


def test_read_failure_exits_8(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    record = _put(tmp_path, b"stone")
    (tmp_path / PATH).write_bytes(b"STONEX")

    def boom(*args: object, **kwargs: object) -> str:
        raise PermissionError(13, "locked")

    monkeypatch.setattr(paths, "sha1_file", boom)

    with pytest.raises(McassetError) as excinfo:
        workspace.plan({PATH: Target("other", 6)}, _state({PATH: record}), str(tmp_path))

    assert excinfo.value.exit_code == EXIT_PARTIAL
    assert PATH in excinfo.value.message


def test_next_state_records_scope(tmp_path: Path) -> None:
    old = _state({}, repo=REPO)
    result = workspace.plan({}, old, str(tmp_path))
    scope = workspace.ScopeSpec(("textures",), ("textures/block",))

    new = workspace.next_state(
        old,
        result,
        {},
        repo=REPO,
        version="1.20.1",
        index="5",
        checked_out_at="now",
        scope=scope,
    )

    assert new.scope == scope
