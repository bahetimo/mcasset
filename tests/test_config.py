"""`config.py` 的读写、schema 与损坏处理。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mcasset import config
from mcasset.config import RepoScan, VersionRecord
from mcasset.errors import EXIT_CORRUPT, EXIT_NOT_CONFIGURED, EXIT_SCHEMA_TOO_NEW, McassetError


def _write(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_home_follows_env(home: Path) -> None:
    assert config.home() == home.as_posix()


def test_config_roundtrip(home: Path, tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    config.save_config(str(repo))
    assert config.load_config().repo == repo.as_posix()


def test_missing_config(home: Path) -> None:
    with pytest.raises(McassetError) as excinfo:
        config.load_config()
    assert excinfo.value.exit_code == EXIT_NOT_CONFIGURED


def test_schema_too_new(home: Path) -> None:
    _write(Path(config.config_file()), {"schema": 2, "repo": "D:/repo"})
    with pytest.raises(McassetError) as excinfo:
        config.load_config()
    assert excinfo.value.exit_code == EXIT_SCHEMA_TOO_NEW


def test_corrupt_json(home: Path) -> None:
    path = Path(config.config_file())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{ 不是 json", encoding="utf-8")
    with pytest.raises(McassetError) as excinfo:
        config.load_config()
    assert excinfo.value.exit_code == EXIT_CORRUPT


def test_missing_field(home: Path) -> None:
    _write(Path(config.config_file()), {"schema": 1})
    with pytest.raises(McassetError) as excinfo:
        config.load_config()
    assert excinfo.value.exit_code == EXIT_CORRUPT


def test_missing_scan(home: Path, tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    config.save_config(str(repo))
    with pytest.raises(McassetError) as excinfo:
        config.load_scan()
    assert excinfo.value.exit_code == EXIT_NOT_CONFIGURED


def test_scan_roundtrip(home: Path, tmp_path: Path) -> None:
    record = VersionRecord(
        index="5",
        index_error=None,
        instances=["A", "B"],
        consistent=False,
        reason="体积不同",
        selected="A",
        jar_path="versions/A/A.jar",
        jar_size=10,
    )
    scan = RepoScan(
        repo=(tmp_path / "repo").as_posix(),
        scanned_at="2026-11-27T13:00:00+08:00",
        versions={"1.20.1": record},
    )
    config.save_scan(scan)

    loaded = config.load_scan()
    assert loaded.scanned_at == scan.scanned_at
    assert loaded.versions["1.20.1"].reason == "体积不同"
    assert loaded.versions["1.20.1"].instances == ["A", "B"]
    assert loaded.index_count() == 1


def test_scan_omits_absent_optional_fields(home: Path, tmp_path: Path) -> None:
    record = VersionRecord(
        index="5",
        index_error=None,
        instances=["A"],
        consistent=True,
        reason=None,
        selected="A",
        jar_path="versions/A/A.jar",
        jar_size=10,
    )
    config.save_scan(RepoScan(repo="D:/repo", scanned_at="2026-11-27T13:00:00+08:00", versions={"1.20.1": record}))

    payload = json.loads(Path(config.scan_file()).read_text(encoding="utf-8"))
    raw = payload["versions"]["1.20.1"]
    assert "reason" not in raw
    assert "index_error" not in raw
