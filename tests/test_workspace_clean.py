"""`workspace.clean` 的判定与执行：路径校验、四类归类、父链与标记处置。"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from helpers.links import dir_link, file_link
from mcasset import paths, workspace
from mcasset.errors import EXIT_CORRUPT, McassetError
from mcasset.workspace.clean import (
    Cleaning,
    check_containment,
    classify,
    execute,
    remove_marker,
)


def _record(path: Path) -> workspace.Record:
    data = path.read_bytes()
    info = path.stat()
    return workspace.Record(hashlib.sha1(data).hexdigest(), info.st_size, info.st_mtime_ns)


def _state(records: dict[str, workspace.Record]) -> workspace.State:
    return workspace.State(
        repo="D:/Games/.minecraft",
        version="1.20.1",
        index="5",
        checked_out_at="2026-12-01T10:00:00+08:00",
        files=records,
    )


def _write(root: Path, relative: str, data: bytes) -> workspace.Record:
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return _record(target)


def test_invalid_paths_rejects_escape_and_absolute() -> None:
    files = {
        "assets/minecraft/textures/block/stone.png": workspace.Record("x"),
        "assets/minecraft/lang/中文 空格.json": workspace.Record("x"),
        "assets/minecraft/../../evil.png": workspace.Record("x"),
        "/abs/evil.png": workspace.Record("x"),
        "C:/abs/evil.png": workspace.Record("x"),
        "C:relative.png": workspace.Record("x"),
        "\\\\server\\share\\evil.png": workspace.Record("x"),
        "assets//stone.png": workspace.Record("x"),
        "assets/./stone.png": workspace.Record("x"),
        "assets/stone.png/..": workspace.Record("x"),
        "assets/\x00stone.png": workspace.Record("x"),
        "": workspace.Record("x"),
    }

    bad = workspace.invalid_paths(files)

    assert bad == sorted(
        [
            "assets/minecraft/../../evil.png",
            "/abs/evil.png",
            "C:/abs/evil.png",
            "C:relative.png",
            "\\\\server\\share\\evil.png",
            "assets//stone.png",
            "assets/./stone.png",
            "assets/stone.png/..",
            "assets/\x00stone.png",
            "",
        ]
    )


def test_classify_splits_four_categories(tmp_path: Path) -> None:
    unchanged = _write(tmp_path, "a.txt", b"a")
    modified = _write(tmp_path, "b.txt", b"b")
    missing = _write(tmp_path, "c.txt", b"c")
    state = _state({"a.txt": unchanged, "b.txt": modified, "c.txt": missing})
    (tmp_path / "b.txt").write_bytes(b"b-changed")
    (tmp_path / "c.txt").unlink()

    result = classify(str(tmp_path), state)

    assert result.deleted == ("a.txt",)
    assert result.skipped == ("b.txt",)
    assert result.missing == ("c.txt",)
    assert result.forced == ()
    assert result.size == 1
    assert result.total == 3
    assert not result.empty


def test_classify_force_turns_modified_into_forced(tmp_path: Path) -> None:
    unchanged = _write(tmp_path, "a.txt", b"a")
    modified = _write(tmp_path, "b.txt", b"b")
    state = _state({"a.txt": unchanged, "b.txt": modified})
    (tmp_path / "b.txt").write_bytes(b"b-changed")

    result = classify(str(tmp_path), state, force=True)

    assert result.deleted == ("a.txt",)
    assert result.forced == ("b.txt",)
    assert result.skipped == ()
    assert result.size == 1 + len(b"b-changed")


def test_classify_directory_is_skipped_even_with_force(tmp_path: Path) -> None:
    record = _write(tmp_path, "d.txt", b"d")
    state = _state({"d.txt": record})
    (tmp_path / "d.txt").unlink()
    (tmp_path / "d.txt").mkdir()
    (tmp_path / "d.txt" / "inner.txt").write_bytes(b"inner")

    default = classify(str(tmp_path), state)
    forced = classify(str(tmp_path), state, force=True)

    assert default.skipped == ("d.txt",)
    assert forced.skipped == ("d.txt",)
    assert forced.forced == ()


def test_classify_empty_state(tmp_path: Path) -> None:
    result = classify(str(tmp_path), _state({}))

    assert result.total == 0
    assert result.empty


def test_execute_removes_files_and_vacated_directories(tmp_path: Path) -> None:
    _write(tmp_path, "assets/minecraft/a.png", b"a")
    other = tmp_path / "assets" / "other"
    other.mkdir(parents=True)
    (other / "user.txt").write_bytes(b"user")
    cleaning = Cleaning(
        root=str(tmp_path),
        deleted=("assets/minecraft/a.png",),
        size=1,
    )

    execute(cleaning)

    assert not (tmp_path / "assets/minecraft").exists()
    assert (other / "user.txt").exists()
    assert (tmp_path / "assets").is_dir()


def test_execute_keeps_directory_with_user_file(tmp_path: Path) -> None:
    record = _write(tmp_path, "assets/minecraft/a.png", b"a")
    (tmp_path / "assets/minecraft/user.txt").write_bytes(b"user")
    cleaning = classify(str(tmp_path), _state({"assets/minecraft/a.png": record}))

    execute(cleaning)

    assert not (tmp_path / "assets/minecraft/a.png").exists()
    assert (tmp_path / "assets/minecraft/user.txt").exists()
    assert (tmp_path / "assets/minecraft").is_dir()


def test_execute_ignores_file_removed_meanwhile(tmp_path: Path) -> None:
    _write(tmp_path, "a.txt", b"a")
    cleaning = Cleaning(root=str(tmp_path), deleted=("a.txt",), size=1)
    (tmp_path / "a.txt").unlink()

    execute(cleaning)


def test_remove_marker_deletes_state_and_empty_dir(tmp_path: Path) -> None:
    (tmp_path / workspace.STATE_DIR).mkdir()
    _write(tmp_path, f"{workspace.STATE_DIR}/{workspace.STATE_NAME}", b"{}")

    outcome = remove_marker(str(tmp_path))

    assert outcome.state_removed
    assert outcome.marker_removed
    assert not (tmp_path / workspace.STATE_DIR).exists()


def test_remove_marker_keeps_non_empty_dir(tmp_path: Path) -> None:
    directory = tmp_path / workspace.STATE_DIR
    directory.mkdir()
    _write(tmp_path, f"{workspace.STATE_DIR}/{workspace.STATE_NAME}", b"{}")
    _write(tmp_path, f"{workspace.STATE_DIR}/extra.txt", b"extra")

    outcome = remove_marker(str(tmp_path))

    assert outcome.state_removed
    assert not outcome.marker_removed
    assert not (directory / workspace.STATE_NAME).exists()
    assert (directory / "extra.txt").exists()


def test_remove_marker_dry_run_touches_nothing(tmp_path: Path) -> None:
    directory = tmp_path / workspace.STATE_DIR
    directory.mkdir()
    record = _write(tmp_path, f"{workspace.STATE_DIR}/{workspace.STATE_NAME}", b"{}")

    outcome = remove_marker(str(tmp_path), dry_run=True)

    assert outcome.state_removed
    assert outcome.marker_removed
    assert (directory / workspace.STATE_NAME).read_bytes() == b"{}"
    assert _record(directory / workspace.STATE_NAME) == record


def test_remove_marker_without_directory(tmp_path: Path) -> None:
    assert remove_marker(str(tmp_path)) is None


def test_check_containment_rejects_marker_junction(tmp_path: Path) -> None:
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    dir_link(root / workspace.STATE_DIR, outside)

    with pytest.raises(McassetError) as excinfo:
        check_containment(Cleaning(root=str(root)))

    assert excinfo.value.exit_code == EXIT_CORRUPT
    assert ".mcasset/state.json" in excinfo.value.message


def test_check_containment_rejects_remove_through_junction(tmp_path: Path) -> None:
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    victim = outside / "victim.txt"
    victim.write_bytes(b"victim")
    dir_link(root / "link", outside)

    with pytest.raises(McassetError) as excinfo:
        check_containment(Cleaning(root=str(root), deleted=("link/victim.txt",), size=1))

    assert excinfo.value.exit_code == EXIT_CORRUPT
    assert victim.read_bytes() == b"victim"


def test_check_containment_allows_removing_file_link(tmp_path: Path) -> None:
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    victim = outside / "victim.txt"
    victim.write_bytes(b"victim")
    file_link(root / "link.txt", victim)

    check_containment(Cleaning(root=str(root), deleted=("link.txt",), size=1))

    assert victim.read_bytes() == b"victim"


def test_execute_reports_delete_progress(tmp_path: Path) -> None:
    _write(tmp_path, "a.txt", b"a")
    _write(tmp_path, "b.txt", b"bb")
    cleaning = Cleaning(root=str(tmp_path), deleted=("a.txt",), forced=("b.txt",), size=3)
    events: list[tuple[str, str, str, str | None, int, int, int, int]] = []

    execute(
        cleaning,
        on_progress=lambda event: events.append(
            (
                event.kind,
                event.label,
                event.action,
                event.path,
                event.done,
                event.total,
                event.bytes_done,
                event.bytes_total,
            )
        ),
    )

    assert events[0] == ("start", "删除文件", "删除", None, 0, 2, 0, 3)
    assert events[1] == ("item", "删除文件", "删除", "a.txt", 1, 2, 1, 3)
    assert events[2] == ("item", "删除文件", "删除", "b.txt", 2, 2, 3, 3)
    assert events[3] == ("finish", "删除文件", "删除", None, 2, 2, 3, 3)
    assert not (tmp_path / "a.txt").exists()


def test_execute_failure_stops_progress(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write(tmp_path, "a.txt", b"a")
    _write(tmp_path, "b.txt", b"bb")
    original = paths.remove

    def fail_on_b(target: str) -> None:
        if str(target).endswith("b.txt"):
            raise OSError("busy")
        original(target)

    monkeypatch.setattr(paths, "remove", fail_on_b)
    cleaning = Cleaning(root=str(tmp_path), deleted=("a.txt", "b.txt"), size=3)
    events: list[tuple[str, str | None]] = []

    with pytest.raises(McassetError):
        execute(cleaning, on_progress=lambda event: events.append((event.kind, event.path)))

    assert events == [("start", None), ("item", "a.txt")]
