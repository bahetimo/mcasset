"""文档模板必须仍然被遵守。

note / spec / STATUS 有固定骨架与状态取值；contract/README 的清单与 docs/README
的地图必须和实际文件双向一致。历史归档目录不参与检查。
"""

from __future__ import annotations

import pytest

import docformat

pytestmark = pytest.mark.gate


def test_docs_follow_their_templates() -> None:
    offenders = docformat.broken_doc_formats()
    assert not offenders, "文档不符合模板或登记不一致：\n" + "\n".join(offenders)
