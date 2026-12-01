"""文档检查：文档引用的路径、符号、链接、标题与编号必须仍然存在。

文档里写 `src/mcasset/repo.py`、`scan.py::scan`、`resolution.md` 的「展示排序」、
AC-06 这类引用，重构一改路径或编号就失效，而 markdown 渲染出来照样好看。
扫描集用排除列表而非白名单：新文档默认受检。`docs/spec/archive/` 是当时实现
计划的快照，`docs/note/Archive|Rejected` 是已解决的记录，允许保留旧写法。
"""

from __future__ import annotations

import os
import re
from collections import defaultdict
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

# --- 收集 ---------------------------------------------------------------------


def doc_files(root: Path | None = None) -> list[Path]:
    """仓库根与 `docs/` 下全部现行 markdown，排除历史归档与工具目录。"""
    base = ROOT if root is None else root
    return _walk(base, ".md")


def _excluded(path: Path, base: Path) -> bool:
    parts = path.relative_to(base).parts
    return any("/".join(parts[:i]) in EXCLUDED for i in range(1, len(parts) + 1))


def _walk(base: Path, suffix: str) -> list[Path]:
    """按后缀收集文件，遇到排除目录整支剪掉——`.var` 下是资源树，不能全走。"""
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(base):
        current = Path(dirpath)
        if _excluded(current, base):
            dirnames[:] = []
            continue
        dirnames[:] = [name for name in dirnames if not _excluded(current / name, base)]
        found.extend(current / name for name in filenames if name.endswith(suffix))
    return sorted(found)


def prose_of(path: Path) -> str:
    """去掉代码块的正文：目录树与示例里的路径不算引用。"""
    lines: list[str] = []
    inside = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.lstrip().startswith("```"):
            inside = not inside
            lines.append("")
            continue
        lines.append("" if inside else line)
    return "\n".join(lines)


def headings(path: Path) -> list[str]:
    """`##`/`###` 标题原文（不含井号）。"""
    return [
        line.lstrip("#").strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if re.match(r"^#{2,4}\s+\S", line)
    ]


# --- 路径与符号 ---------------------------------------------------------------

PY_PATH = re.compile(r"[A-Za-z0-9_./-]+\.py")
SYMBOL = re.compile(r"([A-Za-z0-9_./-]+\.py)::([A-Za-z_][A-Za-z0-9_]*)")
TEST_NAME = re.compile(r"([A-Za-z0-9_./-]+\.py)`?\s+的\s+`?([a-z_][a-z0-9_]*)")


def py_targets(ref: str, doc: Path, base: Path) -> list[Path]:
    """把 `.py` 引用还原成文件：仓库根优先，再文档目录，再退回 `src/mcasset/`。

    不带斜杠的裸名全仓库搜唯一匹配；零个或多个（歧义）都由调用方报违规。
    """
    if "*" in ref or "?" in ref or "[" in ref:
        return []
    if "/" in ref:
        for candidate in (base / ref, doc.parent / ref, base / "src" / "mcasset" / ref):
            if candidate.is_file():
                return [candidate]
        return []
    return [p for p in _walk(base, ".py") if p.name == ref]


def broken_path_refs(root: Path | None = None) -> list[str]:
    """正文里的 `.py` 路径必须能解析到仓库里的文件。"""
    base = ROOT if root is None else root
    offenders: list[str] = []
    for doc in doc_files(base):
        where = displayed(doc, base)
        for match in PY_PATH.finditer(prose_of(doc)):
            ref = match.group(0)
            hits = py_targets(ref, doc, base)
            if not hits:
                offenders.append(f"{where} 引用了不存在的 {ref}")
            elif len(hits) > 1:
                places = "、".join(displayed(hit, base) for hit in hits[:3])
                offenders.append(f"{where} 引用了有歧义的 {ref}（{places}）")
    return offenders


