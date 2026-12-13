"""验收用例的公共夹具：一套固定的合成仓库与工作区。

判据在 `docs/acceptance.md`，逐条结果在 `docs/acceptance-ledger.md`。用例名只描述行为，
不写 AC 编号——编号与用例的对应关系只存在于台账。
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from helpers.acceptance_repo import build_repo


@pytest.fixture
def repo(tmp_path: Path, home: Path) -> Path:
    return build_repo(tmp_path / "repo")


@pytest.fixture
def ws(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    target = tmp_path / "ws"
    target.mkdir()
    monkeypatch.chdir(target)
    return target
