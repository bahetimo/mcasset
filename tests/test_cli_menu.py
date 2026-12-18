"""`mcasset menu` 的端到端行为：入口、配置引导、工作区、编号、校验与重试。"""

from __future__ import annotations

import io
import os
import shutil
from pathlib import Path

import pytest

from helpers.repo_factory import RepoFactory, minimal_repo
from mcasset import cli, paths
from mcasset.cli import menu
from mcasset.cli.menu_spec import Field, Item, build_argv, inside, overlap_text, split_options
from mcasset.errors import EXIT_OK

JAR = {
    "assets/minecraft/textures/block/stone.png": b"stone",
    "assets/minecraft/lang/en_us.json": b'{"a":1}',
}


def _repo_with_files(root: Path) -> Path:
    return (
        RepoFactory(root)
        .add_index("5", {"minecraft/textures/block/stone.png": b"stone"})
        .add_instance("Vanilla", client_version="1.20.1", index="5", jar_files=JAR)
        .build()
    )


def _menu(monkeypatch: pytest.MonkeyPatch, script: str) -> int:
    monkeypatch.setattr("sys.stdin", io.StringIO(script))
    return cli.main(["menu"])


@pytest.fixture
def work(tmp_path: Path) -> Path:
    target = tmp_path / "work"
    target.mkdir()
    return target


