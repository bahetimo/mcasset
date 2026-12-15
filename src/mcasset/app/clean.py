"""`clean` 用例：读状态、判路径、归类、执行。

顺序由契约固定：路径校验排在任何删除之前——`clean` 不可逆，不能删到一半才发现
某条记录指向工作区之外。`.mcasset/` 最后删，它是「哪些文件是工具写的」唯一凭据。
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass

from .. import paths, progress, workspace
from ..errors import EXIT_CORRUPT, EXIT_USAGE, McassetError
from ..workspace.clean import (
    Cleaning,
    MarkerOutcome,
    check_containment,
    classify,
    execute,
    remove_marker,
)


@dataclass(frozen=True)
class Request:
    force: bool = False
    dry_run: bool = False
    show_all: bool = False


@dataclass(frozen=True)
class Result:
    root: str
    state: workspace.State | None
    cleaning: Cleaning | None
    marker: MarkerOutcome | None
    residual: bool
    dry_run: bool
    show_all: bool
    elapsed: float


def run(request: Request, *, on_progress: progress.ProgressCallback | None = None) -> Result:
    started = time.perf_counter()
    root = paths.normalize(os.getcwd())
    if not paths.is_dir(paths.join(root, workspace.STATE_DIR)):
        raise McassetError(
            EXIT_USAGE,
            "当前目录不是已检出的工作区。",
            "没有可清理的快照；如需清空目录，请手工删除。",
        )

    state = workspace.load_state(root)
    if state is None:
        return Result(
            root=root,
            state=None,
            cleaning=None,
            marker=remove_marker(root, dry_run=request.dry_run),
            residual=True,
            dry_run=request.dry_run,
            show_all=request.show_all,
            elapsed=time.perf_counter() - started,
        )

    bad = workspace.invalid_paths(state.files)
    if bad:
        raise McassetError(
            EXIT_CORRUPT,
            f"状态记录的路径 {bad[0]} 不在工作区内。",
            "状态文件可能已损坏；本次未删除任何文件。删除 .mcasset/ 后可手工清理并重新检出。",
        )

    cleaning = classify(root, state, force=request.force)
    check_containment(cleaning)
    if request.dry_run:
        marker = remove_marker(root, dry_run=True)
    else:
        execute(cleaning, on_progress=on_progress)
        marker = remove_marker(root)

    return Result(
        root=root,
        state=state,
        cleaning=cleaning,
        marker=marker,
        residual=False,
        dry_run=request.dry_run,
        show_all=request.show_all,
        elapsed=time.perf_counter() - started,
    )
