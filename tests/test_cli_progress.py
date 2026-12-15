"""实时进度的端到端行为：默认进度条、`--progress` 明细、失败清理与参数范围。"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from helpers.repo_factory import RepoFactory
from mcasset import cli, manifest, progress
from mcasset.app import checkout as checkout_use_case
from mcasset.errors import EXIT_CORRUPT, EXIT_OK, EXIT_PARTIAL, EXIT_USAGE
from mcasset.text import size_text

VERSION = "1.20.1"
INDEX = "5"
OBJECTS = {"minecraft/textures/block/stone.png": b"stone"}
JAR_FILES = {
    "assets/minecraft/lang/zh_cn.json": b'{"a":1}',
    "assets/minecraft/sounds/a.ogg": b"sound-a",
    "assets/minecraft/textures/block/dirt.png": b"dirt",
}
ITEMS = [
    ("assets/minecraft/lang/zh_cn.json", 7),
    ("assets/minecraft/sounds/a.ogg", 7),
    ("assets/minecraft/textures/block/dirt.png", 4),
    ("assets/minecraft/textures/block/stone.png", 5),
]
TOTAL_BYTES = 23


def _build_repo(tmp_path: Path) -> Path:
    return (
        RepoFactory(tmp_path / "repo")
        .add_index(INDEX, OBJECTS)
        .add_instance("Vanilla", client_version=VERSION, index=INDEX, jar_files=JAR_FILES)
        .build()
    )


def _run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    try:
        code = cli.main(list(argv))
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else EXIT_USAGE
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def _work(tmp_path: Path, name: str, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / name
    root.mkdir()
    monkeypatch.chdir(root)
    return root


def _expected_detail(label: str, action: str) -> list[str]:
    lines = [f"[{label}] 开始：4 个，共 {size_text(TOTAL_BYTES)}"]
    used = 0
    for done, (path, size) in enumerate(ITEMS, 1):
        used += size
        percent = used * 100 // TOTAL_BYTES
        if percent >= 100:
            percent = 99
        lines.append(
            f"[{label}] {done}/4 ({percent}%) {size_text(used)}/{size_text(TOTAL_BYTES)} "
            f"{action} {path}"
        )
    lines.append(f"[{label}] 完成：4/4 (100%) {size_text(TOTAL_BYTES)}/{size_text(TOTAL_BYTES)}")
    return lines


class _TtyStub:
    def __init__(self, fail: BaseException | None = None) -> None:
        self.writes: list[str] = []
        self.flushes = 0
        self.fail = fail

    def isatty(self) -> bool:
        return True

    def write(self, text: str) -> int:
        if self.fail is not None:
            raise self.fail
        self.writes.append(text)
        return len(text)

    def flush(self) -> None:
        self.flushes += 1


@pytest.fixture
def repo(tmp_path: Path, home: Path) -> Path:
    del home
    return _build_repo(tmp_path)


def test_progress_flag_help_and_rejection(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(capsys, "cfg", str(repo))[0] == EXIT_OK
    for command in ("checkout", "export", "clean", "verify"):
        with pytest.raises(SystemExit) as stopped:
            cli.main([command, "--help"])
        assert stopped.value.code == 0
        assert "--progress" in capsys.readouterr().out

    _work(tmp_path, "ws", monkeypatch)
    for argv in (
        ["cfg", "--progress"],
        ["list", "--progress"],
        ["diff", VERSION, "--progress"],
        ["status", "--progress"],
    ):
        code, out, err = _run(capsys, *argv)
        assert code == EXIT_USAGE
        assert out == ""
        assert "错误：" in err and "--progress" in err


def test_non_tty_default_bar_is_silent(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(capsys, "cfg", str(repo))[0] == EXIT_OK
    root = _work(tmp_path, "ws", monkeypatch)

    code, out, err = _run(capsys, "checkout", VERSION)

    assert code == EXIT_OK
    assert err == ""
    assert "\r" not in out and "\r" not in err
    assert "写入文件" not in out and "写入文件" not in err
    assert (root / ITEMS[0][0]).is_file()


def test_default_bar_tty_format_and_clear(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(capsys, "cfg", str(repo))[0] == EXIT_OK
    _work(tmp_path, "ws", monkeypatch)
    stub = _TtyStub()
    monkeypatch.setattr(sys, "stderr", stub)

    code = cli.main(["checkout", VERSION])
    captured = capsys.readouterr()

    assert code == EXIT_OK
    assert "\r" not in captured.out
    text = "".join(stub.writes)
    assert "写入文件" in text
    assert "100%" in text and "23 B/23 B" in text
    assert "[" in text and "#" in text
    assert "\n" not in text
    assert stub.writes[-1].strip("\r ") == ""
    assert stub.writes[-1].startswith("\r") and stub.writes[-1].endswith("\r")


def test_checkout_progress_detail_and_failure(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(capsys, "cfg", str(repo))[0] == EXIT_OK
    root = _work(tmp_path, "ws", monkeypatch)

    code, out, err = _run(capsys, "checkout", VERSION, "--progress")

    assert code == EXIT_OK
    assert "已检出 4 个文件" in out
    assert "写入文件" not in out
    assert err == "\n".join(_expected_detail("写入文件", "写入")) + "\n"
    assert all((root / path).is_file() for path, _ in ITEMS)

    other = _work(tmp_path, "ws2", monkeypatch)
    target = other / "assets/minecraft/sounds/a.ogg"
    target.mkdir(parents=True)
    code, _out, err = _run(capsys, "checkout", VERSION, "--adopt", "--progress")

    assert code == EXIT_PARTIAL
    progress_lines = [line for line in err.splitlines() if line.startswith("[写入文件]")]
    assert progress_lines == [
        "[写入文件] 开始：4 个，共 23 B",
        "[写入文件] 1/4 (30%) 7 B/23 B 写入 assets/minecraft/lang/zh_cn.json",
    ]


def test_checkout_failure_clears_default_bar(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(capsys, "cfg", str(repo))[0] == EXIT_OK
    root = _work(tmp_path, "ws", monkeypatch)
    (root / "assets/minecraft/sounds/a.ogg").mkdir(parents=True)
    stub = _TtyStub()
    monkeypatch.setattr(sys, "stderr", stub)

    code = cli.main(["checkout", VERSION, "--adopt"])
    capsys.readouterr()

    assert code == EXIT_PARTIAL
    progress = [text for text in stub.writes if text.startswith("\r")]
    assert progress
    assert all("100%" not in text for text in progress)
    assert progress[-1].strip("\r ") == ""
    assert any("错误：" in text for text in stub.writes)


def test_export_progress_detail_repo_and_workspace(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(capsys, "cfg", str(repo))[0] == EXIT_OK
    root = _work(tmp_path, "ws", monkeypatch)

    code, _out, err = _run(capsys, "export", VERSION, "--progress")
    assert code == EXIT_OK
    assert err == "\n".join(_expected_detail("导出 ZIP", "打包")) + "\n"

    root = _work(tmp_path, "ws2", monkeypatch)
    assert _run(capsys, "checkout", VERSION)[0] == EXIT_OK
    code, _out, err = _run(capsys, "export", "--progress", "--output", "ws.zip")
    assert code == EXIT_OK
    assert err == "\n".join(_expected_detail("导出 ZIP", "打包")) + "\n"
    assert (root / "ws.zip").is_file()


def test_clean_progress_detail(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(capsys, "cfg", str(repo))[0] == EXIT_OK
    _work(tmp_path, "ws", monkeypatch)
    assert _run(capsys, "checkout", VERSION)[0] == EXIT_OK

    code, out, err = _run(capsys, "clean", "--progress")

    assert code == EXIT_OK
    assert "已删除 4 个" in out
    assert err == "\n".join(_expected_detail("删除文件", "删除")) + "\n"


def test_verify_progress_detail_single_and_total(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(capsys, "cfg", str(repo))[0] == EXIT_OK
    _work(tmp_path, "ws", monkeypatch)
    assert _run(capsys, "checkout", VERSION)[0] == EXIT_OK

    code, _out, err = _run(capsys, "verify", VERSION, "--progress")
    assert code == EXIT_OK
    assert err == "\n".join(_expected_detail("校验 1.20.1", "校验")) + "\n"

    cache = Path(manifest.manifest_dir())
    cache.mkdir(parents=True, exist_ok=True)
    (cache / "bad.json").write_text("{", encoding="utf-8")
    code, out, err = _run(capsys, "verify", "--total", "--progress")

    assert code == EXIT_CORRUPT
    assert "bad：无法读取" in out
    assert err.startswith("\n".join(_expected_detail("校验 1.20.1", "校验")) + "\n")
    assert "错误：1 份清单无法读取。" in err


def test_dry_run_and_computation_have_no_progress(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(capsys, "cfg", str(repo))[0] == EXIT_OK
    _work(tmp_path, "ws", monkeypatch)

    for argv in (
        ["checkout", VERSION, "--dry-run", "--progress"],
        ["checkout", VERSION, "--dry-run", "--rebuild", "--progress"],
    ):
        code, _out, err = _run(capsys, *argv)
        assert code == EXIT_OK
        assert err == ""

    assert _run(capsys, "checkout", VERSION)[0] == EXIT_OK
    for argv in (
        ["checkout", VERSION, "--dry-run", "--progress"],
        ["export", "--dry-run", "--progress"],
        ["export", VERSION, "--dry-run", "--progress"],
        ["clean", "--dry-run", "--progress"],
    ):
        code, _out, err = _run(capsys, *argv)
        assert code == EXIT_OK
        assert err == ""


def test_stderr_failure_does_not_change_result(
    repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert _run(capsys, "cfg", str(repo))[0] == EXIT_OK
    cases = [
        (OSError("closed"), []),
        (UnicodeEncodeError("gbk", "进度", 0, 1, "bad"), []),
        (OSError("closed"), ["--progress"]),
        (UnicodeEncodeError("gbk", "进度", 0, 1, "bad"), ["--progress"]),
    ]
    for index, (failure, extra) in enumerate(cases):
        root = _work(tmp_path, f"ws{index}", monkeypatch)
        stub = _TtyStub(fail=failure)
        monkeypatch.setattr(sys, "stderr", stub)

        code = cli.main(["checkout", VERSION, *extra])
        captured = capsys.readouterr()

        assert code == EXIT_OK
        assert "已检出 4 个文件" in captured.out
        assert all((root / path).is_file() for path, _ in ITEMS)
        assert stub.writes == []


def test_progress_detail_on_tty_has_no_bar(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(capsys, "cfg", str(repo))[0] == EXIT_OK
    _work(tmp_path, "ws", monkeypatch)
    stub = _TtyStub()
    monkeypatch.setattr(sys, "stderr", stub)

    code = cli.main(["checkout", VERSION, "--progress"])
    captured = capsys.readouterr()

    assert code == EXIT_OK
    text = "".join(stub.writes)
    assert "\r" not in text
    assert "[写入文件] 开始：4 个，共 23 B\n" in text
    assert "[写入文件] 完成：4/4 (100%) 23 B/23 B\n" in text
    assert "已检出 4 个文件" in captured.out


def _bar_event() -> progress.ProgressEvent:
    return progress.ProgressEvent(
        kind="start",
        label="写入文件",
        action="写入",
        done=0,
        total=1,
        bytes_done=0,
        bytes_total=1,
    )


def test_unexpected_exception_clears_default_bar(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fake(_request: object, *, on_progress=None) -> None:
        assert on_progress is not None
        on_progress(_bar_event())
        raise RuntimeError("boom")

    monkeypatch.setattr(checkout_use_case, "run", fake)
    stub = _TtyStub()
    monkeypatch.setattr(sys, "stderr", stub)

    code = cli.main(["checkout", VERSION])
    capsys.readouterr()

    assert code == 1
    painted = [text for text in stub.writes if text.startswith("\r")]
    assert len(painted) == 2
    assert painted[-1].strip("\r ") == ""
    assert all("\n" not in text for text in painted)


def test_keyboard_interrupt_clears_default_bar(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fake(_request: object, *, on_progress=None) -> None:
        assert on_progress is not None
        on_progress(_bar_event())
        raise KeyboardInterrupt

    monkeypatch.setattr(checkout_use_case, "run", fake)
    stub = _TtyStub()
    monkeypatch.setattr(sys, "stderr", stub)

    with pytest.raises(KeyboardInterrupt):
        cli.main(["checkout", VERSION])
    capsys.readouterr()

    painted = [text for text in stub.writes if text.startswith("\r")]
    assert len(painted) == 2
    assert painted[-1].strip("\r ") == ""
    assert all("\n" not in text for text in painted)
