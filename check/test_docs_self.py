"""元测试：每条文档检查必须能抓到构造出的违规，合规样本不得误报。

与 `test_gate_self.py` 同一模式：检查逻辑在 `docs.py`，这里证明它真有鉴别力。
"""

from __future__ import annotations

from pathlib import Path

import pytest

import docs

pytestmark = pytest.mark.gate


def _write(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


# --- 每条检查都要能报错 ---------------------------------------------------------


def test_missing_module_is_reported(tmp_path: Path) -> None:
    _write(tmp_path, "docs/architecture.md", "见 `src/mcasset/gone.py`。\n")
    assert docs.broken_doc_refs(tmp_path)


def test_missing_symbol_is_reported(tmp_path: Path) -> None:
    _write(tmp_path, "src/mcasset/x.py", "def here() -> None: ...\n")
    _write(tmp_path, "docs/architecture.md", "见 `src/mcasset/x.py::absent`。\n")
    assert docs.broken_doc_refs(tmp_path)


def test_broken_link_is_reported(tmp_path: Path) -> None:
    _write(tmp_path, "docs/architecture.md", "[x](missing.md)\n")
    assert docs.broken_doc_refs(tmp_path)


# --- 反向：合规样本不许误报 -----------------------------------------------------


def test_clean_sample_has_no_offenders(tmp_path: Path) -> None:
    _write(tmp_path, "src/mcasset/a.py", '"""加载资源。"""\n\nPREFIX = "assets/minecraft/"\n')
    _write(tmp_path, "docs/architecture.md", "见 `src/mcasset/a.py::PREFIX`。\n")
    assert docs.broken_doc_refs(tmp_path) == []


def test_historical_spec_is_not_scanned(tmp_path: Path) -> None:
    """`docs/spec/` 是当时实现计划的快照，引用旧路径不算失效。"""
    _write(tmp_path, "docs/spec/old.md", "见 `src/mcasset/vanish.py`。\n")
    assert docs.broken_doc_refs(tmp_path) == []
