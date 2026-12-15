"""进度基础模块与命令层进度渲染器的单元行为。"""

from __future__ import annotations

import sys
from typing import Literal

import pytest

from mcasset import progress
from mcasset.cli import console
from mcasset.cli import progress as view

Kind = Literal["start", "item", "finish"]


def _event(
    kind: Kind,
    *,
    label: str = "写入文件",
    action: str = "写入",
    done: int = 0,
    total: int = 2,
    bytes_done: int = 0,
    bytes_total: int = 16,
    path: str | None = None,
) -> progress.ProgressEvent:
    return progress.ProgressEvent(
        kind=kind,
        label=label,
        action=action,
        done=done,
        total=total,
        bytes_done=bytes_done,
        bytes_total=bytes_total,
        path=path,
    )


def test_tracker_emits_start_items_and_finish() -> None:
    seen: list[progress.ProgressEvent] = []
    tracker = progress.Tracker(
        seen.append,
        label=progress.STAGE_WRITE,
        action=progress.ACTION_WRITE,
        total=2,
        bytes_total=10,
    )
    tracker.start()
    tracker.item("a", 4)
    tracker.item("b", 6)
    tracker.finish()

    assert [event.kind for event in seen] == ["start", "item", "item", "finish"]
    assert [event.done for event in seen] == [0, 1, 2, 2]
    assert [event.bytes_done for event in seen] == [0, 4, 10, 10]
    assert [event.path for event in seen] == [None, "a", "b", None]
    assert all(event.total == 2 and event.bytes_total == 10 for event in seen)
    assert all(event.label == "写入文件" and event.action == "写入" for event in seen)


def test_tracker_is_silent_without_callback_or_items() -> None:
    plain = progress.Tracker(None, label="写入文件", action="写入", total=3, bytes_total=9)
    assert not plain.active
    plain.start()
    plain.item("a", 1)
    plain.finish()

    seen: list[progress.ProgressEvent] = []
    empty = progress.Tracker(seen.append, label="写入文件", action="写入", total=0, bytes_total=0)
    assert not empty.active
    empty.start()
    empty.item("a", 1)
    empty.finish()
    assert seen == []


