"""工作区层：状态读写、目录判定与差异比对。

只碰工作区，不接触仓库——计划的输入是「目标集合」与「当前状态」，
目标条目只要求具备 hash / size / source 三个属性。
"""

from __future__ import annotations

from . import clean, compare, prune, ranges
from .audit import Audit
from .judge import MTIME_TOLERANCE, Physical, classify, content_count, physical, same_repo
from .model import (
    DirStatus,
    Plan,
    Record,
    ScopeSpec,
    State,
    TargetEntry,
    Write,
    invalid_paths,
)
from .plan import next_state, plan
from .store import (
    SCHEMA,
    STATE_DIR,
    STATE_NAME,
    differs,
    load_state,
    save_state,
    state_path,
)

__all__ = [
    "MTIME_TOLERANCE",
    "SCHEMA",
    "STATE_DIR",
    "STATE_NAME",
    "Audit",
    "DirStatus",
    "Physical",
    "Plan",
    "Record",
    "ScopeSpec",
    "State",
    "TargetEntry",
    "Write",
    "classify",
    "clean",
    "compare",
    "content_count",
    "differs",
    "invalid_paths",
    "load_state",
    "next_state",
    "physical",
    "plan",
    "prune",
    "ranges",
    "same_repo",
    "save_state",
    "state_path",
]
