"""结构约束：依赖方向与单文件规模。

只写在文档里的分层会腐化——「新命令图省事直接 import repo」这类捷径靠人工 review
挡不住。这里按 AST 扫导入，违反即失败。

命令层的规则（`cli/` 不导入领域包、`app/` 不认 argparse）随用例层抽取一并加入，
在那之前本文件只检查领域层与基础层之间的方向。
"""

from __future__ import annotations

import ast
import importlib.util
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src" / "mcasset"

BASE = {"paths", "errors", "order", "text", "clock", "jsonfile", "settings"}

# 领域层内部允许的方向：manifest 生成清单要读仓库，物化要同时读仓库与写工作区
ALLOWED = {
    "repo": {"repo"} | BASE,
    "manifest": {"manifest", "repo"} | BASE,
    "workspace": {"workspace"} | BASE,
    "materialize": {"materialize", "repo", "workspace"} | BASE,
}


def _modules() -> list[Path]:
    return sorted(path for path in SRC.rglob("*.py") if "__pycache__" not in path.parts)


def _layer(path: Path) -> str:
    """文件所属的层；顶层单文件模块直接返回文件名。"""
    parts = path.relative_to(SRC).with_suffix("").parts
    return parts[0]


def _imports(path: Path) -> set[str]:
    """把文件里所有导入解析成 `mcasset.<层>` 形式的层名集合。"""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    parents = path.relative_to(SRC).with_suffix("").parts[:-1]
    package = "mcasset" + ("." + ".".join(parents) if parents else "")
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("mcasset."):
                    found.add(alias.name.split(".")[1])
        if isinstance(node, ast.ImportFrom):
            if node.level:
                base = importlib.util.resolve_name("." * node.level + (node.module or ""), package)
            else:
                base = node.module or ""
            candidates = [base]
            if node.level and not node.module:
                candidates = [f"{base}.{alias.name}" for alias in node.names]
            for name in candidates:
                if name.startswith("mcasset."):
                    found.add(name.split(".")[1])
    return found


@pytest.mark.parametrize("path", _modules(), ids=lambda p: str(p.relative_to(SRC)))
def test_file_size_under_limit(path: Path) -> None:
    lines = len(path.read_text(encoding="utf-8").splitlines())
    assert lines <= 250, f"{path.relative_to(SRC)} 有 {lines} 行，超过 250 行上限"


CHECKED = set(ALLOWED) | BASE

# 命令层与入口的规则随用例层抽取一并加入。在那之前也要显式登记：
# 若靠「不在白名单就跳过」，新增的顶层模块会默认不受检查，规则形同虚设。
PENDING = {"cli", "__main__", "__init__"}


def _checked_modules() -> list[Path]:
    """命令层与入口暂不参与：`cli/` 仍在直接调用领域包，规则随用例层抽取一并加入。"""
    return [path for path in _modules() if _layer(path) in CHECKED]


def test_every_module_has_a_layer_rule() -> None:
    """每个模块要么有依赖规则，要么在待并入清单里，不允许无声地逃过检查。"""
    unknown = {_layer(path) for path in _modules()} - CHECKED - PENDING
    assert not unknown, f"这些模块没有登记依赖规则：{sorted(unknown)}"


@pytest.mark.parametrize("path", _checked_modules(), ids=lambda p: str(p.relative_to(SRC)))
def test_dependency_direction(path: Path) -> None:
    layer = _layer(path)
    allowed = ALLOWED.get(layer, BASE)
    illegal = _imports(path) - allowed
    assert not illegal, (
        f"{path.relative_to(SRC)}（{layer} 层）导入了 {sorted(illegal)}；"
        f"允许的范围是 {sorted(allowed)}"
    )
