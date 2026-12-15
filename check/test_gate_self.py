"""元测试：每条检查必须能抓到构造出的违规。

检查本身也会写错。结构检查曾用「层名在白名单里」过滤，新增顶层模块直接跳过，
而当时 306 条断言全绿。这里对每个检查函数喂一个违规样本，断言它确实返回违规；
同时喂一个合规样本，断言它确实不报——两边都测，检查才不是摆设。
"""

from __future__ import annotations

from pathlib import Path

import pytest

import kit

pytestmark = pytest.mark.gate


def _write(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


# --- 每条检查都要能报错 ---------------------------------------------------------


def test_private_imports_detects_violation(tmp_path: Path) -> None:
    _write(tmp_path, "a.py", "from .b import _secret\n")
    _write(tmp_path, "b.py", "_secret = 1\n")
    assert kit.private_imports(tmp_path)


def test_prints_in_cli_detects_violation(tmp_path: Path) -> None:
    _write(tmp_path, "cli/render/x.py", 'print("x")\n')
    _write(tmp_path, "cli/parser.py", 'print("x")\n')
    _write(tmp_path, "cli/commands/x.py", 'print("x")\n')
    offenders = kit.prints_in_cli(tmp_path)
    assert len(offenders) == 3
    assert any("cli/render/x.py:1 直接 print" in item for item in offenders)


def test_prints_in_cli_allows_console_and_non_cli(tmp_path: Path) -> None:
    _write(tmp_path, "cli/console.py", 'print("x")\n')
    _write(tmp_path, "cli/parser.py", "parser.print_help()\n")
    _write(tmp_path, "app/x.py", 'print("x")\n')
    assert kit.prints_in_cli(tmp_path) == []


def test_command_module_gaps_detects_missing_modules(tmp_path: Path) -> None:
    _write(tmp_path, "cli/parser.py", 'subs.add_parser("sample")\n')
    offenders = kit.command_module_gaps(tmp_path)
    assert len(offenders) == 2
    assert any("sample" in item and "app/sample.py" in item for item in offenders)
    assert any("sample" in item and "cli/render/sample.py" in item for item in offenders)


def test_command_module_gaps_accepts_complete_command(tmp_path: Path) -> None:
    _write(tmp_path, "cli/parser.py", 'subs.add_parser("sample")\n')
    _write(tmp_path, "app/sample.py", "")
    _write(tmp_path, "cli/render/sample.py", "")
    assert kit.command_module_gaps(tmp_path) == []


def test_command_module_gaps_exempts_menu(tmp_path: Path) -> None:
    _write(tmp_path, "cli/parser.py", 'subs.add_parser("menu")\n')
    assert kit.command_module_gaps(tmp_path) == []


def test_command_module_gaps_rejects_non_literal(tmp_path: Path) -> None:
    _write(tmp_path, "cli/parser.py", 'NAME = "sample"\nsubs.add_parser(NAME)\n')
    assert kit.command_module_gaps(tmp_path)


def test_command_module_gaps_reports_missing_parser(tmp_path: Path) -> None:
    assert kit.command_module_gaps(tmp_path)


def test_numbered_references_detects_violation(tmp_path: Path) -> None:
    _write(tmp_path, "a.py", '"""按 4.3 判定缓存是否失效。"""\n')
    assert kit.numbered_references(tmp_path)


def test_duplicate_literals_detects_violation(tmp_path: Path) -> None:
    _write(tmp_path, "a.py", 'FIRST = "assets/minecraft/"\n')
    _write(tmp_path, "b.py", 'SECOND = "assets/minecraft/"\n')
    assert kit.duplicate_literals(tmp_path)


def test_version_divergence_is_reported(tmp_path: Path) -> None:
    _write(tmp_path, "pyproject.toml", '[project]\nversion = "0.2.0"\n')
    _write(tmp_path, "src/mcasset/__init__.py", '__version__ = "0.1.0"\n')
    assert kit.version_mismatch(tmp_path)


# --- 反向：合规样本不许误报 -----------------------------------------------------


def test_clean_sample_has_no_offenders(tmp_path: Path) -> None:
    _write(tmp_path, "src/mcasset/a.py", '"""加载资源。"""\n\nPREFIX = "assets/minecraft/"\n')
    _write(tmp_path, "pyproject.toml", '[project]\nversion = "0.1.0"\n')
    _write(tmp_path, "src/mcasset/__init__.py", '__version__ = "0.1.0"\n')
    _write(tmp_path, "cli/parser.py", "def build_parser():\n    pass\n")

    assert kit.private_imports(tmp_path) == []
    assert kit.prints_in_cli(tmp_path) == []
    assert kit.command_module_gaps(tmp_path) == []
    assert kit.numbered_references(tmp_path) == []
    assert kit.duplicate_literals(tmp_path) == []
    assert kit.version_mismatch(tmp_path) is None
