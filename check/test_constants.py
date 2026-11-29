"""路径类字面量不允许在多个文件里各定义一次。

同一个路径写两遍，改一处忘一处就会分叉——重构时 `assets/minecraft/` 在清单层
出现过两份来源，靠人工比对才发现。
"""

from __future__ import annotations

import pytest

import kit

pytestmark = pytest.mark.gate


def test_path_literals_are_not_duplicated() -> None:
    offenders = kit.duplicate_literals()
    assert not offenders, "同一个路径字面量有多处定义：\n" + "\n".join(offenders)
