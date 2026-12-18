"""pytest 公共夹具。"""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """把 `MCASSET_HOME` 指向临时目录，避免读写用户真实配置。"""
    target = tmp_path / "home"
    monkeypatch.setenv("MCASSET_HOME", str(target))
    return target


@pytest.fixture
def case_insensitive_fs(tmp_path: Path) -> bool:
    """当前临时目录所在文件系统是否不区分大小写。"""
    probe = tmp_path / "case-probe.txt"
    probe.write_text("probe", encoding="utf-8")
    return (tmp_path / "CASE-PROBE.TXT").exists()