def broken_symbol_refs(root: Path | None = None) -> list[str]:
    """`路径::名字` 与测试名引用：名字必须是目标文件的顶层定义。"""
    base = ROOT if root is None else root
    offenders: list[str] = []
    for doc in doc_files(base):
        prose = prose_of(doc)
        where = displayed(doc, base)
        for match in SYMBOL.finditer(prose):
            ref, name = match.group(1), match.group(2)
            hits = py_targets(ref, doc, base)
            if len(hits) == 1 and name not in top_level_names(hits[0]):
                offenders.append(f"{where} 引用了 {ref} 里不存在的 {name}")
        for match in TEST_NAME.finditer(prose):
            ref, name = match.group(1), match.group(2)
            hits = py_targets(ref, doc, base)
            if len(hits) != 1 or not {"tests", "check"} & set(hits[0].parts):
                continue
            if name not in top_level_names(hits[0]):
                offenders.append(f"{where} 引用了 {ref} 里不存在的测试 {name}")
    return offenders


# --- 链接与锚点 ---------------------------------------------------------------

LINK = re.compile(r"\]\(([^)]+)\)")


def slugify(title: str) -> str:
    text = title.lower().replace("`", "")
    text = re.sub(r"[^\w\u4e00-\u9fff\s-]", "", text)
    return text.replace(" ", "-")


def anchors(path: Path) -> set[str]:
    return {slugify(h) for h in headings(path)}


def broken_links(root: Path | None = None) -> list[str]:
    """相对链接按 href 解析；指向 markdown 时锚点必须是目标文件的标题。"""
    base = ROOT if root is None else root
    offenders: list[str] = []
    for doc in doc_files(base):
        where = displayed(doc, base)
        for match in LINK.finditer(prose_of(doc)):
            href = match.group(1).strip()
            if href.startswith(("http://", "https://", "mailto:")):
                continue
            path_part, separator, anchor = href.partition("#")
            if not path_part:
                if separator and anchor not in anchors(doc):
                    offenders.append(f"{where} 的锚点 #{anchor} 不存在")
                continue
            target = doc.parent / path_part
            if not target.exists():
                offenders.append(f"{where} 的链接指向不存在的 {href}")
                continue
            if separator and target.suffix == ".md" and anchor not in anchors(target):
                offenders.append(f"{where} 的锚点 {href} 不存在")
    return offenders


# --- 小节标题 -----------------------------------------------------------------

TITLE_LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)\s*的「([^」]+)」")
TITLE_BARE = re.compile(r"`([A-Za-z0-9_./-]+\.md)`\s*的「([^」]+)」")


def normalize_title(text: str) -> str:
    """剥掉编号前缀与末尾冒号，便于「2.3 产品边界」匹配「产品边界」。"""
    value = text.strip().replace("`", "")
    value = re.sub(r"^\d+(?:\.\d+)*\.?\s*", "", value)
    return value.rstrip("：:")


def md_target(ref: str, doc: Path, base: Path) -> Path | None:
    for candidate in (doc.parent / ref, base / ref, base / "docs" / ref):
        if candidate.is_file():
            return candidate
    return None


def has_section(path: Path, title: str) -> bool:
    want = normalize_title(title)
    return any(
        normalize_title(h) == want or normalize_title(h).startswith(want + " ")
        for h in headings(path)
    )


def broken_title_refs(root: Path | None = None) -> list[str]:
    """「文件名 + 小节标题」引用：目标文件的标题必须存在。"""
    base = ROOT if root is None else root
    offenders: list[str] = []
    for doc in doc_files(base):
        prose = prose_of(doc)
        where = displayed(doc, base)
        for pattern in (TITLE_LINK, TITLE_BARE):
            for match in pattern.finditer(prose):
                ref, title = match.group(1), match.group(2)
                target = md_target(ref, doc, base)
                if target is None:
                    offenders.append(f"{where} 引用了不存在的 {ref}（「{title}」）")
                elif not has_section(target, title):
                    offenders.append(f"{where} 引用了 {ref} 里不存在的小节「{title}」")
    return offenders


# --- 编号 ---------------------------------------------------------------------

LABEL = re.compile(r"\b(AC|NFR|FR|NG|G|C|Q|R|A|D|X|S)-(\d+)\b")

NUMBERED_DEF = re.compile(r"^#{2,4}\s+(FR|NFR|AC|G|NG|C|Q|R|A|D|X)-(\d+)", re.MULTILINE)


