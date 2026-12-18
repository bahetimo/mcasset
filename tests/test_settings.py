"""全局文件：`config.json` 与 `repo-scan.json` 的读写、schema 与损坏处理。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from mcasset import paths, settings
from mcasset import repo as repo_mod
from mcasset.errors import EXIT_CORRUPT, EXIT_NOT_CONFIGURED, EXIT_SCHEMA_TOO_NEW, McassetError
from mcasset.repo import RepoScan, VersionRecord


def _write(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_home_follows_env(home: Path) -> None:
    assert settings.home() == home.as_posix()


def test_home_default_on_macos(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MCASSET_HOME", raising=False)
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setenv("HOME", str(tmp_path / "user"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "user"))

    assert settings.home() == paths.join(
        str(tmp_path / "user"), "Library", "Application Support", "mcasset"
    )


def test_home_override_wins_on_macos(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setenv("MCASSET_HOME", str(tmp_path / "override"))

    assert settings.home() == paths.normalize(str(tmp_path / "override"))


def test_home_windows_uses_appdata(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MCASSET_HOME", raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    appdata = tmp_path / "Roaming"
    monkeypatch.setenv("APPDATA", str(appdata))

    assert settings.home() == paths.join(str(appdata), "mcasset")


def test_home_windows_falls_back_without_appdata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MCASSET_HOME", raising=False)
    monkeypatch.delenv("APPDATA", raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("HOME", str(tmp_path / "user"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "user"))

    assert settings.home() == paths.join(str(tmp_path / "user"), "mcasset")


def test_home_other_platform(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MCASSET_HOME", raising=False)
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("HOME", str(tmp_path / "user"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "user"))

    assert settings.home() == paths.join(str(tmp_path / "user"), "mcasset")


def test_config_roundtrip(home: Path, tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    settings.save_config(str(repo))
    assert settings.load_config().repo == repo.as_posix()


def test_missing_config(home: Path) -> None:
    with pytest.raises(McassetError) as excinfo:
        settings.load_config()
    assert excinfo.value.exit_code == EXIT_NOT_CONFIGURED


def test_schema_too_new(home: Path) -> None:
    _write(Path(settings.config_file()), {"schema": 2, "repo": "D:/repo"})
    with pytest.raises(McassetError) as excinfo:
        settings.load_config()
    assert excinfo.value.exit_code == EXIT_SCHEMA_TOO_NEW


def test_corrupt_json(home: Path) -> None:
    path = Path(settings.config_file())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{ 不是 json", encoding="utf-8")
    with pytest.raises(McassetError) as excinfo:
        settings.load_config()
    assert excinfo.value.exit_code == EXIT_CORRUPT


def test_missing_field(home: Path) -> None:
    _write(Path(settings.config_file()), {"schema": 1})
    with pytest.raises(McassetError) as excinfo:
        settings.load_config()
    assert excinfo.value.exit_code == EXIT_CORRUPT


def test_missing_scan(home: Path, tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    settings.save_config(str(repo))
    with pytest.raises(McassetError) as excinfo:
        repo_mod.load_scan()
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
    repo_mod.save_scan(scan)

    loaded = repo_mod.load_scan()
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
    repo_mod.save_scan(
        RepoScan(
            repo="D:/repo", scanned_at="2026-11-27T13:00:00+08:00", versions={"1.20.1": record}
        )
    )

    payload = json.loads(Path(repo_mod.scan_file()).read_text(encoding="utf-8"))
    raw = payload["versions"]["1.20.1"]
    assert "reason" not in raw
    assert "index_error" not in raw


def _scan_payload(**overrides: object) -> dict[str, object]:
    record: dict[str, object] = {
        "index": "5",
        "instances": ["A"],
        "consistent": True,
        "selected": "A",
        "jar_path": "versions/A/A.jar",
        "jar_size": 10,
    }
    record.update(overrides)
    return {
        "schema": 1,
        "repo": "D:/repo",
        "scanned_at": "2026-11-28T00:00:00+08:00",
        "versions": {"1.20.1": record},
    }


def test_scan_requires_reason_when_inconsistent(home: Path) -> None:
    _write(Path(repo_mod.scan_file()), _scan_payload(consistent=False))
    with pytest.raises(McassetError) as excinfo:
        repo_mod.load_scan()
    assert excinfo.value.exit_code == EXIT_CORRUPT


def test_scan_requires_non_empty_reason_when_inconsistent(home: Path) -> None:
    _write(Path(repo_mod.scan_file()), _scan_payload(consistent=False, reason=""))
    with pytest.raises(McassetError) as excinfo:
        repo_mod.load_scan()
    assert excinfo.value.exit_code == EXIT_CORRUPT


def test_scan_requires_index_error_when_index_is_null(home: Path) -> None:
    _write(Path(repo_mod.scan_file()), _scan_payload(index=None))
    with pytest.raises(McassetError) as excinfo:
        repo_mod.load_scan()
    assert excinfo.value.exit_code == EXIT_CORRUPT


def test_scan_accepts_empty_index_error_and_extra_conditional_fields(home: Path) -> None:
    _write(
        Path(repo_mod.scan_file()),
        _scan_payload(index=None, index_error=[], reason="体积不同"),
    )
    loaded = repo_mod.load_scan()
    assert loaded.versions["1.20.1"].index_error == []
    assert loaded.versions["1.20.1"].reason == "体积不同"
