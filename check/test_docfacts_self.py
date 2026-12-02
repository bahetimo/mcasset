"""元测试：结构树与退出码的检查必须能抓到违规，合规样本不得误报。

与 `test_docs_self.py` 同一模式：检查逻辑在 `docfacts.py`，这里证明它真有
鉴别力。样本仓库按最小结构搭：五个包、一个模块、一份架构树与一份摘要树。
"""

from __future__ import annotations

from pathlib import Path

import pytest

import docfacts

pytestmark = pytest.mark.gate

PACKAGES = ("app", "cli", "manifest", "repo", "workspace")

FULL = [
    "src/mcasset/",
    "  a.py",
    "  materialize.py",
    "  app/",
    "  cli/",
    "  manifest/",
    "  repo/",
    "  workspace/",
    "check/",
    "  test_*.py",
    "docs/",
    "  README.md",
]

SUMMARY = [
    "src/mcasset/",
    "  app/",
    "  cli/",
    "  manifest/",
    "  repo/",
    "  workspace/",
    "  materialize.py",
    "docs/",
]


def _write(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _block(rows: list[str]) -> str:
    return "\n".join(["```", *rows, "```"])


def _arch(root: Path, rows: list[str]) -> None:
    _write(root, "docs/architecture.md", "# 架构\n\n## 4. 目录布局\n\n" + _block(rows) + "\n")


def _agents(root: Path, rows: list[str]) -> None:
    _write(root, "AGENTS.md", "# AGENTS\n\n### 目录结构\n\n" + _block(rows) + "\n")


def _scaffold(root: Path) -> None:
    for name in PACKAGES:
        (root / "src" / "mcasset" / name).mkdir(parents=True)
    _write(root, "src/mcasset/a.py", "")
    _write(root, "src/mcasset/materialize.py", "")
    _write(root, "check/test_x.py", "")
    _write(root, "docs/README.md", "# 文档\n")
    _arch(root, FULL)
    _agents(root, SUMMARY)


# --- 结构树：每条规则都要能报错 -------------------------------------------------


def test_listed_file_must_exist(tmp_path: Path) -> None:
    _scaffold(tmp_path)
    _arch(tmp_path, ["  gone.py", *FULL])
    assert docfacts.broken_doc_facts(tmp_path)


def test_full_tree_must_list_every_module(tmp_path: Path) -> None:
    _scaffold(tmp_path)
    _arch(tmp_path, [row for row in FULL if row != "  a.py"])
    assert docfacts.broken_doc_facts(tmp_path)


def test_summary_tree_must_list_packages(tmp_path: Path) -> None:
    _scaffold(tmp_path)
    _agents(tmp_path, [row for row in SUMMARY if row != "  workspace/"])
    assert docfacts.broken_doc_facts(tmp_path)


def test_wildcard_must_hit_something(tmp_path: Path) -> None:
    _scaffold(tmp_path)
    (tmp_path / "check/test_x.py").unlink()
    assert docfacts.broken_doc_facts(tmp_path)


def test_directory_and_file_on_one_line_is_rejected(tmp_path: Path) -> None:
    _scaffold(tmp_path)
    _arch(tmp_path, [row if row != "  cli/" else "  cli/ x.py" for row in FULL])
    assert docfacts.broken_doc_facts(tmp_path)


def test_ascii_description_is_unparseable(tmp_path: Path) -> None:
    _scaffold(tmp_path)
    _arch(tmp_path, [row if row != "  a.py" else "  a.py  python -m x" for row in FULL])
    assert docfacts.broken_doc_facts(tmp_path)


# --- 退出码：两侧必须一致 -------------------------------------------------------


def _exit_table(root: Path, codes: list[int]) -> None:
    rows = "\n".join(f"| {code} | 名称 | 场景 |" for code in codes)
    _write(
        root,
        "docs/contract/errors.md",
        "# 错误\n\n## 错误码\n\n| 码 | 名称 | 场景 |\n|---|---|---|\n" + rows + "\n",
    )


def test_undocumented_code_is_reported(tmp_path: Path) -> None:
    _scaffold(tmp_path)
    _write(tmp_path, "src/mcasset/errors.py", "EXIT_OK = 0\nEXIT_NEW = 12\n")
    _exit_table(tmp_path, [0])
    assert docfacts.broken_doc_facts(tmp_path)


def test_undefined_code_is_reported(tmp_path: Path) -> None:
    _scaffold(tmp_path)
    _write(tmp_path, "src/mcasset/errors.py", "EXIT_OK = 0\n")
    _exit_table(tmp_path, [0, 12])
    assert docfacts.broken_doc_facts(tmp_path)


# --- 反向：合规样本不许误报 -----------------------------------------------------


def test_clean_sample_has_no_offenders(tmp_path: Path) -> None:
    _scaffold(tmp_path)
    assert docfacts.broken_doc_facts(tmp_path) == []
