"""骨架冒烟测试：只验证入口与退出码约定，不涉及任何业务行为。

测试套件的核心是合成仓库工厂。
"""

from __future__ import annotations

import pytest

from mcasset import __version__
from mcasset.cli import main
from mcasset.errors import EXIT_BAD_REPO, McassetError


def test_help_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["--help"])
    assert excinfo.value.code == 0
    assert "usage" in capsys.readouterr().out


def test_version_prints_package_version(capsys: pytest.CaptureFixture[str]) -> None:
    """版本号必须与包元数据一致，且不混入 stderr。"""
    with pytest.raises(SystemExit) as excinfo:
        main(["--version"])
    assert excinfo.value.code == 0
    captured = capsys.readouterr()
    assert captured.out.strip() == f"mcasset {__version__}"
    assert captured.err == ""


def test_unknown_flag_exits_one(capsys: pytest.CaptureFixture[str]) -> None:
    """参数错误必须为 1，不得沿用 argparse 默认的 2。"""
    with pytest.raises(SystemExit) as excinfo:
        main(["--not-a-flag"])
    assert excinfo.value.code == 1
    assert "错误：" in capsys.readouterr().err


def test_error_renders_two_parts() -> None:
    """错误必须包含「发生了什么 + 下一步做什么」。"""
    err = McassetError(
        EXIT_BAD_REPO, "仓库缺少 assets/indexes 目录。", "请确认路径指向 .minecraft 根目录。"
    )
    assert (
        err.render() == "错误：仓库缺少 assets/indexes 目录。\n请确认路径指向 .minecraft 根目录。"
    )
    assert err.exit_code == 3
