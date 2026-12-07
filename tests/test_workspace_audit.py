"""`workspace.audit` 的统计口径：未改动、已修改、缺失与元数据刷新。"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

from mcasset import workspace
from mcasset.workspace.audit import audit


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


def test_audit_counts_modified_and_missing(tmp_path: Path) -> None:
    unchanged = tmp_path / "a.txt"
    unchanged.write_bytes(b"a")
    changed = tmp_path / "b.txt"
    changed.write_bytes(b"b")
    missing = tmp_path / "c.txt"
    missing.write_bytes(b"c")
    state = _state(
        {
            "a.txt": _record(unchanged),
            "b.txt": _record(changed),
            "c.txt": _record(missing),
        }
    )
    changed.write_bytes(b"changed")
    missing.unlink()

    result = audit(state, str(tmp_path))

    assert result.total == 3
    assert result.modified == ("b.txt",)
    assert result.missing == ("c.txt",)


def test_audit_ignores_metadata_only_refresh(tmp_path: Path) -> None:
    target = tmp_path / "a.txt"
    target.write_bytes(b"a")
    record = _record(target)
    moment = record.mtime_ns + 5_000_000_000
    os.utime(target, ns=(moment, moment))

    result = audit(_state({"a.txt": record}), str(tmp_path))

    assert result.total == 1
    assert result.modified == ()
    assert result.missing == ()


def test_audit_sorts_lists(tmp_path: Path) -> None:
    first = tmp_path / "a.txt"
    first.write_bytes(b"a")
    last = tmp_path / "z.txt"
    last.write_bytes(b"z")
    records = {"z.txt": _record(last), "a.txt": _record(first)}
    first.write_bytes(b"a-changed")
    last.write_bytes(b"z-changed")

    result = audit(_state(records), str(tmp_path))

    assert result.modified == ("a.txt", "z.txt")


def test_audit_empty_state(tmp_path: Path) -> None:
    result = audit(_state({}), str(tmp_path))

    assert result.total == 0
    assert result.modified == ()
    assert result.missing == ()
