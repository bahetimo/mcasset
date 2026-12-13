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


@pytest.fixture(autouse=True)
def isolated_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """默认就把 `MCASSET_HOME` 指到临时目录。

    验收用例常常自己造仓库，漏了 `home` 夹具时配置会写进用户的默认目录——那既弄脏
    环境，又会让「未配置」类用例在别人的机器上失败。自动生效比逐个记得更可靠。
    """
    target = tmp_path / "home"
    monkeypatch.setenv("MCASSET_HOME", str(target))
    return target


@pytest.fixture
def repo(tmp_path: Path, home: Path) -> Path:
    return build_repo(tmp_path / "repo")


@pytest.fixture
def ws(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    target = tmp_path / "ws"
    target.mkdir()
    monkeypatch.chdir(target)
    return target
