"""`repo.py` 的结构校验、版本号优先级、索引定位与实例一致性。"""

from __future__ import annotations

from pathlib import Path

import pytest

from helpers.repo_factory import RepoFactory
from mcasset import repo as repo_mod
from mcasset.errors import EXIT_BAD_REPO, EXIT_NOT_CONFIGURED, McassetError


def _repo(tmp_path: Path, instances: list[dict[str, object]], indexes: tuple[str, ...] = ("5",)) -> Path:
    factory = RepoFactory(tmp_path / "repo")
    for index_id in indexes:
        factory.add_index(index_id)
    for instance in instances:
        factory.add_instance(**instance)  # type: ignore[arg-type]
    return factory.build()


def _scan(root: Path) -> repo_mod.ScanResult:
    return repo_mod.scan(str(root))


# --- 结构校验 -----------------------------------------------------------------


def test_validate_missing_path(tmp_path: Path) -> None:
    with pytest.raises(McassetError) as excinfo:
        repo_mod.validate(str(tmp_path / "nope"))
    assert excinfo.value.exit_code == EXIT_NOT_CONFIGURED


def test_validate_path_is_file(tmp_path: Path) -> None:
    target = tmp_path / "file.txt"
    target.write_text("x", encoding="utf-8")
    with pytest.raises(McassetError) as excinfo:
        repo_mod.validate(str(target))
    assert excinfo.value.exit_code == EXIT_NOT_CONFIGURED


def test_validate_missing_versions(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    (root / "assets" / "indexes").mkdir(parents=True)
    (root / "assets" / "indexes" / "5.json").write_text("{}", encoding="utf-8")
    with pytest.raises(McassetError) as excinfo:
        repo_mod.validate(str(root))
    assert excinfo.value.exit_code == EXIT_BAD_REPO


def test_validate_missing_indexes(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    (root / "versions").mkdir(parents=True)
    with pytest.raises(McassetError) as excinfo:
        repo_mod.validate(str(root))
    assert excinfo.value.exit_code == EXIT_BAD_REPO


def test_validate_empty_indexes(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    (root / "versions").mkdir(parents=True)
    (root / "assets" / "indexes").mkdir(parents=True)
    with pytest.raises(McassetError) as excinfo:
        repo_mod.validate(str(root))
    assert excinfo.value.exit_code == EXIT_BAD_REPO


# --- 版本号来源优先级 ----------------------------------------------------


def test_client_version_wins(tmp_path: Path) -> None:
    root = _repo(tmp_path, [{"name": "1.20", "client_version": "1.20.1", "version_id": "9.9.9"}])
    assert list(_scan(root).versions) == ["1.20.1"]


def test_id_used_when_client_version_absent(tmp_path: Path) -> None:
    root = _repo(tmp_path, [{"name": "1.20", "client_version": None, "version_id": "1.20.2"}])
    assert list(_scan(root).versions) == ["1.20.2"]


def test_dirname_used_when_both_absent(tmp_path: Path) -> None:
    root = _repo(tmp_path, [{"name": "Custom", "client_version": None, "version_id": None}])
    assert list(_scan(root).versions) == ["Custom"]


# --- 索引定位 ---------------------------------------------------


def test_index_resolved_from_asset_index(tmp_path: Path) -> None:
    root = _repo(tmp_path, [{"name": "A", "client_version": "1.20.1", "index": "5"}])
    record = _scan(root).versions["1.20.1"]
    assert record.index == "5"
    assert record.index_error is None


def test_index_missing_records_attempted_file(tmp_path: Path) -> None:
    root = _repo(tmp_path, [{"name": "A", "client_version": "1.20.1", "index": "7"}], indexes=())
    record = _scan(root).versions["1.20.1"]
    assert record.index is None
    assert record.index_error == ["7.json"]


# --- 实例排序 ------------------------------------------------------------


def test_instance_order_prefers_name_equal_to_version(tmp_path: Path) -> None:
    root = _repo(
        tmp_path,
        [
            {"name": "Modpack", "client_version": "1.20.1"},
            {"name": "1.20.1", "client_version": "1.20.1"},
        ],
    )
    record = _scan(root).versions["1.20.1"]
    assert record.selected == "1.20.1"
    assert record.instances == ["1.20.1", "Modpack"]


# --- 实例一致性 ----------------------------------------------------------


def test_single_instance_is_consistent(tmp_path: Path) -> None:
    root = _repo(tmp_path, [{"name": "A", "client_version": "1.20.1"}])
    record = _scan(root).versions["1.20.1"]
    assert record.consistent is True
    assert record.reason is None


def test_index_differs(tmp_path: Path) -> None:
    root = _repo(
        tmp_path,
        [
            {"name": "A", "client_version": "1.20.1", "index": "5"},
            {"name": "B", "client_version": "1.20.1", "index": "6"},
        ],
        indexes=("5", "6"),
    )
    record = _scan(root).versions["1.20.1"]
    assert record.consistent is False
    assert record.reason == "索引不同"


def test_jar_missing(tmp_path: Path) -> None:
    root = _repo(
        tmp_path,
        [
            {"name": "A", "client_version": "1.20.1", "jar": True},
            {"name": "B", "client_version": "1.20.1", "jar": False},
        ],
    )
    record = _scan(root).versions["1.20.1"]
    assert record.reason == "缺 jar"


def test_jar_size_differs(tmp_path: Path) -> None:
    root = _repo(
        tmp_path,
        [
            {"name": "A", "client_version": "1.20.1", "jar_files": {"assets/minecraft/lang/a.json": b"x"}},
            {"name": "B", "client_version": "1.20.1", "jar_files": {"assets/minecraft/lang/a.json": b"xx"}},
        ],
    )
    record = _scan(root).versions["1.20.1"]
    assert record.reason == "体积不同"


def test_jar_content_differs_with_same_size(tmp_path: Path) -> None:
    root = _repo(
        tmp_path,
        [
            {"name": "A", "client_version": "1.20.1", "jar_files": {"assets/minecraft/lang/a.json": b"a" * 32}},
            {"name": "B", "client_version": "1.20.1", "jar_files": {"assets/minecraft/lang/a.json": b"b" * 32}},
        ],
    )
    result = _scan(root)
    record = result.versions["1.20.1"]
    assert record.reason == "内容不同"
    assert len(set(result.instance_sizes["1.20.1"].values())) == 1


def test_all_instances_identical(tmp_path: Path) -> None:
    files = {"assets/minecraft/lang/a.json": b"{}"}
    root = _repo(
        tmp_path,
        [
            {"name": "A", "client_version": "1.20.1", "jar_files": files},
            {"name": "B", "client_version": "1.20.1", "jar_files": files},
        ],
    )
    record = _scan(root).versions["1.20.1"]
    assert record.consistent is True
    assert record.reason is None


def test_version_json_missing_falls_back_with_warning(tmp_path: Path) -> None:
    root = _repo(tmp_path, [{"name": "Custom", "write_json": False}], indexes=())
    result = _scan(root)
    assert "Custom" in result.versions
    assert any("缺少" in warning for warning in result.warnings)


def test_non_directory_entries_are_skipped(tmp_path: Path) -> None:
    root = _repo(tmp_path, [{"name": "A", "client_version": "1.20.1"}])
    (root / "versions" / "stray.txt").write_text("x", encoding="utf-8")
    assert list(_scan(root).versions) == ["1.20.1"]
