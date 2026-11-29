"""版本号只有一个来源，镜像必须同步。

`pyproject.toml` 是唯一来源，`__init__.py` 的 `__version__` 是镜像；两者不一致
时，打包出的 wheel 与 `mcasset --version` 会各说各话。
"""

from __future__ import annotations

import pytest

import kit

pytestmark = pytest.mark.gate


def test_version_mirror_matches_pyproject() -> None:
    mismatch = kit.version_mismatch()
    assert mismatch is None, mismatch