def test_detail_lines_include_stage_counts_bytes_and_action(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    writes: list[str] = []
    monkeypatch.setattr(console, "write_progress", lambda text: writes.append(text) or True)
    detail = view.Detail()
    detail(_event("start", total=2, bytes_total=16))
    detail(_event("item", done=1, bytes_done=8, bytes_total=16, path="assets/a"))
    detail(_event("finish", done=2, bytes_done=16, bytes_total=16))
    detail.close()

    assert writes == [
        "[写入文件] 开始：2 个，共 16 B\n",
        "[写入文件] 1/2 (50%) 8 B/16 B 写入 assets/a\n",
        "[写入文件] 完成：2/2 (100%) 16 B/16 B\n",
    ]
    assert all("\r" not in line for line in writes)


def test_detail_uses_count_percent_when_bytes_total_is_zero(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    writes: list[str] = []
    monkeypatch.setattr(console, "write_progress", lambda text: writes.append(text) or True)
    detail = view.Detail()
    detail(_event("start", total=4, bytes_total=0))
    detail(_event("item", done=1, total=4, bytes_done=0, bytes_total=0, path="assets/a"))
    detail(_event("item", done=4, total=4, bytes_done=0, bytes_total=0, path="assets/d"))
    detail(_event("finish", done=4, total=4, bytes_done=0, bytes_total=0))

    assert writes[1].startswith("[写入文件] 1/4 (25%) 0 B/0 B 写入 assets/a\n")
    assert "(99%)" in writes[2]
    assert "完成：4/4 (100%) 0 B/0 B" in writes[3]


def test_detail_disables_after_stream_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def failing(text: str) -> bool:
        calls.append(text)
        return False

    monkeypatch.setattr(console, "write_progress", failing)
    detail = view.Detail()
    detail(_event("start"))
    detail(_event("finish"))
    detail.close()

    assert len(calls) == 1


def _patch_paint(monkeypatch: pytest.MonkeyPatch, writes: list[str], clears: list[int]) -> None:
    monkeypatch.setattr(console, "write_progress", lambda text: writes.append(text) or True)
    monkeypatch.setattr(console, "clear_progress", lambda width: clears.append(width) or True)


def _bar(clock_values: list[float], width: int = 80) -> view.Bar:
    times = iter(clock_values)
    return view.Bar(clock=lambda: next(times), width=lambda: width)


def test_bar_formats_fields_and_clears(monkeypatch: pytest.MonkeyPatch) -> None:
    writes: list[str] = []
    clears: list[int] = []
    _patch_paint(monkeypatch, writes, clears)
    bar = _bar([0.0, 0.2, 0.3])

    bar(_event("start", total=2, bytes_total=16))
    bar(_event("item", done=1, bytes_done=8, bytes_total=16, path="assets/a"))
    bar(_event("finish", done=2, bytes_done=16, bytes_total=16))
    bar.close()
    bar.close()

    assert writes[0].startswith("\r")
    assert "写入文件 0/2 0% 0 B/16 B [" in writes[0]
    assert "写入文件 1/2 50% 8 B/16 B [##########..........]" in writes[1]
    assert "写入文件 2/2 100% 16 B/16 B [####################]" in writes[2]
    assert len(clears) == 1
    assert clears[0] > 0
    assert all("\n" not in text for text in writes)


def test_bar_throttles_item_updates_but_keeps_transitions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    writes: list[str] = []
    clears: list[int] = []
    _patch_paint(monkeypatch, writes, clears)
    bar = _bar([0.0, 0.05, 0.15, 0.16, 0.17])

    bar(_event("start"))
    bar(_event("item", done=1, bytes_done=4))
    bar(_event("item", done=2, bytes_done=8))
    bar(_event("finish", done=2, bytes_done=16))
    bar.close()

    rendered = [text for text in writes]
    assert "0/2 0%" in rendered[0]
    assert "2/2 50%" in rendered[1]
    assert "2/2 100%" in rendered[2]
    assert len(rendered) == 3


def test_bar_zero_bytes_omits_volume_and_caps_before_finish(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    writes: list[str] = []
    clears: list[int] = []
    _patch_paint(monkeypatch, writes, clears)
    bar = _bar([0.0, 0.1, 0.2, 0.3])

    bar(_event("start", total=4, bytes_total=0))
    bar(_event("item", done=1, total=4, bytes_total=0))
    bar(_event("item", done=4, total=4, bytes_total=0))
    bar(_event("finish", done=4, total=4, bytes_total=0))

    assert "B" not in writes[0].replace("写入文件", "")
    assert "1/4 25%" in writes[1]
    assert "4/4 99%" in writes[2]
    assert "4/4 100%" in writes[3]
    assert "B" not in writes[3].replace("写入文件", "")

    writes.clear()
    bar2 = _bar([0.0, 0.2, 0.3])
    bar2(_event("start", total=2, bytes_total=16))
    bar2(_event("item", done=1, bytes_done=16, bytes_total=16))
    bar2(_event("finish", done=2, bytes_done=16, bytes_total=16))
    assert "1/2 99%" in writes[1]


def test_bar_narrow_width_shrinks_then_drops_fill(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    writes: list[str] = []
    clears: list[int] = []
    _patch_paint(monkeypatch, writes, clears)
    narrow = _bar([0.0], width=40)
    narrow(_event("item", done=1, bytes_done=8, bytes_total=16, path="a"))
    line = writes[0]
    start = line.index("[")
    assert len(line) - start - 2 == 12

    writes.clear()
    tiny = _bar([0.0], width=28)
    tiny(_event("item", done=1, bytes_done=8, bytes_total=16, path="a"))
    assert "[" not in writes[0]
    assert "写入文件 1/2 50%" in writes[0]


def test_bar_disables_on_write_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    clears: list[int] = []
    monkeypatch.setattr(console, "write_progress", lambda text: calls.append(text) and False)
    monkeypatch.setattr(console, "clear_progress", lambda width: clears.append(width) or True)
    bar = view.Bar(clock=lambda: 0.0, width=lambda: 80)

    bar(_event("start"))
    bar(_event("finish"))
    bar.close()

    assert len(calls) == 1
    assert clears == []


def test_make_selects_renderer(monkeypatch: pytest.MonkeyPatch) -> None:
    writes: list[str] = []
    monkeypatch.setattr(console, "write_progress", lambda text: writes.append(text) or True)
    monkeypatch.setattr(console, "clear_progress", lambda width: True)

    monkeypatch.setattr(console, "stderr_is_tty", lambda: False)
    silent = view.make(detailed=False)
    silent(_event("start"))
    silent.close()
    assert writes == []

    detailed = view.make(detailed=True)
    detailed(_event("start"))
    assert writes and writes[0].startswith("[写入文件] 开始")
    assert "\r" not in writes[0]

    writes.clear()
    monkeypatch.setattr(console, "stderr_is_tty", lambda: True)
    bar = view.make(detailed=False)
    bar(_event("start"))
    bar.close()
    assert writes and writes[0].startswith("\r")


class _BrokenStream:
    def __init__(self, *, tty: bool = True) -> None:
        self.tty = tty

    def write(self, text: str) -> int:
        raise UnicodeEncodeError("gbk", "进度", 0, 1, "bad")

    def flush(self) -> None:
        return None

    def isatty(self) -> bool:
        return self.tty


class _RaisingTtyStream(_BrokenStream):
    def write(self, text: str) -> int:
        return len(text)

    def flush(self) -> None:
        return None

    def isatty(self) -> bool:
        raise OSError("no tty")


def test_console_progress_primitives_swallow_stream_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "stderr", _BrokenStream())
    assert console.write_progress("x") is False
    assert console.clear_progress(3) is False
    assert console.stderr_is_tty() is True

    monkeypatch.setattr(sys, "stderr", _RaisingTtyStream())
    assert console.write_progress("x") is True
    assert console.stderr_is_tty() is False

    monkeypatch.setattr(sys, "stderr", None)
    assert console.write_progress("x") is False
    assert console.stderr_is_tty() is False


class _GoodStream:
    def __init__(self) -> None:
        self.writes: list[str] = []
        self.flushes = 0
        self.tty = True

    def write(self, text: str) -> int:
        self.writes.append(text)
        return len(text)

    def flush(self) -> None:
        self.flushes += 1

    def isatty(self) -> bool:
        return self.tty


def test_console_progress_writes_and_flushes(monkeypatch: pytest.MonkeyPatch) -> None:
    stream = _GoodStream()
    monkeypatch.setattr(sys, "stderr", stream)
    assert console.write_progress("abc") is True
    assert console.clear_progress(2) is True
    assert console.stderr_is_tty() is True
    assert stream.writes == ["abc", "\r  \r"]
    assert stream.flushes == 2
