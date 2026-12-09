"""入口输出流：非控制台固定 UTF-8，控制台保持终端编码。

中文 Windows 的默认 locale 是 cp936；管道与重定向若按 locale 编码，按 UTF-8 读的
一方会看到乱码，GBK 编不了的字符还会直接抛异常。这里用最小替身验证分支，
不依赖测试进程本身的编码设置。
"""

from __future__ import annotations

import io
import sys

import pytest

from mcasset.cli import console


class _Stub:
    """最小流替身：记录是否被要求改编码。"""

    def __init__(self, tty: bool) -> None:
        self.tty = tty
        self.encoding = "gbk"
        self.attempts = 0

    def isatty(self) -> bool:
        return self.tty

    def reconfigure(self, **kwargs: str) -> None:
        self.attempts += 1
        self.encoding = kwargs["encoding"]


def _install(monkeypatch: pytest.MonkeyPatch, out: object, err: object) -> None:
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", err)


def test_pipe_streams_become_utf8(monkeypatch: pytest.MonkeyPatch) -> None:
    out, err = _Stub(False), _Stub(False)
    _install(monkeypatch, out, err)
    console.prepare_streams()
    assert out.encoding == "utf-8"
    assert err.encoding == "utf-8"
    assert out.attempts == 1
    assert err.attempts == 1


def test_console_streams_are_left_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    out, err = _Stub(True), _Stub(True)
    _install(monkeypatch, out, err)
    console.prepare_streams()
    assert out.attempts == 0
    assert err.attempts == 0
    assert out.encoding == "gbk"


def test_missing_streams_are_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    """打包成 windowed 程序时 stdout 可能为 None，不能因此崩掉入口。"""
    _install(monkeypatch, None, None)
    console.prepare_streams()


def test_real_wrapper_pipe_switches_encoding(monkeypatch: pytest.MonkeyPatch) -> None:
    """真实 TextIOWrapper 走一遍：gbk 的管道流会被改成 utf-8。"""
    out = io.TextIOWrapper(io.BytesIO(), encoding="gbk")
    err = io.TextIOWrapper(io.BytesIO(), encoding="gbk")
    _install(monkeypatch, out, err)
    console.prepare_streams()
    assert out.encoding == "utf-8"
    assert err.encoding == "utf-8"
