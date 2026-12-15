"""检查用的公共工具。

每个检查都写成「输入项目根，返回违规描述列表」：`test_*.py` 只断言列表为空，
`test_gate_self.py` 用构造样本断言它确实会返回违规。检查逻辑因此也是被测对象，
而不是「只在测试里写一遍、永远为真」的断言。
"""

from __future__ import annotations

import ast
import re
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "mcasset"

# --- 收集 ---------------------------------------------------------------------


def sources(root: Path | None = None) -> list[Path]:
    """根目录下全部 .py，跳过缓存目录。"""
    base = SRC if root is None else root
    return sorted(path for path in base.rglob("*.py") if "__pycache__" not in path.parts)


def tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def displayed(path: Path, base: Path) -> str:
    try:
        return path.relative_to(base).as_posix()
    except ValueError:
        return path.name


def top_level_names(path: Path) -> set[str]:
    """模块顶层的函数、类与赋值名。"""
    names: set[str] = set()
    for node in tree(path).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            names.update(target.id for target in node.targets if isinstance(target, ast.Name))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
    return names


def comments_and_docstrings(path: Path) -> list[tuple[int, str]]:
    """注释与各级 docstring，返回 `(行号, 文本)`。"""
    items: list[tuple[int, str]] = []
    with path.open("rb") as handle:
        for token in tokenize.tokenize(handle.readline):
            if token.type == tokenize.COMMENT:
                items.append((token.start[0], token.string))
    for node in ast.walk(tree(path)):
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            text = ast.get_docstring(node, clean=False)
            if text:
                items.append((node.lineno, text))
        elif isinstance(node, ast.Module):
            text = ast.get_docstring(node, clean=False)
            if text:
                items.append((1, text))
    return items


# --- 封装边界 -------------------------------------------------------------------


def private_imports(root: Path | None = None) -> list[str]:
    """跨模块导入下划线名字。同包内也算：名字带下划线就是实现细节。"""
    base = SRC if root is None else root
    offenders: list[str] = []
    for path in sources(base):
        for node in ast.walk(tree(path)):
            if not isinstance(node, ast.ImportFrom):
                continue
            for alias in node.names:
                if alias.name.startswith("_") and not alias.name.startswith("__"):
                    offenders.append(f"{displayed(path, base)}:{node.lineno} 导入 {alias.name}")
    return offenders


def prints_in_cli(root: Path | None = None) -> list[str]:
    """`cli/` 下除 `console.py` 外不允许直接 print：输出经 console 分流。

    目录不存在时返回空列表，便于元测试用小样本走同一条路径。
    """
    base = SRC if root is None else root
    target = base / "cli"
    if not target.is_dir():
        return []
    offenders: list[str] = []
    for path in sources(target):
        if path.relative_to(target) == Path("console.py"):
            continue
        for node in ast.walk(tree(path)):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "print"
            ):
                offenders.append(f"{displayed(path, base)}:{node.lineno} 直接 print")
    return offenders


CLI_ONLY_COMMANDS = {"menu"}


def _add_parser_names(path: Path) -> tuple[set[str], list[str]]:
    """从 parser.py 的 add_parser 调用提取字面量命令名，并报告无法提取的调用。"""
    names: set[str] = set()
    problems: list[str] = []
    for node in ast.walk(tree(path)):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            continue
        if node.func.attr != "add_parser":
            continue
        candidate: ast.expr | None = node.args[0] if node.args else None
        if candidate is None:
            candidate = next((kw.value for kw in node.keywords if kw.arg == "name"), None)
        if (
            isinstance(candidate, ast.Constant)
            and isinstance(candidate.value, str)
            and candidate.value
        ):
            names.add(candidate.value)
        else:
            problems.append(f"cli/parser.py:{node.lineno} 无法从 add_parser 提取字面量命令名")
    return names, problems