def test_menu_configures_repo_on_first_run(
    home: Path, tmp_path: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    repo = minimal_repo(tmp_path / "repo")
    monkeypatch.chdir(work)
    code = _menu(monkeypatch, f"{repo}\n\n0\n")
    out = capsys.readouterr().out
    assert code == EXIT_OK
    assert (home / "config.json").is_file()
    assert (home / "repo-scan.json").is_file()
    assert "配置已保存" in out
    assert "工作区目录" in out


def test_menu_lists_commands_and_runs_list(
    home: Path, tmp_path: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    repo = minimal_repo(tmp_path / "repo")
    cli.main(["cfg", str(repo)])
    capsys.readouterr()
    monkeypatch.chdir(work)
    code = _menu(monkeypatch, "\n2\n\n0\n")
    out = capsys.readouterr().out
    assert code == EXIT_OK
    assert "1) 配置仓库" in out
    assert "8) 清理快照" in out
    assert "e) 重新设置工作区" in out
    assert "VERSION" in out


def test_menu_invalid_choice_reprompts(
    home: Path, tmp_path: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    repo = minimal_repo(tmp_path / "repo")
    cli.main(["cfg", str(repo)])
    capsys.readouterr()
    monkeypatch.chdir(work)
    code = _menu(monkeypatch, "\n9\n0\n")
    out = capsys.readouterr().out
    assert code == EXIT_OK
    assert "编号无效，请输入 0–8 或 e。" in out


def test_menu_rejects_unknown_version_and_reprompts(
    home: Path, tmp_path: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    repo = minimal_repo(tmp_path / "repo")
    cli.main(["cfg", str(repo)])
    capsys.readouterr()
    monkeypatch.chdir(work)
    code = _menu(monkeypatch, "\n3\n9.9.9\n1.20.1\nVanilla\nq\n0\n")
    captured = capsys.readouterr()
    assert code == EXIT_OK
    assert '版本 "9.9.9" 未找到' in captured.err
    assert "可用版本" in captured.err


def test_menu_rejects_unknown_instance(
    home: Path, tmp_path: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    repo = minimal_repo(tmp_path / "repo")
    cli.main(["cfg", str(repo)])
    capsys.readouterr()
    monkeypatch.chdir(work)
    code = _menu(monkeypatch, "\n3\n1.20.1\nNope\nVanilla\nq\n0\n")
    err = capsys.readouterr().err
    assert code == EXIT_OK
    assert "没有名为 Nope 的实例" in err
    assert "可用实例：Vanilla" in err


def test_menu_rejects_fullwidth_comma_in_scope(
    home: Path, tmp_path: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    repo = minimal_repo(tmp_path / "repo")
    cli.main(["cfg", str(repo)])
    capsys.readouterr()
    monkeypatch.chdir(work)
    code = _menu(monkeypatch, "\n3\n1.20.1\nVanilla\ntextures，lang\nq\n0\n")
    err = capsys.readouterr().err
    assert code == EXIT_OK
    assert "--only 的取值含全角逗号或顿号" in err


def test_menu_retries_after_conflict_and_reuses_answers(
    home: Path, tmp_path: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    repo = _repo_with_files(tmp_path / "repo")
    cli.main(["cfg", str(repo)])
    (work / "notes.txt").write_text("mine", encoding="utf-8")
    capsys.readouterr()
    monkeypatch.chdir(work)
    script = "\n3\n1.20.1\n" + "\n" * 9 + "--adopt --dry-run\n0\n"
    code = _menu(monkeypatch, script)
    captured = capsys.readouterr()
    assert code == EXIT_OK
    assert "参数可调整后重试？(Y/n)：" in captured.out
    assert "回车沿用 1.20.1" in captured.out
    assert "（预演，未写入任何文件）" in captured.out
    assert (work / "notes.txt").read_text(encoding="utf-8") == "mine"
    assert not (work / "assets").exists()


def test_menu_declining_retry_keeps_failure_code(
    home: Path, tmp_path: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    repo = _repo_with_files(tmp_path / "repo")
    cli.main(["cfg", str(repo)])
    (work / "notes.txt").write_text("mine", encoding="utf-8")
    capsys.readouterr()
    monkeypatch.chdir(work)
    code = _menu(monkeypatch, "\n3\n1.20.1\n\n\n\n\nn\n0\n")
    assert code == 7


def test_menu_clean_cancel_keeps_files(
    home: Path, tmp_path: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    repo = _repo_with_files(tmp_path / "repo")
    cli.main(["cfg", str(repo)])
    monkeypatch.chdir(work)
    assert cli.main(["checkout", "1.20.1"]) == EXIT_OK
    capsys.readouterr()
    code = _menu(monkeypatch, "\n8\n\nn\n0\n")
    out = capsys.readouterr().out
    assert code == EXIT_OK
    assert "将执行：mcasset clean" in out
    assert (work / "assets" / "minecraft" / "textures" / "block" / "stone.png").is_file()


def test_menu_e_switches_workspace_and_restores_launch_dir(
    home: Path, tmp_path: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    repo = minimal_repo(tmp_path / "repo")
    other = tmp_path / "other"
    other.mkdir()
    cli.main(["cfg", str(repo)])
    capsys.readouterr()
    monkeypatch.chdir(work)
    code = _menu(monkeypatch, f"\ne\n{other}\n0\n")
    out = capsys.readouterr().out
    assert code == EXIT_OK
    assert f"工作区：{other.as_posix()}" in out
    assert Path.cwd() == work


def test_menu_warns_when_workspace_inside_repo(
    home: Path, tmp_path: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    repo = minimal_repo(tmp_path / "repo")
    inner = repo / "inner"
    inner.mkdir()
    cli.main(["cfg", str(repo)])
    capsys.readouterr()
    monkeypatch.chdir(work)
    code = _menu(monkeypatch, f"{inner}\n\n\n0\n")
    out = capsys.readouterr().out
    assert code == EXIT_OK
    assert "工作区位于仓库内" in out
    assert "仍要使用？(y/N)：" in out


def test_menu_warns_when_workspace_is_program_dir(
    home: Path, tmp_path: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    repo = minimal_repo(tmp_path / "repo")
    other = tmp_path / "other"
    other.mkdir()
    cli.main(["cfg", str(repo)])
    capsys.readouterr()
    monkeypatch.chdir(work)
    monkeypatch.setattr("sys.stdin", io.StringIO(f"\n\n{other}\n0\n"))
    code = menu.start(lambda argv: EXIT_OK, program_dir=str(work))
    out = capsys.readouterr().out
    assert code == EXIT_OK
    assert "工作区位于 mcasset 所在目录" in out
    assert "仍要使用？(y/N)：" in out


def test_menu_validates_version_against_refreshed_scan(
    home: Path, tmp_path: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    old = minimal_repo(tmp_path / "old", version="1.20.1")
    new = minimal_repo(tmp_path / "new", version="1.21.8")
    cli.main(["cfg", str(old)])
    capsys.readouterr()
    monkeypatch.chdir(work)
    code = _menu(monkeypatch, f"\n1\n{new}\n\n3\n1.20.1\n1.21.8\nVanilla\nq\n0\n")
    err = capsys.readouterr().err
    assert code == EXIT_OK
    assert '版本 "1.20.1" 未找到' in err


def test_menu_help_does_not_enter_menu(home: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    with pytest.raises(SystemExit) as stopped:
        cli.main(["menu", "--help"])
    assert stopped.value.code == EXIT_OK
    assert "逐项引导配置仓库" in capsys.readouterr().out


def test_menu_reports_broken_config(
    home: Path, tmp_path: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    home.mkdir(exist_ok=True)
    (home / "config.json").write_text("{not json", encoding="utf-8")
    monkeypatch.chdir(work)
    code = _menu(monkeypatch, "")
    assert code == 11
    assert "config.json" in capsys.readouterr().err


def test_menu_reprompts_cfg_when_saved_repo_missing(
    home: Path, tmp_path: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    old = minimal_repo(tmp_path / "old")
    new = minimal_repo(tmp_path / "new", version="1.21.8")
    cli.main(["cfg", str(old)])
    capsys.readouterr()
    shutil.rmtree(old)
    monkeypatch.chdir(work)
    code = _menu(monkeypatch, f"\n{new}\n\n0\n")
    captured = capsys.readouterr()
    assert code == EXIT_OK
    assert "目录不存在" in captured.err
    assert "配置已保存" in captured.out


def test_menu_creates_missing_workspace(
    home: Path, tmp_path: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    repo = minimal_repo(tmp_path / "repo")
    cli.main(["cfg", str(repo)])
    capsys.readouterr()
    target = tmp_path / "fresh"
    monkeypatch.chdir(work)
    code = _menu(monkeypatch, f"{target}\n\n0\n")
    out = capsys.readouterr().out
    assert code == EXIT_OK
    assert "目录不存在，创建？(Y/n)：" in out
    assert target.is_dir()


def test_menu_q_exits_and_clean_skips_confirm_on_dry_run(
    home: Path, tmp_path: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    repo = _repo_with_files(tmp_path / "repo")
    cli.main(["cfg", str(repo)])
    monkeypatch.chdir(work)
    assert cli.main(["checkout", "1.20.1"]) == EXIT_OK
    capsys.readouterr()
    code = _menu(monkeypatch, "\n8\n--dry-run\nq\n")
    out = capsys.readouterr().out
    assert code == EXIT_OK
    assert "确认执行？" not in out
    assert (work / "assets" / "minecraft" / "textures" / "block" / "stone.png").is_file()


def test_menu_subcommand_help_returns_to_menu(
    home: Path, tmp_path: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    repo = minimal_repo(tmp_path / "repo")
    cli.main(["cfg", str(repo)])
    capsys.readouterr()
    monkeypatch.chdir(work)
    code = _menu(monkeypatch, "\n2\n--help\n0\n")
    captured = capsys.readouterr()
    assert code == EXIT_OK
    assert "usage: mcasset list" in captured.out


def test_menu_accepts_english_comma_scope(
    home: Path, tmp_path: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    repo = _repo_with_files(tmp_path / "repo")
    cli.main(["cfg", str(repo)])
    capsys.readouterr()
    monkeypatch.chdir(work)
    code = _menu(monkeypatch, "\n3\n1.20.1\nVanilla\ntextures,lang\n\n--dry-run\n0\n")
    captured = capsys.readouterr()
    assert code == EXIT_OK
    assert "全角逗号" not in captured.err
    assert "（预演，未写入任何文件）" in captured.out


def test_menu_retry_cancel_with_q_keeps_failure(
    home: Path, tmp_path: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    repo = _repo_with_files(tmp_path / "repo")
    cli.main(["cfg", str(repo)])
    (work / "notes.txt").write_text("mine", encoding="utf-8")
    capsys.readouterr()
    monkeypatch.chdir(work)
    script = "\n3\n1.20.1\n" + "\n" * 5 + "q\n0\n"
    code = _menu(monkeypatch, script)
    assert code == 7


def test_menu_ctrl_c_leaves_session_cleanly(
    home: Path, tmp_path: Path, work: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = minimal_repo(tmp_path / "repo")
    cli.main(["cfg", str(repo)])
    monkeypatch.chdir(work)

    def interrupt(prompt: str = "") -> str:
        raise KeyboardInterrupt

    monkeypatch.setattr("builtins.input", interrupt)
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert cli.main(["menu"]) == 1
    assert Path.cwd() == work


def test_menu_switches_to_long_workspace_path(
    home: Path, tmp_path: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    repo = minimal_repo(tmp_path / "repo")
    cli.main(["cfg", str(repo)])
    capsys.readouterr()
    deep = tmp_path.joinpath(*(f"深层目录{i:02d}" for i in range(30)))
    paths.makedirs(str(deep))
    assert len(str(deep)) > 260
    monkeypatch.chdir(work)
    code = _menu(monkeypatch, f"{deep}\n0\n")
    out = capsys.readouterr().out
    assert code == EXIT_OK
    assert paths.display(str(deep)) in out


def test_split_options_keeps_quotes_and_backslashes() -> None:
    assert split_options('--output "a b.zip" --only textures') == [
        "--output",
        "a b.zip",
        "--only",
        "textures",
    ]
    assert split_options(r"--output C:\tmp\a.zip") == ["--output", r"C:\tmp\a.zip"]
    assert split_options("--only a|b") == ["--only", "a|b"]
    with pytest.raises(ValueError):
        split_options('--output "a')


def test_build_argv_orders_positional_before_flags() -> None:
    item = Item(
        "3",
        "checkout",
        "检出资源",
        (
            Field("版本", required=True, kind="version"),
            Field("实例", "--instance", kind="instance"),
        ),
    )
    assert build_argv(item, ["1.20.1", "A"], ["--dry-run"]) == [
        "checkout",
        "1.20.1",
        "--instance",
        "A",
        "--dry-run",
    ]
    assert build_argv(item, ["1.20.1", ""], []) == ["checkout", "1.20.1"]


def test_menu_restores_cwd_after_failure(
    home: Path, tmp_path: Path, work: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = minimal_repo(tmp_path / "repo")
    cli.main(["cfg", str(repo)])
    monkeypatch.chdir(work)
    _menu(monkeypatch, "")
    assert os.getcwd() == str(work)


def test_overlap_text_and_inside_fold_case_variant(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(paths, "CASE_INSENSITIVE", True)
    repo = paths.join(tmp_path, "game")
    nested = paths.join(tmp_path, "game", "assets")

    assert overlap_text(paths.join(tmp_path, "Game"), repo) == (
        f"工作区与仓库是同一目录：{paths.display(repo)}"
    )
    assert overlap_text(paths.join(tmp_path, "GAME", "assets"), repo) == (
        f"工作区位于仓库内：{paths.display(repo)}"
    )
    assert overlap_text(paths.join(tmp_path, "Game"), nested) == (
        f"工作区包含仓库：{paths.display(nested)}"
    )
    assert inside(paths.join(tmp_path, "GAME", "assets"), repo)
