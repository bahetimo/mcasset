"""验收用例调用 CLI 的方式：把 `SystemExit` 也算成退出码。

`cli.main` 走的是真实入口，参数错误会以 `SystemExit` 结束；验收要的是「进程退出码」，
所以两者都收成同一个返回值，用例才能只比对数字。
"""

from __future__ import annotations

import pytest

from mcasset import cli


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    try:
        code = cli.main(list(argv))
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 1
    captured = capsys.readouterr()
    return code, captured.out, captured.err
