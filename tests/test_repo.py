"""`repo.py` 的结构校验、版本号优先级、索引定位与实例一致性。"""

from __future__ import annotations

from pathlib import Path

import pytest

from helpers.repo_factory import RepoFactory
from mcasset import repo as repo_mod
from mcasset.errors import EXIT_BAD_REPO, EXIT_NOT_CONFIGURED, McassetError


def _repo(
    tmp_path: Path, instances: list[dict[str, object]], indexes: tuple[str, ...] = ("5",)
) -> Path:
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
    assert record.index_error == ["7.json", "1.20.json"]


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
            {
                "name": "A",
                "client_version": "1.20.1",
                "jar_files": {"assets/minecraft/lang/a.json": b"x"},
            },
            {
                "name": "B",
                "client_version": "1.20.1",
                "jar_files": {"assets/minecraft/lang/a.json": b"xx"},
            },
        ],
    )
    record = _scan(root).versions["1.20.1"]
    assert record.reason == "体积不同"


def test_jar_content_differs_with_same_size(tmp_path: Path) -> None:
    root = _repo(
        tmp_path,
        [
            {
                "name": "A",
                "client_version": "1.20.1",
                "jar_files": {"assets/minecraft/lang/a.json": b"a" * 32},
            },
            {
                "name": "B",
                "client_version": "1.20.1",
                "jar_files": {"assets/minecraft/lang/a.json": b"b" * 32},
            },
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


def test_version_json_unparsable_falls_back_with_warning(tmp_path: Path) -> None:
    root = _repo(tmp_path, [{"name": "Custom", "write_json": False}], indexes=())
    (root / "versions" / "Custom" / "Custom.json").write_text("{ 不是 json", encoding="utf-8")
    result = _scan(root)
    assert "Custom" in result.versions
    assert any("无法解析" in warning for warning in result.warnings)


def test_non_directory_entries_are_skipped(tmp_path: Path) -> None:
    root = _repo(tmp_path, [{"name": "A", "client_version": "1.20.1"}])
    (root / "versions" / "stray.txt").write_text("x", encoding="utf-8")
    assert list(_scan(root).versions) == ["1.20.1"]


# --- 索引四级回退 --------------------------------------------


def test_index_falls_back_to_assets_field(tmp_path: Path) -> None:
    root = _repo(
        tmp_path,
        [{"name": "Legacy", "client_version": "1.7.10", "index": "1.7.10", "assets": "1.7"}],
        indexes=("1.7",),
    )
    record = _scan(root).versions["1.7.10"]
    assert record.index == "1.7"
    assert record.index_error is None


def test_index_falls_back_to_major_minor_segment(tmp_path: Path) -> None:
    root = _repo(
        tmp_path,
        [{"name": "Legacy", "client_version": "1.7.10", "index": "1.7.10"}],
        indexes=("1.7",),
    )
    assert _scan(root).versions["1.7.10"].index == "1.7"


def test_index_attempts_are_deduplicated(tmp_path: Path) -> None:
    root = _repo(
        tmp_path,
        [
            {
                "name": "Custom",
                "client_version": None,
                "version_id": None,
                "index": "5",
                "assets": "5",
            }
        ],
        indexes=(),
    )
    assert _scan(root).versions["Custom"].index_error == ["5.json"]


def test_two_part_version_has_no_major_minor_fallback(tmp_path: Path) -> None:
    root = _repo(tmp_path, [{"name": "1.7", "client_version": "1.7", "index": "1.7"}], indexes=())
    assert _scan(root).versions["1.7"].index_error == ["1.7.json"]


def test_snapshot_version_has_no_major_minor_fallback(tmp_path: Path) -> None:
    root = _repo(
        tmp_path,
        [{"name": "25w45a", "client_version": "25w45a", "index": "25w45a"}],
        indexes=(),
    )
    assert _scan(root).versions["25w45a"].index_error == ["25w45a.json"]


def test_all_levels_fail_lists_every_attempt(tmp_path: Path) -> None:
    root = _repo(
        tmp_path,
        [{"name": "Legacy", "client_version": "1.7.10", "index": "1.7.10", "assets": "1.7"}],
        indexes=(),
    )
    record = _scan(root).versions["1.7.10"]
    assert record.index is None
    assert record.index_error == ["1.7.10.json", "1.7.json"]


def test_non_string_assets_field_is_ignored(tmp_path: Path) -> None:
    root = _repo(
        tmp_path,
        [
            {
                "name": "Custom",
                "client_version": None,
                "version_id": None,
                "index": "5",
                "assets": {"id": "9"},
            }
        ],
        indexes=(),
    )
    assert _scan(root).versions["Custom"].index_error == ["5.json"]


def test_index_file_content_is_not_parsed(tmp_path: Path) -> None:
    root = _repo(tmp_path, [{"name": "A", "client_version": "1.20.1", "index": "5"}])
    (root / "assets" / "indexes" / "5.json").write_text("{ 不是 json", encoding="utf-8")
    assert _scan(root).versions["1.20.1"].index == "5"


# --- 读取：版本 json、索引、objects、jar ---------------------------------------


def test_instance_jar_rel_follows_naming_convention() -> None:
    assert repo_mod.instance_jar_rel("Modpack-A") == "versions/Modpack-A/Modpack-A.jar"


def test_resolve_index_of_reads_version_json(tmp_path: Path) -> None:
    root = _repo(tmp_path, [{"name": "Vanilla", "client_version": "1.20.1", "index": "5"}])
    index, tried = repo_mod.resolve_index_of(str(root), repo_mod.instance_jar_rel("Vanilla"))
    assert (index, tried) == ("5", [])


def test_resolve_index_of_falls_back_to_major_minor(tmp_path: Path) -> None:
    root = (
        RepoFactory(tmp_path / "repo")
        .add_index("1.7")
        .add_instance("Legacy", client_version="1.7.10", index="9.9.9")
        .build()
    )
    index, tried = repo_mod.resolve_index_of(str(root), repo_mod.instance_jar_rel("Legacy"))
    assert index == "1.7"
    assert index is not None and tried == []


def test_resolve_index_of_missing_json_exits_4(tmp_path: Path) -> None:
    root = _repo(tmp_path, [{"name": "Vanilla"}])
    (root / "versions" / "Vanilla" / "Vanilla.json").unlink()
    with pytest.raises(McassetError) as excinfo:
        repo_mod.resolve_index_of(str(root), repo_mod.instance_jar_rel("Vanilla"))
    assert excinfo.value.exit_code == 4
    assert "可能已过期" in excinfo.value.hint


def test_resolve_index_of_unparsable_json_exits_4(tmp_path: Path) -> None:
    root = _repo(tmp_path, [{"name": "Vanilla"}])
    (root / "versions" / "Vanilla" / "Vanilla.json").write_text("{ 不是 json", encoding="utf-8")
    with pytest.raises(McassetError) as excinfo:
        repo_mod.resolve_index_of(str(root), repo_mod.instance_jar_rel("Vanilla"))
    assert excinfo.value.exit_code == 4
    assert "无法解析" in excinfo.value.message


def test_iter_index_entries_prefixes_and_filters(tmp_path: Path) -> None:
    objects = {
        "minecraft/textures/block/stone.png": b"stone",
        "realms/textures/x.png": b"x",
    }
    root = RepoFactory(tmp_path / "repo").add_index("5", objects).build()

    entries = sorted(repo_mod.iter_index_entries(str(root), "5"))

    assert [item[0] for item in entries] == ["assets/minecraft/textures/block/stone.png"]
    assert entries[0][2] == 5


def test_iter_index_entries_corrupt_index_exits_8(tmp_path: Path) -> None:
    root = RepoFactory(tmp_path / "repo").add_index("5").build()
    (root / "assets" / "indexes" / "5.json").write_text("{oops", encoding="utf-8")
    with pytest.raises(McassetError) as excinfo:
        list(repo_mod.iter_index_entries(str(root), "5"))
    assert excinfo.value.exit_code == 8


def test_iter_index_entries_bad_entry_exits_8(tmp_path: Path) -> None:
    root = RepoFactory(tmp_path / "repo").add_index("5").build()
    (root / "assets" / "indexes" / "5.json").write_text(
        '{"objects": {"minecraft/a.png": {"hash": "x"}}}', encoding="utf-8"
    )
    with pytest.raises(McassetError) as excinfo:
        list(repo_mod.iter_index_entries(str(root), "5"))
    assert excinfo.value.exit_code == 8


def test_object_path_uses_two_char_shard(tmp_path: Path) -> None:
    assert repo_mod.object_path(str(tmp_path), "abcdef").endswith("assets/objects/ab/abcdef")


def test_open_jar_missing_exits_8(tmp_path: Path) -> None:
    with pytest.raises(McassetError) as excinfo:
        with repo_mod.open_jar(str(tmp_path / "nope.jar")):
            pass
    assert excinfo.value.exit_code == 8


def test_open_jar_broken_exits_8(tmp_path: Path) -> None:
    target = tmp_path / "broken.jar"
    target.write_bytes(b"not a zip")
    with pytest.raises(McassetError) as excinfo:
        with repo_mod.open_jar(str(target)):
            pass
    assert excinfo.value.exit_code == 8


def test_member_name_normalizes_separators() -> None:
    assert repo_mod.member_name("assets\\minecraft\\a.png") == "assets/minecraft/a.png"
    assert repo_mod.member_name("/assets/minecraft/a.png") == "assets/minecraft/a.png"
