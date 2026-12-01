"""文档与代码的关联必须仍然存在。

文档里写 `src/mcasset/repo.py`、`scan.py::scan` 这类引用，重构一改路径就失效，
而 markdown 渲染出来照样好看。`docs/spec/` 是当时实现计划的快照，允许保留旧
路径，因此不在扫描范围内。
"""

from __future__ import annotations

import pytest

import docs

pytestmark = pytest.mark.gate


def test_docs_reference_existing_code() -> None:
    offenders = docs.broken_doc_refs()
    assert not offenders, "文档引用了不存在的代码或链接：\n" + "\n".join(offenders)
