"""台账检查的鉴别力：每条规则都要有能把它打红的构造样本。

没有这些样本，全绿只说明解析器写得对，不说明它真的在挡东西。
"""

from __future__ import annotations

from pathlib import Path

import pytest

import acceptance

pytestmark = pytest.mark.gate

BASE = """# 验收基线

## 验收标准

| 编号 | 验收项 | 方法 | 通过判据 |
|---|---|---|---|
| AC-01 | 一 | 方法 | 判据 |
| AC-02 | 二 | 方法 | 判据 |
| AC-03 | 三 | 方法 | 判据 |
"""

HEAD = """# 验收台账

| 编号 | 结论 | 类型 | 引用 | 复核提交 | 环境与备注 |
|---|---|---|---|---|---|
"""

SAMPLE = """def test_one():
    assert True


def test_two():
    assert True


def test_three():
    assert True
"""

FAILING = """def test_broken():
    assert False
"""

SKIPPING = """import pytest


def test_skipped():
    pytest.skip("故意跳过")
"""


def row(
    label: str = "AC-01",
    conclusion: str = "通过",
    kind: str = "auto",
    refs: str = "tests/test_sample.py::test_one",
    commit: str = "0" * 7,
    note: str = "Windows / 3.10 / 2026-12-13",
) -> str:
    return f"| {label} | {conclusion} | {kind} | {refs} | {commit} | {note} |\n"


def tail() -> str:
    return row("AC-02", refs="tests/test_sample.py::test_two") + row(
        "AC-03", refs="tests/test_sample.py::test_three"
    )


def good_rows() -> str:
    return row("AC-01") + tail()


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "acceptance.md").write_text(BASE, encoding="utf-8")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_sample.py").write_text(SAMPLE, encoding="utf-8")
    (tmp_path / "tests" / "test_failing.py").write_text(FAILING, encoding="utf-8")
    (tmp_path / "tests" / "test_skipping.py").write_text(SKIPPING, encoding="utf-8")
    return tmp_path


def write(root: Path, first: str) -> None:
    (root / "docs" / "acceptance-ledger.md").write_text(HEAD + first + tail(), encoding="utf-8")


def shape(root: Path, **kwargs: bool) -> list[str]:
    options = {"verify_refs": False, "verify_commits": False}
    options.update(kwargs)
    return acceptance.shape_problems(root, **options)


def test_valid_ledger_is_green(tree: Path) -> None:
    (tree / "docs" / "acceptance-ledger.md").write_text(HEAD + good_rows(), encoding="utf-8")
    assert shape(tree, verify_refs=True) == []


def test_missing_row_is_reported(tree: Path) -> None:
    (tree / "docs" / "acceptance-ledger.md").write_text(
        HEAD + row("AC-01") + row("AC-02"), encoding="utf-8"
    )
    problems = shape(tree)
    assert any("台账缺少：AC-03" in item for item in problems), problems


def test_extra_row_is_reported(tree: Path) -> None:
    (tree / "docs" / "acceptance-ledger.md").write_text(
        HEAD + good_rows() + row("AC-09"), encoding="utf-8"
    )
    problems = shape(tree)
    assert any("台账多出：AC-09" in item for item in problems), problems


def test_duplicate_row_is_reported(tree: Path) -> None:
    write(tree, row("AC-01") + row("AC-01"))
    problems = shape(tree)
    assert any("重复编号" in item for item in problems), problems


def test_split_tables_are_rejected(tree: Path) -> None:
    second = "### 另一组\n\n| 编号 | 验收项 | 方法 | 通过判据 |\n|---|---|---|---|"
    split = BASE.replace(
        "| AC-03 | 三 | 方法 | 判据 |", "| AC-03 | 三 | 方法 | 判据 |\n\n" + second
    )
    (tree / "docs" / "acceptance.md").write_text(split, encoding="utf-8")
    write(tree, row("AC-01"))
    problems = shape(tree)
    assert any("必须恰好 1 张" in item for item in problems), problems


def test_bad_conclusion_is_rejected(tree: Path) -> None:
    write(tree, row("AC-01", conclusion="大概通过"))
    problems = shape(tree)
    assert any("结论" in item for item in problems), problems


def test_bad_kind_is_rejected(tree: Path) -> None:
    write(tree, row("AC-01", kind="manual"))
    problems = shape(tree)
    assert any("类型" in item for item in problems), problems


def test_auto_without_reference_is_rejected(tree: Path) -> None:
    write(tree, row("AC-01", refs=""))
    problems = shape(tree)
    assert any("必须给出用例引用" in item for item in problems), problems


def test_real_with_reference_is_rejected(tree: Path) -> None:
    note = "方法：跑了一遍；实测：40/40；仅本地：要真实仓库"
    write(tree, row("AC-01", kind="real", refs="tests/test_sample.py::test_one", note=note))
    problems = shape(tree)
    assert any("引用必须留空" in item for item in problems), problems


def test_real_without_local_reason_is_rejected(tree: Path) -> None:
    write(tree, row("AC-01", kind="real", refs="", note="方法：跑了一遍；实测：40/40"))
    problems = shape(tree)
    assert any("仅本地：" in item for item in problems), problems


def test_approximate_without_note_is_rejected(tree: Path) -> None:
    write(tree, row("AC-01", conclusion="近似"))
    problems = shape(tree)
    assert any("近似：" in item for item in problems), problems


def test_unverified_needs_reason(tree: Path) -> None:
    write(tree, row("AC-01", conclusion="未验证", refs="", note="待跑：随便写的"))
    problems = shape(tree)
    assert any("待跑原因" in item for item in problems), problems


def test_unverified_auto_may_wait_for_its_case(tree: Path) -> None:
    write(tree, row("AC-01", conclusion="未验证", refs="", note="待跑：用例未落地"))
    assert shape(tree) == []


def test_unknown_node_is_reported(tree: Path) -> None:
    write(tree, row("AC-01", refs="tests/test_sample.py::test_absent"))
    problems = shape(tree, verify_refs=True)
    assert any("引用收集不到" in item for item in problems), problems


def test_unknown_commit_is_reported() -> None:
    assert not acceptance.is_ancestor(acceptance.ROOT, "0" * 40)


def test_unfinished_row_blocks_a_release(tree: Path) -> None:
    write(tree, row("AC-01", conclusion="未验证", refs="", note="待跑：缺交互"))
    assert acceptance.execute(tree) == 1


def test_failing_case_turns_the_row_red(tree: Path) -> None:
    write(tree, row("AC-01", refs="tests/test_failing.py::test_broken"))
    assert acceptance.execute(tree) == 1


def test_skipped_case_is_not_a_pass(tree: Path) -> None:
    write(tree, row("AC-01", refs="tests/test_skipping.py::test_skipped"))
    assert acceptance.execute(tree) == 1
