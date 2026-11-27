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
