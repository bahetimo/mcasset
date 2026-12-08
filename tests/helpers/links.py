"""测试用的链接创建：Windows 用 junction，其他平台用符号链接。

创建失败时跳过用例，而不是让整个测试套件依赖管理员权限。
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest


def dir_link(link: Path, target: Path) -> None:
    """创建指向目录的链接；link 必须不存在。"""
    link.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        result = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(target)],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            pytest.skip(f"当前环境不允许创建 junction：{result.stderr.strip()}")
        return
    try:
        os.symlink(target, link, target_is_directory=True)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"当前环境不允许创建目录符号链接：{exc}")


def file_link(link: Path, target: Path) -> None:
    """创建指向文件的链接；link 必须不存在。"""
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.symlink(target, link)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"当前环境不允许创建文件符号链接：{exc}")