def command_module_gaps(root: Path | None = None) -> list[str]:
    """parser 注册的每个子命令（menu 例外）都要有 app/<命令>.py 与 cli/render/<命令>.py。"""
    base = SRC if root is None else root
    parser = base / "cli" / "parser.py"
    if not parser.is_file():
        return ["缺少 cli/parser.py，无法检查命令结构"]
    names, offenders = _add_parser_names(parser)
    for name in sorted(names):
        if name in CLI_ONLY_COMMANDS:
            continue
        for relative in (f"app/{name}.py", f"cli/render/{name}.py"):
            if not (base / relative).is_file():
                offenders.append(f'子命令 "{name}" 缺少 {relative}')
    return offenders


# --- 注释规范 -------------------------------------------------------------------


REFERENCE = re.compile(r"(?:按|见|参见)\s*\d+(?:\.\d+)+")
LABEL = re.compile(r"\b(?:AC|NFR|FR|NG|Q|R|A|D)-\d+\b")


def numbered_references(root: Path | None = None) -> list[str]:
    """注释与 docstring 里引用契约编号。契约一改编号就过期，代码本身不会。"""
    base = SRC if root is None else root
    offenders: list[str] = []
    for path in sources(base):
        for line, text in comments_and_docstrings(path):
            if REFERENCE.search(text) or LABEL.search(text):
                offenders.append(f"{displayed(path, base)}:{line}  {text.strip()[:60]}")
    return offenders


# --- 重复定义 -------------------------------------------------------------------

PATHLIKE = re.compile(r"[/\\.]")


def path_literals(root: Path | None = None) -> dict[str, list[str]]:
    """模块级 `NAME = "字面量"` 里的路径类字符串，值为键，`文件:变量` 为值。"""
    base = SRC if root is None else root
    found: dict[str, list[str]] = {}
    for path in sources(base):
        for node in tree(path).body:
            if isinstance(node, ast.Assign):
                targets = [item for item in node.targets if isinstance(item, ast.Name)]
                value = node.value
            elif (
                isinstance(node, ast.AnnAssign)
                and isinstance(node.target, ast.Name)
                and node.value is not None
            ):
                targets, value = [node.target], node.value
            else:
                continue
            if not isinstance(value, ast.Constant) or not isinstance(value.value, str):
                continue
            text = value.value
            if len(text) < 6 or not PATHLIKE.search(text):
                continue
            for target in targets:
                found.setdefault(text, []).append(f"{displayed(path, base)}:{target.id}")
    return found


def duplicate_literals(root: Path | None = None) -> list[str]:
    """同一个路径字面量在多个文件中各定义一次。"""
    return [
        f"{text!r} 出现在 {', '.join(places)}"
        for text, places in path_literals(root).items()
        if len(places) > 1
    ]


# --- 版本号 ---------------------------------------------------------------------

_VERSION = re.compile(r'^version\s*=\s*"([^"]+)"', re.MULTILINE)
_MIRROR = re.compile(r'^__version__\s*=\s*"([^"]+)"', re.MULTILINE)


def declared_version(root: Path | None = None) -> str | None:
    """`pyproject.toml` 的版本；读不到时为 None。"""
    base = ROOT if root is None else root
    found = _VERSION.search((base / "pyproject.toml").read_text(encoding="utf-8"))
    return found.group(1) if found else None


def version_mismatch(root: Path | None = None) -> str | None:
    """`pyproject.toml` 的版本与 `__version__` 必须一致。"""
    base = ROOT if root is None else root
    declared = declared_version(base)
    mirrored = _MIRROR.search(
        (base / "src" / "mcasset" / "__init__.py").read_text(encoding="utf-8")
    )
    if declared is None or mirrored is None:
        return "找不到版本号：pyproject.toml 或 __init__.py 缺少声明"
    if declared != mirrored.group(1):
        return f"版本号不一致：pyproject {declared}，__init__ {mirrored.group(1)}"
    return None
