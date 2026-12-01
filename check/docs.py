"""文档检查：文档引用的代码路径、符号与相对链接必须仍然存在。

文档里写 `src/mcasset/repo.py`、`scan.py::scan` 这类引用，重构一改路径就失效，
而 markdown 渲染出来照样好看。扫描集用排除列表而非白名单：新文档默认受检。
`docs/spec/archive/` 是当时实现计划的快照，`docs/note/Archive|Rejected` 是已
解决的记录，允许保留旧路径与旧写法，不在扫描范围内。
"""

from __future__ import annotations

import re
from pathlib import Path

from kit import displayed, top_level_names

ROOT = Path(__file__).resolve().parent.parent

EXCLUDED = frozenset(
    {
        ".git",
        ".venv",
        ".var",
        ".pytest_cache",
        "ignore",
        "docs/spec/archive",
        "docs/note/Archive",
        "docs/note/Rejected",
    }
)

SRC_REF = re.compile(r"src/mcasset/[A-Za-z0-9_/]+\.py")
SYMBOL_REF = re.compile(r"([A-Za-z0-9_/]+\.py)::([A-Za-z_][A-Za-z0-9_]*)")
LINK = re.compile(r"\]\(([^)\s#]+)(?:#[^)]*)?")


def doc_files(root: Path | None = None) -> list[Path]:
    """仓库根与 `docs/` 下全部现行 markdown，排除历史归档与工具目录。"""
    base = ROOT if root is None else root
    files: list[Path] = []
    for path in base.rglob("*.md"):
        relative = path.relative_to(base)
        parts = relative.parts
        if any("/".join(parts[:i]) in EXCLUDED for i in range(1, len(parts) + 1)):
            continue
        files.append(path)
    return sorted(files)


def resolve_module(text: str, root: Path | None = None) -> Path | None:
    """把文档里的模块引用还原成文件路径；认不出返回 None。"""
    base = ROOT if root is None else root
    if text.startswith("src/mcasset/"):
        return base / text
    if text.endswith(".py") and "/" in text:
        return base / "src" / "mcasset" / text
    return None


def broken_doc_refs(root: Path | None = None) -> list[str]:
    """文档里的代码路径、符号与相对链接是否存在。"""
    base = ROOT if root is None else root
    offenders: list[str] = []
    for doc in doc_files(base):
        text = doc.read_text(encoding="utf-8")
        where = displayed(doc, base)
        for match in SRC_REF.finditer(text):
            if not (base / match.group(0)).is_file():
                offenders.append(f"{where} 引用了不存在的 {match.group(0)}")
        for match in SYMBOL_REF.finditer(text):
            module = resolve_module(match.group(1), base)
            if module is None or not module.is_file():
                offenders.append(f"{where} 引用了不存在的模块 {match.group(1)}")
            elif match.group(2) not in top_level_names(module):
                offenders.append(f"{where} 引用了 {match.group(1)} 里不存在的 {match.group(2)}")
        for match in LINK.finditer(text):
            target = match.group(1)
            if "://" in target or target.startswith("mailto:"):
                continue
            if not (doc.parent / target).exists():
                offenders.append(f"{where} 的链接指向不存在的 {target}")
    return offenders
