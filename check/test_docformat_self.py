"""元测试：每条格式检查必须能抓到构造出的违规，合规样本不得误报。

与 `test_docs_self.py` 同一模式：检查逻辑在 `docformat.py`，这里证明它真有鉴别力。
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

import docformat

pytestmark = pytest.mark.gate


def _write(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _note(number: str = "S-01", status: str = "Active") -> str:
    return "\n".join(
        [
            "# 标题",
            "",
            f"- 编号：{number}",
            f"- 状态：{status}",
            "- 提出：2026-11-30",
            "- 关联：无",
            "",
            "## 已知事实",
            "",
            "## 当前猜想",
            "",
            "## 待验证",
            "",
            "## 结论",
            "",
            "（未解决）",
            "",
        ]
    )


def _registry(number: str, slug: str) -> str:
    return "\n".join(
        [
            "# docs/note",
            "",
            "## S 编号注册表",
            "",
            "| 编号 | slug | 标题 |",
            "|---|---|---|",
            f"| {number} | {slug} | 标题 |",
            "",
        ]
    )


def _status(head: str, changes: str = "") -> str:
    return "\n".join(
        [
            "# 任务状态",
            "",
            "## 任务",
            "",
            "## 开始前",
            "",
            f"- HEAD：{head}",
            "",
            "## 变更说明",
            "",
            changes,
            "## 结束后",
            "",
            f"- HEAD：{head}",
            "",
            "## 与规格/计划的偏差",
            "",
        ]
    )


def _spec(status: str, completion: str) -> str:
    return "\n".join(
        [
            "# x 实现规格（FR-01）",
            "",
            "- 轮次：2026-12-07",
            f"- 状态：{status}",
            "- 上位契约：无",
            "- 定位：测试样本。",
            "",
            "## 3. 本轮决策",
            "",
            "## 7. 测试清单",
            "",
            "## 10. 完成判据",
            "",
            completion,
            "",
        ]
    )


# --- 每条检查都要能报错 ---------------------------------------------------------


def test_note_missing_sections_is_reported(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "docs/note/Active/x.md",
        "# 标题\n\n- 编号：S-01\n- 状态：Active\n- 提出：2026-11-30\n- 关联：无\n\n## 已知事实\n",
    )
    assert docformat.broken_doc_formats(tmp_path)


def test_note_illegal_status_is_reported(tmp_path: Path) -> None:
    _write(tmp_path, "docs/note/Active/x.md", _note(status="Done"))
    assert docformat.broken_doc_formats(tmp_path)


def test_note_status_dir_mismatch_is_reported(tmp_path: Path) -> None:
    _write(tmp_path, "docs/note/Archive/x.md", _note(status="Archived"))
    assert docformat.broken_doc_formats(tmp_path)


def test_archived_note_needs_conclusion(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "docs/note/Archive/2026-12-01-x.md",
        _note(status="Archived").replace("（未解决）", ""),
    )
    assert docformat.broken_doc_formats(tmp_path)


def test_unregistered_note_is_reported(tmp_path: Path) -> None:
    _write(tmp_path, "docs/note/README.md", _registry("S-02", "y"))
    _write(tmp_path, "docs/note/Active/x.md", _note())
    assert docformat.broken_doc_formats(tmp_path)


def test_orphan_registry_entry_is_reported(tmp_path: Path) -> None:
    _write(tmp_path, "docs/note/README.md", _registry("S-01", "x"))
    assert docformat.broken_doc_formats(tmp_path)


def test_spec_missing_required_is_reported(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "docs/spec/x.md",
        "\n".join(
            [
                "# x 实现规格",
                "",
                "- 轮次：2026-11-30",
                "- 状态：待实现",
                "- 上位契约：无",
                "- 定位：无",
                "",
                "## 3. 本轮决策",
                "",
                "## 7. 测试清单",
                "",
            ]
        ),
    )
    assert docformat.broken_doc_formats(tmp_path)


def test_implemented_spec_with_unchecked_criterion_is_reported(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "docs/spec/x.md",
        _spec("已实现", "- [ ] 真实仓库冒烟完成。"),
    )
    assert any("未勾选项" in item for item in docformat.spec_lifecycle(tmp_path))


def test_completed_spec_must_be_archived(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "docs/spec/x.md",
        _spec("已实现", "- [x] 真实仓库冒烟完成。"),
    )
    assert any("应移入" in item for item in docformat.spec_lifecycle(tmp_path))


def test_pending_spec_is_allowed_in_root(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "docs/spec/x.md",
        _spec("待实现", "- [ ] 尚未开始。"),
    )
    assert docformat.spec_lifecycle(tmp_path) == []


def test_archived_spec_needs_archive_note(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "docs/spec/archive/x.md",
        _spec("已实现", "- [x] 已完成。"),
    )
    assert any("缺少归档说明" in item for item in docformat.spec_lifecycle(tmp_path))


def test_archived_spec_with_note_is_allowed(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "docs/spec/archive/x.md",
        _spec("已实现", "- [x] 已完成。") + "\n- 归档说明：2026-12-07 起归入 archive/。\n",
    )
    assert docformat.spec_lifecycle(tmp_path) == []


def test_archived_spec_keeps_historical_unchecked_criterion(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "docs/spec/archive/x.md",
        _spec("已实现", "- [ ] 当时未单独执行。")
        + "\n- 归档说明：2026-12-07 起归入 archive/；完成判据中的未勾项保留原状。\n",
    )
    assert docformat.spec_lifecycle(tmp_path) == []


def test_archived_unchecked_criterion_needs_history_mark(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "docs/spec/archive/x.md",
        _spec("已实现", "- [ ] 当时未单独执行。") + "\n- 归档说明：2026-12-07 起归入 archive/。\n",
    )
    assert any("需在归档说明中标注" in item for item in docformat.spec_lifecycle(tmp_path))


def test_status_missing_section_is_reported(tmp_path: Path) -> None:
    _write(tmp_path, "docs/STATUS.md", "# 任务状态\n\n## 任务\n\n## 开始前\n\n- HEAD：abc1234\n")
    assert docformat.broken_doc_formats(tmp_path)


def test_contract_manifest_missing_file_is_reported(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "docs/contract/README.md",
        "# 契约\n\n## 契约文件清单\n\n| 文件 | 内容 |\n|---|---|\n| [`x.md`](x.md) | 说明 |\n",
    )
    assert docformat.broken_doc_formats(tmp_path)


def test_docs_map_missing_entry_is_reported(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "docs/README.md",
        "# 文档\n\n## 文档地图\n\n| 文件 | 内容 |\n|---|---|\n"
        "| [`requirement.md`](requirement.md) | 需求 |\n",
    )
    _write(tmp_path, "docs/requirement.md", "# 需求\n")
    _write(tmp_path, "docs/decisions.md", "# 决策\n")
    assert docformat.broken_doc_formats(tmp_path)


def test_status_unknown_commit_is_reported(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(
        ["git", "-C", str(tmp_path), "commit", "-q", "--allow-empty", "-m", "init"],
        check=True,
        env={
            **os.environ,
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@t",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@t",
        },
    )
    changes = "| 提交 | 变更 |\n|---|---|\n| `fffffff` | 说明 |\n"
    _write(tmp_path, "docs/STATUS.md", _status("deadbee", changes))
    assert docformat.broken_doc_formats(tmp_path)


# --- 反向：合规样本不许误报 -----------------------------------------------------


def test_clean_sample_has_no_offenders(tmp_path: Path) -> None:
    _write(tmp_path, "docs/note/README.md", _registry("S-01", "x"))
    _write(tmp_path, "docs/note/Active/x.md", _note())
    _write(tmp_path, "docs/STATUS.md", _status("abc1234"))
    assert docformat.broken_doc_formats(tmp_path) == []
