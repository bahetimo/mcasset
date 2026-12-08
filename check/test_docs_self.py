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


def test_missing_anchor_is_reported(tmp_path: Path) -> None:
    _write(tmp_path, "docs/architecture.md", "[x](#absent)\n")
    assert docs.broken_doc_refs(tmp_path)


def test_missing_title_is_reported(tmp_path: Path) -> None:
    _write(tmp_path, "docs/other.md", "## 存在\n")
    _write(tmp_path, "docs/architecture.md", "见 `other.md` 的「不存在」。\n")
    assert docs.broken_doc_refs(tmp_path)


def test_undefined_label_is_reported(tmp_path: Path) -> None:
    _write(tmp_path, "docs/architecture.md", "见 AC-99。\n")
    assert docs.broken_doc_refs(tmp_path)


def test_label_defined_in_acceptance_is_recognized(tmp_path: Path) -> None:
    """acceptance 是 AC/NFR/FR 的定义源；定义存在时引用不算悬空。"""
    _write(
        tmp_path,
        "docs/acceptance.md",
        "# 验收\n\n| 编号 | 验收项 |\n|---|---|\n| AC-01 | 配置 |\n",
    )
    _write(tmp_path, "docs/architecture.md", "见 AC-01。\n")
    assert docs.stale_labels(tmp_path) == []


def test_contract_number_ref_is_reported(tmp_path: Path) -> None:
    _write(tmp_path, "docs/contract/x.md", "见 2.1。\n")
    assert docs.broken_doc_refs(tmp_path)


def test_missing_numbered_section_is_reported(tmp_path: Path) -> None:
    _write(tmp_path, "docs/other.md", "## 1 范围\n\n见 9。\n")
    assert docs.broken_doc_refs(tmp_path)


# --- 反向：合规样本不许误报 -----------------------------------------------------


def test_clean_sample_has_no_offenders(tmp_path: Path) -> None:
    _write(tmp_path, "src/mcasset/a.py", '"""加载资源。"""\n\nPREFIX = "assets/minecraft/"\n')
    _write(tmp_path, "docs/architecture.md", "见 `src/mcasset/a.py::PREFIX`。\n")
    assert docs.broken_doc_refs(tmp_path) == []


def test_historical_docs_are_not_scanned(tmp_path: Path) -> None:
    """历史归档是当时的记录，引用旧路径不算失效。"""
    _write(tmp_path, "docs/spec/archive/old.md", "见 `src/mcasset/vanish.py`。\n")
    _write(tmp_path, "docs/note/Archive/2026-01-01-old.md", "见 `src/mcasset/vanish.py`。\n")
    _write(tmp_path, "docs/note/Rejected/old.md", "见 `src/mcasset/vanish.py`。\n")
    assert docs.broken_doc_refs(tmp_path) == []


def test_current_doc_is_scanned(tmp_path: Path) -> None:
    """排除列表之外的现行文档默认受检。"""
    _write(tmp_path, "docs/other.md", "见 `src/mcasset/vanish.py`。\n")
    assert docs.broken_doc_refs(tmp_path)