def label_definitions(root: Path | None = None) -> dict[str, set[int]]:
    """编号定义集：requirement/decisions 的表格首列与编号标题，note 的编号行。"""
    base = ROOT if root is None else root
    defined: dict[str, set[int]] = defaultdict(set)
    for path in (base / "docs" / "requirement.md", base / "docs" / "decisions.md"):
        if not path.is_file():
            continue
        text = prose_of(path)
        for line in text.splitlines():
            for cell in [c.strip() for c in line.strip("|").split("|")][:2]:
                match = re.fullmatch(r"(AC|NFR|FR|NG|G|C|Q|R|A|D|X)-(\d+)", cell)
                if match:
                    defined[match.group(1)].add(int(match.group(2)))
        for match in NUMBERED_DEF.finditer(text):
            defined[match.group(1)].add(int(match.group(2)))
    for note in (base / "docs" / "note").glob("*/*.md"):
        match = re.search(r"- 编号：S-(\d+)", note.read_text(encoding="utf-8"))
        if match:
            defined["S"].add(int(match.group(1)))
    return defined


def stale_labels(root: Path | None = None) -> list[str]:
    """引用的编号必须存在定义：编号只增不重排，引用先于定义就是悬空。"""
    base = ROOT if root is None else root
    defined = label_definitions(base)
    offenders: list[str] = []
    for doc in doc_files(base):
        where = displayed(doc, base)
        for match in LABEL.finditer(prose_of(doc)):
            kind, number = match.group(1), int(match.group(2))
            if number not in defined.get(kind, set()):
                offenders.append(f"{where} 引用了未定义的 {kind}-{number}")
    return offenders


# --- 章节号 -------------------------------------------------------------------

TRIGGER = r"(?:见|按|参见|遵循|即|见第)"
NUMBERED_REF = re.compile(TRIGGER + r"\s*(\d+(?:\.\d+)*)")
CHAPTER_REF = re.compile(r"`?([\w./-]+\.md)`?\s{0,12}第\s*(\d+)\s*章")
BARE_CHAPTER = re.compile(r"第\s*(\d+)\s*章")


def numbered_headings(doc: Path) -> set[str]:
    numbers: set[str] = set()
    for line in doc.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^#{2,4}\s+(\d+(?:\.\d+)*)\.?\s", line)
        if match:
            numbers.add(match.group(1))
    return numbers


def contract_number_refs(root: Path | None = None) -> list[str]:
    """契约内禁止章节号互引：契约之间用「文件名 + 小节标题」。"""
    base = ROOT if root is None else root
    offenders: list[str] = []
    for doc in sorted((base / "docs" / "contract").rglob("*.md")):
        where = displayed(doc, base)
        for match in NUMBERED_REF.finditer(prose_of(doc)):
            offenders.append(f"{where} 引用章节号 {match.group(1)}，契约内禁止")
    return offenders


def numbered_section_refs(root: Path | None = None) -> list[str]:
    """章节号引用必须落到真实标题；「文件 + 第 N 章」按目标文件核对。"""
    base = ROOT if root is None else root
    offenders: list[str] = []
    for doc in doc_files(base):
        prose = prose_of(doc)
        where = displayed(doc, base)
        numbers = numbered_headings(doc)
        if numbers:
            for match in NUMBERED_REF.finditer(prose):
                if match.group(1) not in numbers:
                    offenders.append(f"{where} 引用了不存在的章节 {match.group(1)}")
            for match in BARE_CHAPTER.finditer(prose):
                if match.group(1) not in numbers:
                    offenders.append(f"{where} 引用了不存在的第 {match.group(1)} 章")
        for match in CHAPTER_REF.finditer(prose):
            target = md_target(match.group(1), doc, base)
            if target is None:
                offenders.append(f"{where} 引用了不存在的 {match.group(1)}")
            elif match.group(2) not in numbered_headings(target):
                offenders.append(
                    f"{where} 引用了 {match.group(1)} 里不存在的第 {match.group(2)} 章"
                )
    return offenders


# --- 汇总 ---------------------------------------------------------------------


def broken_doc_refs(root: Path | None = None) -> list[str]:
    """全部文档引用检查的合并结果。"""
    return (
        broken_path_refs(root)
        + broken_symbol_refs(root)
        + broken_links(root)
        + broken_title_refs(root)
        + stale_labels(root)
        + contract_number_refs(root)
        + numbered_section_refs(root)
    )
