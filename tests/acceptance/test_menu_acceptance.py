"""引导菜单的验收方法：入口、工作区、风险目录、校验、重试与非交互。"""

from __future__ import annotations

import io
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from helpers.acceptance_cli import run
from mcasset import cli, paths
from mcasset.errors import EXIT_DIR_CONFLICT, EXIT_OK, EXIT_USAGE

FIRST = "1.20.1"
SECOND = "1.21.8"


class _Terminal(io.StringIO):
    """把标准输入伪装成终端：菜单只读 `isatty()`。"""

    def isatty(self) -> bool:
        return True


def _menu(monkeypatch: pytest.MonkeyPatch, script: str) -> int:
    monkeypatch.setattr("sys.stdin", _Terminal(script))
    return cli.main(["menu"])


def _snapshot(root: Path) -> dict[str, tuple[int, int, bytes]]:
    result: dict[str, tuple[int, int, bytes]] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            info = path.stat()
            result[str(path.relative_to(root))] = (
                info.st_size,
                info.st_mtime_ns,
                path.read_bytes(),
            )
    return result


@pytest.fixture
def work(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    target = tmp_path / "work"
    target.mkdir()
    monkeypatch.chdir(target)
    return target


def _risk_script(risk: Path) -> str:
    """先拒绝一次，再确认一次同一风险目录。"""
    return f"{risk}\n\n{risk}\ny\n0\n"


def test_menu_first_run_configures_and_accepts_launch_dir(
    repo: Path, home: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    monkeypatch.setattr("sys.stdin", _Terminal(f"{repo}\n\n0\n"))

    code = cli.main([])

    out = capsys.readouterr().out
    assert code == EXIT_OK
    assert "mcasset 引导菜单" in out
    assert "配置已保存" in out
    assert "扫描完成" in out
    assert f"回车使用启动目录 {paths.display(str(work))}" in out
    assert (home / "config.json").is_file()
    assert (home / "repo-scan.json").is_file()


def test_menu_e_switches_workspace_and_restores_launch_dir(
    repo: Path, ws: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    assert run(capsys, "checkout", FIRST)[0] == EXIT_OK
    other = tmp_path / "second"
    other.mkdir()
    before = _snapshot(ws)
    capsys.readouterr()
    script = (
        "\n"
        f"3\n{SECOND}\nModern\n\n\n--dry-run\n"
        f"e\n{other}\n"
        f"3\n{SECOND}\nModern\n\n\n--dry-run\n"
        "e\nq\n"
        "0\n"
    )

    code = _menu(monkeypatch, script)

    out = capsys.readouterr().out
    assert code == EXIT_OK
    assert f"当前版本：{FIRST} → {SECOND}" in out
    assert "已检出" in out
    assert out.count("（预演，未写入任何文件）") == 2
    assert f"工作区：{paths.display(str(other))}" in out
    assert _snapshot(ws) == before
    assert not any(other.iterdir())
    assert Path.cwd() == ws


def test_menu_refuses_workspace_equal_to_repo(
    repo: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    capsys.readouterr()

    code = _menu(monkeypatch, _risk_script(repo))

    out = capsys.readouterr().out
    assert code == EXIT_OK
    assert "工作区与仓库是同一目录" in out
    assert out.count("仍要使用？(y/N)：") == 2
    assert f"工作区：{paths.display(str(repo))}" in out
    assert Path.cwd() == work


def test_menu_refuses_workspace_inside_repo(
    repo: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    inner = repo / "inner"
    inner.mkdir()
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    capsys.readouterr()

    code = _menu(monkeypatch, _risk_script(inner))

    out = capsys.readouterr().out
    assert code == EXIT_OK
    assert "工作区位于仓库内" in out
    assert out.count("仍要使用？(y/N)：") == 2
    assert f"工作区：{paths.display(str(inner))}" in out
    assert Path.cwd() == work


def test_menu_refuses_workspace_containing_repo(
    repo: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    capsys.readouterr()

    code = _menu(monkeypatch, _risk_script(repo.parent))

    out = capsys.readouterr().out
    assert code == EXIT_OK
    assert "工作区包含仓库" in out
    assert out.count("仍要使用？(y/N)：") == 2
    assert f"工作区：{paths.display(str(repo.parent))}" in out
    assert Path.cwd() == work


def test_menu_does_not_warn_about_program_dir(
    repo: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    capsys.readouterr()

    code = _menu(monkeypatch, "\n0\n")

    out = capsys.readouterr().out
    assert code == EXIT_OK
    assert "工作区位于 mcasset 所在目录" not in out
    assert f"工作区：{paths.display(str(work))}" in out


def test_menu_validates_fields_in_place_without_running_commands(
    repo: Path,
    home: Path,
    work: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys,
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    capsys.readouterr()
    home_before = _snapshot(home)
    missing = tmp_path / "missing-repo"
    script = f"\n3\n9.9.9\n1.20.1\nNope\nVanilla\ntextures，lang\n\n\nq\n1\n{missing}\nq\n0\n"

    code = _menu(monkeypatch, script)

    captured = capsys.readouterr()
    assert code == EXIT_OK
    assert '版本 "9.9.9" 未找到' in captured.err
    assert "没有名为 Nope 的实例" in captured.err
    assert "--only 的取值含全角逗号或顿号" in captured.err
    assert "错误：目录不存在：" in captured.err
    assert captured.out.count("版本（可先选编号 2 查看版本列表）：") == 2
    assert captured.out.count("实例 --instance（可留空）：") == 2
    assert captured.out.count("只保留范围 --only（可留空）：") == 2
    assert captured.out.count("仓库路径（默认当前配置）") == 2
    assert _snapshot(home) == home_before
    assert not any(work.iterdir())
    assert "已检出" not in captured.out
    assert "配置已保存" not in captured.out


def test_menu_retry_reuses_inputs_and_succeeds_with_adopt(
    repo: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    (work / "notes.txt").write_text("mine", encoding="utf-8")
    capsys.readouterr()
    script = f"\n3\n{FIRST}\nVanilla\n\n\n\n\n\n\n\n\n--adopt\ny\n0\n"

    code = _menu(monkeypatch, script)

    out = capsys.readouterr().out
    assert code == EXIT_OK
    assert "参数可调整后重试？(Y/n)：" in out
    assert f"回车沿用 {FIRST}" in out
    assert "回车沿用 Vanilla" in out
    assert f"将执行：mcasset checkout {FIRST} --instance Vanilla --adopt" in out
    assert "确认执行？(y/N)：" in out
    assert (work / "notes.txt").read_text(encoding="utf-8") == "mine"
    assert (work / "assets" / "minecraft" / "textures" / "block" / "stone.png").is_file()


def test_menu_declining_retry_keeps_failure_code(
    repo: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    (work / "notes.txt").write_text("mine", encoding="utf-8")
    capsys.readouterr()
    script = f"\n3\n{FIRST}\nVanilla\n\n\n\nn\n0\n"

    code = _menu(monkeypatch, script)

    out = capsys.readouterr().out
    assert code == EXIT_DIR_CONFLICT
    assert "参数可调整后重试？(Y/n)：" in out
    assert not (work / "assets").exists()
    assert (work / "notes.txt").read_text(encoding="utf-8") == "mine"


def test_no_args_with_piped_stdin_prints_help(monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(""))

    code = cli.main([])

    out = capsys.readouterr().out
    assert code == EXIT_OK
    assert "usage:" in out
    assert "menu" in out
    assert "mcasset 引导菜单" not in out


def test_menu_pipe_reads_to_end_and_keeps_last_code(
    repo: Path, work: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    capsys.readouterr()
    monkeypatch.setattr("sys.stdin", io.StringIO("\n2\n\n7\n\nn\n8\n\nn\n"))

    code = cli.main(["menu"])

    captured = capsys.readouterr()
    assert code == EXIT_USAGE
    assert "VERSION" in captured.out
    assert "将执行：mcasset clean" in captured.out
    assert "当前目录不是已检出的工作区" in captured.err
    assert not any(work.iterdir())


def test_menu_help_does_not_enter_menu(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _err = run(capsys, "menu", "--help")

    assert code == EXIT_OK
    assert "usage: mcasset menu" in out
    assert "mcasset 引导菜单" not in out
