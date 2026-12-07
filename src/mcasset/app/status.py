"""`status` 用例：报告当前工作区快照的版本与改动统计。

只读 `state.json` 与工作区资源，不读配置、扫描结果或清单缓存，也不访问仓库。
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from .. import paths, workspace
from ..errors import EXIT_USAGE, McassetError
from ..workspace.audit import audit


@dataclass(frozen=True)
class Request:
    show_all: bool = False


@dataclass(frozen=True)
class Result:
    root: str
    state: workspace.State
    report: workspace.Audit
    show_all: bool


def run(request: Request) -> Result:
    root = paths.normalize(os.getcwd())
    state = workspace.load_state(root)
    if state is None:
        if paths.is_dir(paths.join(root, workspace.STATE_DIR)):
            raise McassetError(
                EXIT_USAGE,
                "当前目录的检出未完成（存在 .mcasset/，但没有状态记录）。",
                "请重新执行 mcasset checkout <版本> 完成检出。",
            )
        raise McassetError(
            EXIT_USAGE,
            "当前目录不是已检出的工作区。",
            "请先执行 mcasset checkout <版本>。",
        )

    report = audit(state, root)
    return Result(root=root, state=state, report=report, show_all=request.show_all)
