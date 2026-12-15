"""`verify` 命令：参数 → 请求 → 用例 → 渲染 → 退出码。"""

from __future__ import annotations

import argparse

from ...app import verify as use_case
from ...app.verify_model import Request
from ...errors import EXIT_CORRUPT, EXIT_PARTIAL, EXIT_SCHEMA_TOO_NEW, McassetError
from .. import progress
from ..render import verify as render

_UNREADABLE_HINT = "请修复或删除对应的清单缓存后重试；来源 jar 无法打开的，先补全或重新下载该版本。"


def run(args: argparse.Namespace) -> int:
    request = Request(version=args.version, total=args.total, show_all=args.all)
    renderer = progress.make(detailed=args.progress)
    try:
        result = use_case.run(request, on_progress=renderer)
    finally:
        renderer.close()
    render.report(result)
    if result.exit_code in (EXIT_SCHEMA_TOO_NEW, EXIT_CORRUPT, EXIT_PARTIAL):
        raise McassetError(
            result.exit_code,
            f"{result.unreadable} 份清单无法读取。",
            _UNREADABLE_HINT,
        )
    return result.exit_code
