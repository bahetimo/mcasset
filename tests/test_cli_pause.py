"""独立可执行文件退出等待：控制台归属、四条触发条件与冻结入口。"""

from __future__ import annotations

import io
import os
from pathlib import Path

import pytest

from mcasset import cli
from mcasset.cli import pause
from mcasset.errors import EXIT_USAGE


class _Terminal(io.StringIO):
    """冒充终端：`isatty` 为真，读到结尾就返回空串。"""

    def isatty(self) -> bool:
        return True


class _Interrupted(_Terminal):
    """读到一半按了 Ctrl+C。"""

    def readline(self, *args: object, **kwargs: object) -> str:
        raise KeyboardInterrupt


def _hold(**overrides: object) -> tuple[bool, _Terminal]:
    """四项条件全满足的等待调用；用例只覆盖需要变的那一项。"""
    exe = str(Path("somewhere") / "mcasset.exe")
    stream = _Terminal()
    kwargs: dict[str, object] = {
        "stdin": stream,
        "stdout": _Terminal(),
        "frozen": True,
        "os_name": "nt",
        "console_images": [exe],
        "own": exe,
    }
    kwargs.update(overrides)
    return pause.hold(**kwargs), stream  # type: ignore[arg-type]


def test_holds_console_when_every_process_is_us(tmp_path: Path) -> None:
    exe = tmp_path / "mcasset.exe"
    assert pause.holds_console([str(exe), str(exe)], str(exe))


def test_holds_console_rejects_foreign_process(tmp_path: Path) -> None:
    exe = tmp_path / "mcasset.exe"
    shell = tmp_path / "pwsh.exe"
    assert not pause.holds_console([str(exe), str(shell)], str(exe))


def test_holds_console_rejects_empty_list(tmp_path: Path) -> None:
    assert not pause.holds_console([], str(tmp_path / "mcasset.exe"))


@pytest.mark.skipif(os.name != "nt", reason="大小写不敏感只在 Windows 上成立")
def test_holds_console_ignores_case(tmp_path: Path) -> None:
    exe = tmp_path / "mcasset.exe"
    assert pause.holds_console([str(exe).upper()], str(exe))


def test_should_hold_requires_all_four_conditions(tmp_path: Path) -> None:
    exe = str(tmp_path / "mcasset.exe")
    conditions: dict[str, object] = {
        "frozen": True,
        "os_name": "nt",
        "console_images": [exe],
        "own": exe,
        "stdin_tty": True,
        "stdout_tty": True,
    }
    assert pause.should_hold(**conditions)  # type: ignore[arg-type]
    for name, value in (
        ("frozen", False),
        ("os_name", "posix"),
        ("console_images", None),
        ("console_images", ["C:\\Windows\\System32\\cmd.exe"]),
        ("stdin_tty", False),
        ("stdout_tty", False),
    ):
        broken = dict(conditions, **{name: value})
        assert not pause.should_hold(**broken), name  # type: ignore[arg-type]


def test_hold_prints_prompt_once(capsys: pytest.CaptureFixture[str]) -> None:
    waited, stream = _hold()
    assert waited
    assert capsys.readouterr().out.count(pause.PROMPT) == 1
    assert stream.tell() == 0


def test_hold_survives_ctrl_c(capsys: pytest.CaptureFixture[str]) -> None:
    assert _hold(stdin=_Interrupted())[0]
    assert pause.PROMPT in capsys.readouterr().out


def test_hold_skips_when_not_frozen(capsys: pytest.CaptureFixture[str]) -> None:
    assert not _hold(frozen=False)[0]
    assert capsys.readouterr().out == ""


def test_entry_turns_system_exit_into_code(monkeypatch: pytest.MonkeyPatch) -> None:
    def stop() -> int:
        raise SystemExit(7)

    monkeypatch.setattr(cli, "main", stop)
    assert cli.entry() == 7


def test_entry_keeps_return_value(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "main", lambda: 0)
    assert cli.entry() == 0


def test_entry_maps_non_integer_exit_to_usage(monkeypatch: pytest.MonkeyPatch) -> None:
    def stop() -> int:
        raise SystemExit("参数错误")

    monkeypatch.setattr(cli, "main", stop)
    assert cli.entry() == EXIT_USAGE
