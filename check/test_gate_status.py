"""push 门禁里的 STATUS 收口核对：结束后 HEAD 必须是收口提交。

收口流程决定了这条检查的形状：写 STATUS 时还不知道自己的提交哈希，
所以先提交占位，再提交一个只回填哈希的提交（amend 会丢弃占位提交，
使回填值失去父提交身份）。占位、哈希不存在、哈希过期，都必须被挡下。
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

import gate

pytestmark = pytest.mark.gate


def _git(tmp_path: Path, *args: str) -> str:
    run = subprocess.run(
        ["git", "-C", str(tmp_path), *args],
        capture_output=True,
        text=True,
        check=False,
        env={
            **os.environ,
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@t",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@t",
        },
    )
    assert run.returncode == 0, run.stderr
    return run.stdout.strip()


def _init(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "commit", "-q", "--allow-empty", "-m", "init")


def _status(head: str) -> str:
    return "\n".join(
        [
            "# 任务状态",
            "",
            "## 任务",
            "",
            "## 开始前",
            "",
            "- HEAD：abc1234",
            "",
            "## 变更说明",
            "",
            "## 结束后",
            "",
            f"- HEAD：{head}",
            "",
            "## 与规格/计划的偏差",
            "",
        ]
    )


def _commit_status(tmp_path: Path, head: str) -> str:
    status = tmp_path / "docs" / "STATUS.md"
    status.parent.mkdir(parents=True, exist_ok=True)
    status.write_text(_status(head), encoding="utf-8")
    _git(tmp_path, "add", "docs/STATUS.md")
    _git(tmp_path, "commit", "-q", "-m", "status")
    return _git(tmp_path, "rev-parse", "HEAD")


def test_placeholder_head_is_rejected(tmp_path: Path) -> None:
    _init(tmp_path)
    _commit_status(tmp_path, "本文件所在提交，占位")
    assert gate.status_closure(tmp_path)


def test_unknown_hash_is_rejected(tmp_path: Path) -> None:
    _init(tmp_path)
    _commit_status(tmp_path, "deadbee")
    assert gate.status_closure(tmp_path)


def test_stale_hash_is_rejected(tmp_path: Path) -> None:
    _init(tmp_path)
    first = _git(tmp_path, "rev-parse", "HEAD")
    _git(tmp_path, "commit", "-q", "--allow-empty", "-m", "between")
    _commit_status(tmp_path, "本文件所在提交")
    (tmp_path / "docs" / "STATUS.md").write_text(_status(first), encoding="utf-8")
    assert gate.status_closure(tmp_path)


def test_closed_status_is_accepted(tmp_path: Path) -> None:
    """模拟真实收口流程：占位提交后，再提交一个只回填哈希的提交。"""
    _init(tmp_path)
    placeholder = _commit_status(tmp_path, "本文件所在提交")
    (tmp_path / "docs" / "STATUS.md").write_text(_status(placeholder[:7]), encoding="utf-8")
    _git(tmp_path, "add", "docs/STATUS.md")
    _git(tmp_path, "commit", "-q", "-m", "fill")
    assert gate.status_closure(tmp_path) == []


def test_root_commit_without_parent_is_not_accepted(tmp_path: Path) -> None:
    """父提交取不到时不能参与比较：空串会让任何哈希都通过。"""
    _init(tmp_path)
    older = _git(tmp_path, "rev-parse", "HEAD")
    _git(tmp_path, "checkout", "-q", "--orphan", "stateless")
    _commit_status(tmp_path, older[:7])
    problems = gate.status_closure(tmp_path)
    assert problems
    assert "没有父提交" in problems[0]
