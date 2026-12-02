"""目录树与退出码表必须与代码事实一致。

文档说「代码长这样」，重构一改文件或加一个退出码，markdown 渲染出来照样好看。
`docfacts` 把两边的集合对上；场景描述是否属实仍靠评审。
"""

from __future__ import annotations

import pytest

import docfacts

pytestmark = pytest.mark.gate


def test_docs_match_code_facts() -> None:
    offenders = docfacts.broken_doc_facts()
    assert not offenders, "文档与代码事实不一致：\n" + "\n".join(offenders)
