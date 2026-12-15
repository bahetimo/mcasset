"""结构约束：依赖方向、封装边界与单文件规模。

只写在文档里的分层会腐化——「新命令图省事直接 import repo」这类捷径靠人工 review
挡不住。这里按 AST 扫导入，违反即失败。

命令层只能看见用例层：它把参数变成请求、把结果渲染成文本，不需要知道仓库怎么读。
"""

from __future__ import annotations

import ast
import importlib.util
from pathlib import Path

import pytest

import kit

pytestmark = pytest.mark.gate

SRC = kit.SRC

# `__version__` 来自包根的 `__init__.py`：纯元数据叶子，不含逻辑，各层可读
BASE = {
    "__version__",
    "paths",
    "errors",
    "order",
    "text",
    "walk",
    "clock",
    "jsonfile",
    "settings",
    "pathsafety",
    "progress",
}

# 领域层内部允许的方向：manifest 生成清单要读仓库，物化要同时读仓库与写工作区
ALLOWED = {
    "cli": {"cli", "app"} | BASE,
    "app": {"app", "repo", "manifest", "workspace", "materialize"} | BASE,
    "__main__": {"cli"},
    "repo": {"repo"} | BASE,
    "manifest": {"manifest", "repo"} | BASE,
    "workspace": {"workspace"} | BASE,
    "materialize": {"materialize", "repo", "workspace"} | BASE,
}


def _modules() -> list[Path]:
    return kit.sources()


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


def test_app_does_not_know_argparse() -> None:
    """用例层不写屏、不认识命令行：它收请求、吐结果。"""
    offenders = []
    for path in _modules():
        if _layer(path) != "app":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import) and any(a.name == "argparse" for a in node.names):
                offenders.append(path.name)
            if isinstance(node, ast.ImportFrom) and node.module == "argparse":
                offenders.append(path.name)
    assert not offenders, f"用例层导入了 argparse：{offenders}"


def test_no_private_cross_module_imports() -> None:
    """同包内也不许导入下划线名字：名字带下划线就是实现细节。

    重构时 `plan` 直接导入 `judge._physical`，两个模块被迫同步演化；这类耦合
    不会被依赖方向的规则拦住，因为它们在同一个包里。
    """
    offenders = kit.private_imports()
    assert not offenders, "导入了别的模块的私有名字：\n" + "\n".join(offenders)


def test_cli_does_not_print_directly() -> None:
    """除 console.py 外，cli/ 的输出统一走 console。

    直接 print 会让「哪条消息进 stdout、哪条进 stderr」散在调用点，
    补上「警告：」前缀这类格式也无从统一。
    """
    offenders = kit.prints_in_cli()
    assert not offenders, "cli/ 下除 console.py 外直接 print：\n" + "\n".join(offenders)


def test_commands_have_app_and_render_modules() -> None:
    """parser 注册的每个非 menu 子命令都要有 app 与 render 模块。"""
    offenders = kit.command_module_gaps()
    assert not offenders, "命令文件结构不完整：\n" + "\n".join(offenders)
