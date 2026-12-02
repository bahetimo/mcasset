"""结构文档的断言必须与代码事实一致。

前三类文档检查只看文档自身；这里看文档对代码的断言。`AGENTS.md` 的目录树
是摘要——五个包与 `materialize.py` 必须在，列出的条目必须存在；
`docs/architecture.md` 的目录树是完整清单——`src/`、`check/` 与 `tests/`
顶层的 `.py` 一个不能少。两处都只到 `docs/` 顶层，文档内部结构以
`docs/README.md` 的地图为唯一出处。

退出码表与 `errors.py` 的 `EXIT_*` 常量必须是同一集合；表里每行的场景
描述是否属实，检查器管不了，仍靠评审。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import docs

ROOT = docs.ROOT

# 树块定位：标题含「目录」，紧跟其后的围栏块。模式按文件硬编码——全仓只有这两处。
TREES = (("AGENTS.md", "summary"), ("docs/architecture.md", "full"))

NAME = re.compile(r"[A-Za-z0-9_./*-]+")


@dataclass(frozen=True)
class Entry:
    """树里的一行名字：解析后的路径与它是否目录。"""

    path: Path
    is_dir: bool


def _is_name(token: str) -> bool:
    """ASCII 名字：含至少一个字母，命令行开关不算。"""
    if token.startswith("-") or NAME.fullmatch(token) is None:
        return False
    return any(character.isalpha() for character in token)


def tree_block(path: Path) -> list[tuple[int, str]]:
    """标题含「目录」的那一节里第一个围栏块，返回 (行号, 原文)。"""
    lines = path.read_text(encoding="utf-8").splitlines()
    start = next(
        (index for index, line in enumerate(lines) if re.match(r"^#{2,4}\s+.*目录", line)),
        None,
    )
    if start is None:
        return []
    inside = False
    block: list[tuple[int, str]] = []
    for index in range(start + 1, len(lines)):
        line = lines[index]
        if line.strip().startswith("```"):
            if inside:
                return block
            inside = True
            continue
        if inside:
            block.append((index + 1, line))
    return block


def _names_of(text: str) -> list[str] | None:
    """取行首连续的名字；说明必须以中文开头，否则与名字无法区分。"""
    names: list[str] = []
    for token in text.split():
        if _is_name(token):
            names.append(token)
            continue
        if token[0].isascii():
            return None
        break
    return names or None


def parse_tree(path: Path, base: Path) -> tuple[list[Entry], list[str]]:
    """按缩进还原路径；目录与子项同行、多目录行带子项都算解析失败。"""
    where = docs.displayed(path, base)
    entries: list[Entry] = []
    problems: list[str] = []
    stack: list[tuple[int, Path]] = []
    multi_dir: int | None = None
    for number, line in tree_block(path):
        text = line.strip()
        if not text or text.startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        names = _names_of(text)
        if names is None:
            problems.append(f"{where} 第 {number} 行无法解析：{text}")
            continue
        while stack and stack[-1][0] >= indent:
            stack.pop()
        if multi_dir is not None:
            if indent > multi_dir:
                problems.append(f"{where} 第 {number} 行挂在多目录行之下，无法确定父目录")
                multi_dir = None
                continue
            multi_dir = None
        parent = stack[-1][1] if stack else base
        dirs = [name for name in names if name.endswith("/")]
        files = [name for name in names if not name.endswith("/")]
        if dirs and files:
            problems.append(f"{where} 第 {number} 行把目录与文件写在一起")
            continue
        entries.extend(Entry(parent / name, True) for name in dirs)
        entries.extend(Entry(parent / name, False) for name in files)
        if len(dirs) == 1:
            stack.append((indent, parent / dirs[0]))
        elif len(dirs) > 1:
            multi_dir = indent
    return entries, problems


def _relative(path: Path, base: Path) -> str:
    try:
        return path.relative_to(base).as_posix()
    except ValueError:
        return path.as_posix()


def _expected_modules(base: Path) -> list[Path]:
    """完整树要覆盖的代码：`src/` 全量，`check/` 与 `tests/` 的顶层。

    包内的 `__init__.py` 是结构样板，不要求列出；列出来的仍然检查存在。
    """
    src = base / "src" / "mcasset"
    if src.is_dir():
        found = [path for path in src.rglob("*.py") if path.name != "__init__.py"]
    else:
        found = []
    for name in ("check", "tests"):
        folder = base / name
        if folder.is_dir():
            found += sorted(folder.glob("*.py"))
    return found


def _required_summary(base: Path) -> list[Path]:
    """摘要树的下限：`src/` 下的包目录与 `materialize.py`。"""
    src = base / "src" / "mcasset"
    if not src.is_dir():
        return []
    required = [path for path in src.iterdir() if path.is_dir() and path.name != "__pycache__"]
    materialize = src / "materialize.py"
    if materialize.is_file():
        required.append(materialize)
    return sorted(required)


def broken_structure_trees(root: Path | None = None) -> list[str]:
    """两份目录树：列出的必须存在，覆盖范围内不得遗漏。"""
    base = ROOT if root is None else root
    problems: list[str] = []
    for relative, mode in TREES:
        doc = base / relative
        if not doc.is_file():
            problems.append(f"{relative} 不存在")
            continue
        entries, parse_problems = parse_tree(doc, base)
        problems += parse_problems
        listed: set[Path] = set()
        for entry in entries:
            if "*" in entry.path.name or "?" in entry.path.name:
                hits = sorted(entry.path.parent.glob(entry.path.name))
                if not hits:
                    problems.append(f"{relative} 的通配 {_relative(entry.path, base)} 没有命中")
                listed.update(hits)
                continue
            if not entry.path.exists():
                problems.append(f"{relative} 列了不存在的 {_relative(entry.path, base)}")
                continue
            if entry.is_dir != entry.path.is_dir():
                kind = "目录" if entry.is_dir else "文件"
                problems.append(f"{relative} 把 {_relative(entry.path, base)} 写成了{kind}")
                continue
            listed.add(entry.path)
        expected = _expected_modules(base) if mode == "full" else _required_summary(base)
        for path in expected:
            if path not in listed:
                problems.append(f"{relative} 的目录树缺少 {_relative(path, base)}")
    return problems


CODE_ROW = re.compile(r"^\|\s*(\d+)\s*\|")
CONSTANT = re.compile(r"^EXIT_[A-Z_]+ = (\d+)$", re.MULTILINE)


def broken_exit_codes(root: Path | None = None) -> list[str]:
    """`errors.md` 的错误码表与 `errors.py` 的常量必须是同一集合。"""
    base = ROOT if root is None else root
    table = base / "docs" / "contract" / "errors.md"
    code = base / "src" / "mcasset" / "errors.py"
    if not table.is_file() or not code.is_file():
        return []
    section = table.read_text(encoding="utf-8").partition("## 错误码")[2].partition("\n## ")[0]
    documented = {
        int(match.group(1))
        for line in section.splitlines()
        if (match := CODE_ROW.match(line)) is not None
    }
    defined = {int(number) for number in CONSTANT.findall(code.read_text(encoding="utf-8"))}
    problems = [
        f"docs/contract/errors.md 的错误码表缺少 {number}"
        for number in sorted(defined - documented)
    ]
    problems += [
        f"docs/contract/errors.md 记了 {number}，errors.py 没有对应常量"
        for number in sorted(documented - defined)
    ]
    return problems


def broken_doc_facts(root: Path | None = None) -> list[str]:
    """全部文档事实检查的合并结果。"""
    return broken_structure_trees(root) + broken_exit_codes(root)
