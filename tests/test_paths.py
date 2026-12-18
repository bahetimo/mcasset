"""`paths` 的写入与查询原语测试。"""

from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

import pytest

from mcasset import paths


def test_stat_ns_missing_returns_none(tmp_path: Path) -> None:
    assert paths.stat_ns(tmp_path / "nope") is None


def test_stat_ns_returns_size_and_mtime(tmp_path: Path) -> None:
    target = tmp_path / "a.bin"
    target.write_bytes(b"0123456789")

    info = paths.stat_ns(target)

    assert info is not None
    size, mtime_ns = info
    assert size == 10
    assert mtime_ns > 0


def test_write_stream_creates_parents_and_returns_post_write_stat(tmp_path: Path) -> None:
    target = tmp_path / "deep" / "er" / "file.bin"

    size, mtime_ns = paths.write_stream(target, [b"abc", b"de"])

    assert target.read_bytes() == b"abcde"
    assert size == 5
    assert paths.stat_ns(target) == (size, mtime_ns)


def test_write_stream_truncates_existing(tmp_path: Path) -> None:
    target = tmp_path / "file.bin"
    target.write_bytes(b"x" * 100)

    size, _ = paths.write_stream(target, [b"short"])

    assert size == 5
    assert target.read_bytes() == b"short"


def test_sha1_stream_matches_bytes(tmp_path: Path) -> None:
    data = b"minecraft" * 1000
    target = tmp_path / "file.bin"
    target.write_bytes(data)

    with paths.open_binary(target) as handle:
        digest = paths.sha1_stream(handle)

    assert digest == hashlib.sha1(data).hexdigest()


def test_free_bytes_positive(tmp_path: Path) -> None:
    assert paths.free_bytes(tmp_path) > 0


def test_remove_only_deletes_file(tmp_path: Path) -> None:
    target = tmp_path / "file.bin"
    target.write_bytes(b"1")

    paths.remove(target)

    assert not target.exists()


def test_case_insensitive_constant_matches_platform() -> None:
    expected = os.name == "nt" or sys.platform == "darwin"
    assert paths.CASE_INSENSITIVE is expected


def test_match_key_folds_case_when_case_insensitive(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(paths, "CASE_INSENSITIVE", True)
    assert paths.match_key("Textures/Block/A.PNG") == paths.match_key(r"textures\block\a.png")


def test_match_key_keeps_case_when_case_sensitive(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(paths, "CASE_INSENSITIVE", False)
    assert paths.match_key("Textures/A.PNG") != paths.match_key("textures/a.png")


def test_paths_real_key_folds_case_when_case_insensitive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "Dir"
    target.mkdir()
    monkeypatch.setattr(paths, "CASE_INSENSITIVE", True)
    assert paths.paths_real_key(target) == paths.paths_real_key(str(tmp_path / "dir"))
