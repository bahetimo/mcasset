"""`mcasset list` 的端到端行为。"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest

from helpers.repo_factory import RepoFactory, minimal_repo
from mcasset import paths, settings
from mcasset import repo as repo_mod
from mcasset.cli import main
from mcasset.repo import RepoScan, VersionRecord


def _record(
    index: str | None = "5",
    instances: tuple[str, ...] = ("A",),
    *,
    consistent: bool = True,
    reason: str | None = None,
    index_error: list[str] | None = None,
) -> VersionRecord:
    if index is None and index_error is None:
        index_error = []
    return VersionRecord(
        index=index,
        index_error=index_error,
        instances=list(instances),
        consistent=consistent,
        reason=reason,
        selected=instances[0],
        jar_path=f"versions/{instances[0]}/{instances[0]}.jar",
        jar_size=10,
    )


def _save_scan(
    tmp_path: Path,
    records: dict[str, VersionRecord],
    repo: str | None = None,
) -> str:
    target = repo or (tmp_path / "repo").as_posix()
    settings.save_config(target)
    repo_mod.save_scan(
        RepoScan(
            repo=target,
            scanned_at="2026-11-28T00:00:00+08:00",
            versions=records,
        )
    )
    return target


def _sample() -> dict[str, VersionRecord]:
    return {
        "1.20.1": _record("5", tuple(f"A{i}" for i in range(15))),
        "1.21": _record("17", ("B", "C")),
        "1.21.1": _record("17", tuple(f"D{i}" for i in range(6))),
        "1.21.10": _record("26"),
        "1.7.10": _record(None),
    }


# --- 默认视图 -----------------------------------------------------------------


def test_list_table_and_notes(
    home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _save_scan(tmp_path, _sample())

    assert main(["list"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "VERSION  INDEX  INSTANCES",
        "1.20.1   5      15",
        "1.21     17     2",
        "1.21.1   17     6",
        "1.21.10  26     1",
        "1.7.10   -      1",
        "注意：1 个版本缺少资源索引，不可检出。",
        "注意：索引 17 被 2 个版本共用，索引资源相同；jar 内资源可能不同。",
    ]


def test_list_reports_inconsistent_instances(
    home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _save_scan(
        tmp_path,
        {"1.21.8": _record("26", ("A", "B"), consistent=False, reason="体积不同")},
    )

    assert main(["list"]) == 0
    out = capsys.readouterr().out
    assert "注意：1 个版本有多个实例且不一致，检出时需用 --instance 指定。" in out


def test_list_shared_index_notes_are_sorted(
    home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _save_scan(
        tmp_path,
        {
            "1.21.7": _record("26"),
            "1.21.8": _record("26"),
            "1.20.1": _record("17"),
            "1.20.2": _record("17"),
        },
    )

    assert main(["list"]) == 0
    notes = [line for line in capsys.readouterr().out.splitlines() if line.startswith("注意：")]
    assert notes == [
        "注意：索引 17 被 2 个版本共用，索引资源相同；jar 内资源可能不同。",
        "注意：索引 26 被 2 个版本共用，索引资源相同；jar 内资源可能不同。",
    ]


# --- 分组视图 -----------------------------------------------------------------


def test_list_by_index_groups(
    home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _save_scan(tmp_path, _sample())

    assert main(["list", "--by-index"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "索引 5（1 个版本）",
        "  1.20.1   15 个实例",
        "索引 17（2 个版本）",
        "  1.21      2 个实例",
        "  1.21.1    6 个实例",
        "索引 26（1 个版本）",
        "  1.21.10   1 个实例",
        "索引 -（1 个版本，不可检出）",
        "  1.7.10    1 个实例",
        "注意：1 个版本缺少资源索引，不可检出。",
        "注意：索引 17 被 2 个版本共用，索引资源相同；jar 内资源可能不同。",
    ]


# --- 截断 ---------------------------------------------------------------------


def test_list_truncates_and_all_shows_everything(
    home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _save_scan(tmp_path, {f"1.{i}": _record("5") for i in range(1, 26)})

    assert main(["list"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "VERSION  INDEX  INSTANCES"
    assert lines[20].startswith("1.20")
    assert lines[21] == "…（共 25 项，用 --all 显示全部）"
    assert lines[22] == "注意：索引 5 被 25 个版本共用，索引资源相同；jar 内资源可能不同。"
    assert len(lines) == 23

    assert main(["list", "--all"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 27
    assert lines[25].startswith("1.25")
    assert lines[26] == "注意：索引 5 被 25 个版本共用，索引资源相同；jar 内资源可能不同。"
    assert not any(line.startswith("…（") for line in lines)


def test_list_by_index_truncation_counts_only_version_rows(
    home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    records: dict[str, VersionRecord] = {}
    for i in range(1, 11):
        records[f"1.{i}"] = _record("5")
    for i in range(11, 21):
        records[f"1.{i}"] = _record("17")
    for i in range(21, 26):
        records[f"1.{i}"] = _record("26")
    _save_scan(tmp_path, records)

    assert main(["list", "--by-index"]) == 0
    lines = capsys.readouterr().out.splitlines()
    headers = [line for line in lines if line.startswith("索引 ")]
    assert headers == ["索引 5（10 个版本）", "索引 17（10 个版本）"]
    assert "…（共 25 项，用 --all 显示全部）" in lines
    assert "索引 26（5 个版本）" not in lines
    assert "注意：索引 26 被 5 个版本共用，索引资源相同；jar 内资源可能不同。" in lines

    assert main(["list", "--by-index", "--all"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert [line for line in lines if line.startswith("索引 ")] == [
        "索引 5（10 个版本）",
        "索引 17（10 个版本）",
        "索引 26（5 个版本）",
    ]


# --- JSON ---------------------------------------------------------------------


def test_list_json_shape(home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo = _save_scan(
        tmp_path,
        {
            "1.20.1": _record("5", ("A", "B")),
            "1.21.8": _record("26", ("C", "D"), consistent=False, reason="体积不同"),
            "1.7.10": _record(None, index_error=["1.7.10.json", "1.7.json"]),
        },
        repo="D:/游戏/.minecraft",
    )

    assert main(["list", "--json"]) == 0
    out = capsys.readouterr().out
    assert out.isascii()

    payload = json.loads(out)
    assert payload["schema"] == 1
    assert payload["repo"] == paths.normalize(repo)
    assert payload["scanned_at"] == "2026-11-28T00:00:00+08:00"
    assert payload["count"] == 3 == len(payload["versions"])
    assert [item["version"] for item in payload["versions"]] == ["1.20.1", "1.21.8", "1.7.10"]
    assert payload["versions"][0] == {
        "version": "1.20.1",
        "index": "5",
        "instances": 2,
        "consistent": True,
    }
    assert payload["versions"][1]["reason"] == "体积不同"
    assert "reason" not in payload["versions"][0]
    assert payload["versions"][2]["index_error"] == ["1.7.10.json", "1.7.json"]
    assert "index_error" not in payload["versions"][0]


def test_list_json_ignores_other_flags(
    home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _save_scan(tmp_path, _sample())

    outputs = []
    for argv in (["list", "--json"], ["list", "--json", "--by-index"], ["list", "--json", "--all"]):
        assert main(argv) == 0
        outputs.append(capsys.readouterr().out)
    assert outputs[0] == outputs[1] == outputs[2]


# --- 空扫描与错误 -------------------------------------------------------------


def test_list_empty_scan_text_and_json(
    home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _save_scan(tmp_path, {})
    note = "注意：没有可列出的版本，请确认仓库内容后重新执行 mcasset cfg。\n"

    assert main(["list"]) == 0
    assert capsys.readouterr().out == note
    assert main(["list", "--by-index"]) == 0
    assert capsys.readouterr().out == note

    assert main(["list", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["count"] == 0
    assert payload["versions"] == []


def test_list_without_config_exits_2(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["list"]) == 2
    assert "错误：" in capsys.readouterr().err


def test_list_without_scan_exits_2(
    home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    settings.save_config((tmp_path / "repo").as_posix())
    assert main(["list"]) == 2
    assert "错误：" in capsys.readouterr().err


def test_list_corrupt_scan_exits_11(
    home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    settings.save_config((tmp_path / "repo").as_posix())
    path = Path(repo_mod.scan_file())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{ 不是 json", encoding="utf-8")

    assert main(["list"]) == 11
    assert "错误：" in capsys.readouterr().err


def test_list_schema_too_new_exits_10(
    home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    settings.save_config((tmp_path / "repo").as_posix())
    path = Path(repo_mod.scan_file())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"schema": 2}), encoding="utf-8")

    assert main(["list"]) == 10
    assert "错误：" in capsys.readouterr().err


def test_list_unknown_flag_exits_1(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["list", "--not-a-flag"])
    assert excinfo.value.code == 1
    assert "错误：" in capsys.readouterr().err


def test_list_extra_positional_exits_1(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["list", "extra"])
    assert excinfo.value.code == 1
    assert "错误：" in capsys.readouterr().err


# --- 与配置、仓库的关系 -------------------------------------------------------


def test_ac01_three_way_counts(
    home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = (
        RepoFactory(tmp_path / "repo")
        .add_index("5")
        .add_index("26")
        .add_instance("A", client_version="1.20.1", index="5")
        .add_instance("B", client_version="1.21.7", index="26")
        .add_instance("C", client_version="1.21.8", index="26")
        .add_instance("D", client_version="1.7.10", index="9")
        .build()
    )

    assert main(["cfg", str(root)]) == 0
    matched = re.search(r"扫描完成：(\d+) 个游戏版本，(\d+) 个资源索引", capsys.readouterr().out)
    assert matched is not None
    cfg_versions, cfg_indexes = int(matched.group(1)), int(matched.group(2))

    assert main(["list", "--all"]) == 0
    lines = capsys.readouterr().out.splitlines()
    rows = [line.split() for line in lines if line and not line.startswith("注意：")][1:]
    assert len(rows) == cfg_versions
    assert len({row[1] for row in rows if row[1] != "-"}) == cfg_indexes

    assert main(["list", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["count"] == cfg_versions == len(payload["versions"])
    assert (
        len({item["index"] for item in payload["versions"] if item["index"] is not None})
        == cfg_indexes
    )


def test_list_does_not_touch_repo(
    home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = minimal_repo(tmp_path / "repo")
    assert main(["cfg", str(root)]) == 0
    capsys.readouterr()

    shutil.rmtree(root)

    assert main(["list"]) == 0
    assert "1.20.1" in capsys.readouterr().out
