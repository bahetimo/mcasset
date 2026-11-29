"""注释与 docstring 的规范。

AGENTS.md 约定：注释只说明代码做什么、为什么，不写「见规格 x.y」「AC-xx」
这类引用——契约一改编号就过期，代码本身不会。
"""

from __future__ import annotations

import pytest

import kit

pytestmark = pytest.mark.gate


def test_comments_do_not_reference_contract_numbers() -> None:
    offenders = kit.numbered_references()
    assert not offenders, "注释或 docstring 引用了契约编号：\n" + "\n".join(offenders)
