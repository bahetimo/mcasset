"""`mcasset cfg` 的端到端行为。"""

from __future__ import annotations

from pathlib import Path

import pytest

from helpers.repo_factory import RepoFactory, minimal_repo
from mcasset.cli import main


def test_cfg_writes_config_and_scan(
    home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = minimal_repo(tmp_path / "repo")
    code = main(["cfg", str(root)])
    out = capsys.readouterr().out
    assert code == 0
    assert "配置已保存" in out
    assert "扫描完成：1 个游戏版本，1 个资源索引" in out
    assert (home / "config.json").is_file()
    assert (home / "repo-scan.json").is_file()


def test_cfg_without_path_shows_config(
    home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = minimal_repo(tmp_path / "repo")
    main(["cfg", str(root)])
    capsys.readouterr()

    assert main(["cfg"]) == 0
    out = capsys.readouterr().out
    assert "版本：1 个" in out
    assert "索引：1 个" in out
    assert "扫描：" in out


def test_cfg_without_config_exits_2(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["cfg"]) == 2
    assert "错误：" in capsys.readouterr().err


def test_cfg_invalid_path_exits_2(
    home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["cfg", str(tmp_path / "nope")]) == 2
    assert "错误：" in capsys.readouterr().err


def test_cfg_bad_structure_exits_3(
    home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "repo"
    (root / "versions").mkdir(parents=True)
    assert main(["cfg", str(root)]) == 3
    assert "错误：" in capsys.readouterr().err


def test_cfg_all_indexes_missing_exits_5(
    home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = (
        RepoFactory(tmp_path / "repo")
        .add_index("5")  # 存在但没有任何版本引用它，用于通过结构校验
        .add_instance("A", client_version="1.20.1", index="7")
        .build()
    )
    assert main(["cfg", str(root)]) == 5
    assert "错误：" in capsys.readouterr().err
    assert not (home / "config.json").exists()


def test_cfg_index_count_dedups(
    home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = (
        RepoFactory(tmp_path / "repo")
        .add_index("5")
        .add_instance("A", client_version="1.20.1", index="5")
        .add_instance("B", client_version="1.20.2", index="5")
        .build()
    )
    assert main(["cfg", str(root)]) == 0
    assert "2 个游戏版本，1 个资源索引" in capsys.readouterr().out


def test_cfg_reports_inconsistent_instances(
    home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = (
        RepoFactory(tmp_path / "repo")
        .add_index("5")
        .add_index("6")
        .add_instance("A", client_version="1.20.1", index="5")
        .add_instance("B", client_version="1.20.1", index="6")
        .build()
    )
    assert main(["cfg", str(root)]) == 0
    out = capsys.readouterr().out
    assert "2 个实例，索引不同" in out
    assert "该版本检出时需用 --instance 指定实例。" in out


def test_cfg_consistency_summary_uses_natural_order(
    home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = (
        RepoFactory(tmp_path / "repo")
        .add_index("26")
        .add_instance("A", client_version="1.21.7", index="26")
        .add_instance("B", client_version="1.21.7", index="26")
        .add_instance("C", client_version="1.21.10", index="26")
        .add_instance("D", client_version="1.21.10", index="26")
        .build()
    )
    assert main(["cfg", str(root)]) == 0
    rows = [line.strip() for line in capsys.readouterr().out.splitlines() if "个实例" in line]
    assert [row.split()[0] for row in rows] == ["1.21.7", "1.21.10"]


def test_cfg_warns_missing_index_but_succeeds(
    home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = (
        RepoFactory(tmp_path / "repo")
        .add_index("5")
        .add_instance("A", client_version="1.20.1", index="5")
        .add_instance("B", client_version="1.9.9", index="9")
        .build()
    )
    assert main(["cfg", str(root)]) == 0
    assert "警告：版本 1.9.9 找不到资源索引，已尝试 9.json、1.9.json。" in capsys.readouterr().err


def test_cfg_uses_fallback_index(
    home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = (
        RepoFactory(tmp_path / "repo")
        .add_index("1.7")
        .add_instance("Legacy", client_version="1.7.10", index="1.7.10")
        .build()
    )
    assert main(["cfg", str(root)]) == 0
    assert "1 个游戏版本，1 个资源索引" in capsys.readouterr().out


def test_cfg_warns_with_every_attempted_index(
    home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = (
        RepoFactory(tmp_path / "repo")
        .add_index("5")  # 仅用于通过结构校验，不被任何版本引用
        .add_instance("Legacy", client_version="1.7.10", index="1.7.10", assets="1.7")
        .build()
    )
    assert main(["cfg", str(root)]) == 5
    err = capsys.readouterr().err
    assert "警告：版本 1.7.10 找不到资源索引，已尝试 1.7.10.json、1.7.json。" in err


# --- 参数错误与退出码 ---------------------------------------------------


def test_unknown_flag_exits_1(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["cfg", "--not-a-flag"])
    assert excinfo.value.code == 1
    assert "错误：" in capsys.readouterr().err


def test_unknown_command_exits_1(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["checkout"])
    assert excinfo.value.code == 1
    assert "错误：" in capsys.readouterr().err


def test_no_command_prints_help(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    assert "usage" in capsys.readouterr().out
