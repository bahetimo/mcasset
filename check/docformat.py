"""格式检查：note / spec / STATUS / 清单的骨架、状态与登记一致性。

这些文档有固定模板，模板就是规范本身：
- note：元信息四行 + 四个标题小节，状态与目录一一对应，S 编号在注册表登记。
- spec：元信息四行 + 决策、测试清单、完成判据三节不可省。
- STATUS.md：固定五节；变更说明里的提交哈希必须在 git 历史中存在。
- contract/README 的清单与契约文件、docs/README 的地图与文档，双向一致。
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import docs

HASH = re.compile(r"[0-9a-f]{7,40}")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
NUMBER = re.compile(r"S-\d+")

STATUS_SECTIONS = ["## 任务", "## 开始前", "## 变更说明", "## 结束后", "## 与规格/计划的偏差"]
NOTE_SECTIONS = ["## 已知事实", "## 当前猜想", "## 待验证", "## 结论"]
NOTE_FIELDS = ["编号：S-", "状态：", "提出：", "关联："]
NOTE_STATUS_DIR = {"Active": "Active", "Archived": "Archive", "Rejected": "Rejected"}
SPEC_FIELDS = ["轮次：", "状态：", "上位契约：", "定位："]
SPEC_STATUS = {"待实现", "已实现", "部分实现"}
SPEC_REQUIRED = ["本轮决策", "测试清单", "完成判据"]
SPEC_COMPLETION = re.compile(r"^##\s+.*完成判据.*$", re.MULTILINE)
SPEC_UNCHECKED = re.compile(r"^\s*-\s*\[ \]\s+", re.MULTILINE)
SPEC_ARCHIVE_NOTE = re.compile(r"^- 归档说明：.*$", re.MULTILINE)
SPEC_HISTORY_MARK = "未勾项"


def note_files(root: Path | None = None) -> list[Path]:
    base = docs.ROOT if root is None else root
    found: list[Path] = []
    for directory in NOTE_STATUS_DIR.values():
        found.extend(sorted((base / "docs" / "note" / directory).glob("*.md")))
    return found


# --- note ---------------------------------------------------------------------


def note_skeleton(root: Path | None = None) -> list[str]:
    """每条 note 的元信息四行与四个标题小节必须齐全。"""
    base = docs.ROOT if root is None else root
    offenders: list[str] = []
    for note in note_files(base):
        where = docs.displayed(note, base)
        text = note.read_text(encoding="utf-8")
        for field in NOTE_FIELDS:
            if field not in text:
                offenders.append(f"{where} 缺少元信息行「{field}」")
        for section in NOTE_SECTIONS:
            if section not in text:
                offenders.append(f"{where} 缺少小节「{section}」")
    return offenders


def note_status(root: Path | None = None) -> list[str]:
    """状态值必须合法且与所在目录一致；归档文件名必须带解决日期。"""
    base = docs.ROOT if root is None else root
    offenders: list[str] = []
    for note in note_files(base):
        where = docs.displayed(note, base)
        text = note.read_text(encoding="utf-8")
        match = re.search(r"- 状态：(\S+)", text)
        if match is None:
            continue  # 缺状态行由 note_skeleton 报
        status = match.group(1)
        if status not in NOTE_STATUS_DIR:
            offenders.append(f"{where} 状态值非法：{status}")
            continue
        directory = note.parent.name
        if directory != NOTE_STATUS_DIR[status]:
            offenders.append(f"{where} 状态 {status} 应放在 {NOTE_STATUS_DIR[status]}/")
        if status == "Archived" and not re.fullmatch(
            r"\d{4}-\d{2}-\d{2}-[a-z0-9-]+\.md", note.name
        ):
            offenders.append(f"{where} 归档文件名应为 YYYY-MM-DD-<slug>.md")
    return offenders


def note_conclusion(root: Path | None = None) -> list[str]:
    """已归档或被否决的条目，「结论」必须写完。"""
    base = docs.ROOT if root is None else root
    offenders: list[str] = []
    for note in note_files(base):
        if note.parent.name == "Active":
            continue
        where = docs.displayed(note, base)
        conclusion = note.read_text(encoding="utf-8").partition("## 结论")[2]
        if "（未解决）" in conclusion or not conclusion.strip():
            offenders.append(f"{where} 状态为 {note.parent.name} 但「结论」未写完")
    return offenders


def note_registry(root: Path | None = None) -> list[str]:
    """S 编号：格式、全局唯一，注册表与文件双向一致。"""
    base = docs.ROOT if root is None else root
    registry = base / "docs" / "note" / "README.md"
    if not registry.is_file():
        return []
    section = (
        registry.read_text(encoding="utf-8").partition("## S 编号注册表")[2].partition("## ")[0]
    )
    registered: dict[str, str] = {}
    for line in section.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) >= 2 and NUMBER.fullmatch(cells[0]):
            registered[cells[0]] = cells[1]

    offenders: list[str] = []
    seen: dict[str, str] = {}
    for note in note_files(base):
        where = docs.displayed(note, base)
        match = re.search(r"- 编号：(S-\d+)", note.read_text(encoding="utf-8"))
        if match is None:
            continue  # 缺编号行由 note_skeleton 报
        number = match.group(1)
        if number in seen:
            offenders.append(f"{where} 的编号 {number} 与 {seen[number]} 重复")
            continue
        seen[number] = where
        slug = note.name.removesuffix(".md")
        if note.parent.name == "Archive":
            slug = DATE.sub("", slug, count=1).removeprefix("-")
        if number not in registered:
            offenders.append(f"{where} 未在注册表登记")
        elif registered[number] != slug:
            offenders.append(f"{where} 的注册表 slug 是 {registered[number]}，实际是 {slug}")
    for number, slug in registered.items():
        if number not in seen:
            offenders.append(f"注册表里的 {number}（{slug}）没有对应文件")
    return offenders


# --- spec ---------------------------------------------------------------------


def spec_skeleton(root: Path | None = None) -> list[str]:
    """现行规格：元信息四行 + 决策、测试清单、完成判据三节不可省。"""
    base = docs.ROOT if root is None else root
    offenders: list[str] = []
    for spec in sorted((base / "docs" / "spec").glob("*.md")):
        if spec.name == "README.md":
            continue
        where = docs.displayed(spec, base)
        text = spec.read_text(encoding="utf-8")
        for field in SPEC_FIELDS:
            if field not in text:
                offenders.append(f"{where} 缺少元信息行「{field}」")
        for name in SPEC_REQUIRED:
            if name not in text:
                offenders.append(f"{where} 缺少小节「{name}」")
        match = re.search(r"- 状态：(\S+)", text)
        if match and match.group(1) not in SPEC_STATUS:
            offenders.append(f"{where} 状态值非法：{match.group(1)}")
    return offenders


def _completion_section(text: str) -> str:
    """取「完成判据」小节正文；找不到标题时返回空串。"""
    match = SPEC_COMPLETION.search(text)
    if match is None:
        return ""
    rest = text[match.end() :]
    end = re.search(r"^##\s+", rest, re.MULTILINE)
    return rest[: end.start()] if end is not None else rest


def spec_lifecycle(root: Path | None = None) -> list[str]:
    """规格生命周期：已实现必须勾完判据，完成后必须归档，归档必须有说明。

    状态「已实现」与完成判据是同一件事的两个表述：只要还有未勾选项，
    文档就不能自称已实现；全部勾完后，根目录只应保留现行规格，文件应
    在 `docs/spec/archive/`。归档目录只校验归档说明；归档文件是历史
    快照，完成判据中的未勾项保留原状，但说明中必须标注「未勾项」，
    避免历史遗留被静默忽略。
    """
    base = docs.ROOT if root is None else root
    offenders: list[str] = []
    spec_root = base / "docs" / "spec"
    for spec in sorted(spec_root.glob("*.md")):
        if spec.name == "README.md":
            continue
        where = docs.displayed(spec, base)
        text = spec.read_text(encoding="utf-8")
        match = re.search(r"- 状态：(\S+)", text)
        if match is None:
            continue  # 缺状态行由 spec_skeleton 报
        if match.group(1) != "已实现":
            continue
        if SPEC_UNCHECKED.search(_completion_section(text)):
            offenders.append(f"{where} 状态为已实现，但完成判据仍有未勾选项")
        else:
            offenders.append(f"{where} 已完成，应移入 docs/spec/archive/")
    for spec in sorted((spec_root / "archive").glob("*.md")):
        where = docs.displayed(spec, base)
        text = spec.read_text(encoding="utf-8")
        note = SPEC_ARCHIVE_NOTE.search(text)
        if note is None:
            offenders.append(f"{where} 缺少归档说明")
        elif SPEC_UNCHECKED.search(
            _completion_section(text)
        ) and SPEC_HISTORY_MARK not in note.group(0):
            offenders.append(f"{where} 归档后仍有未勾项，需在归档说明中标注")
    return offenders


# --- STATUS -------------------------------------------------------------------


def status_skeleton(root: Path | None = None) -> list[str]:
    """STATUS.md 五节齐全且顺序固定，开始前与结束后都有 HEAD 行。"""
    base = docs.ROOT if root is None else root
    status = base / "docs" / "STATUS.md"
    if not status.is_file():
        return [f"{docs.displayed(status, base)} 不存在"]
    text = status.read_text(encoding="utf-8")
    positions = [text.find(section) for section in STATUS_SECTIONS]
    if -1 in positions:
        missing = [s for s, p in zip(STATUS_SECTIONS, positions, strict=False) if p == -1]
        return [f"docs/STATUS.md 缺少小节 {missing}"]
    if positions != sorted(positions):
        return ["docs/STATUS.md 五节顺序不对"]
    offenders: list[str] = []
    for section in ("## 开始前", "## 结束后"):
        block = text.partition(section)[2].partition("## ")[0]
        if "- HEAD" not in block:
            offenders.append(f"docs/STATUS.md 的 {section} 缺少 HEAD 行")
    return offenders


def _hashes_in_git(base: Path, hashes: set[str]) -> set[str]:
    """哈希集合里真正存在于 git 历史的部分。"""
    present: set[str] = set()
    for commit in hashes:
        run = subprocess.run(
            ["git", "-C", str(base), "cat-file", "-e", f"{commit}^{{commit}}"],
            capture_output=True,
            check=False,
        )
        if run.returncode == 0:
            present.add(commit)
    return present


def status_commits_exist(root: Path | None = None) -> list[str]:
    """STATUS 的 HEAD 与变更说明里的提交哈希必须存在于 git 历史。"""
    base = docs.ROOT if root is None else root
    status = base / "docs" / "STATUS.md"
    if not status.is_file() or not (base / ".git").exists():
        return []
    text = status.read_text(encoding="utf-8")
    hashes = set(HASH.findall(text.partition("## 开始前")[2].partition("## 变更说明")[0]))
    hashes |= set(HASH.findall(text.partition("## 变更说明")[2].partition("## 结束后")[0]))
    present = _hashes_in_git(base, hashes)
    offenders: list[str] = []
    for commit in sorted(hashes - present):
        offenders.append(f"docs/STATUS.md 引用了不存在的提交 {commit}")
    return offenders


# --- 清单与地图 ---------------------------------------------------------------


def contract_manifest(root: Path | None = None) -> list[str]:
    """contract/README 的清单与 docs/contract/ 下的契约文件双向一致。"""
    base = docs.ROOT if root is None else root
    readme = base / "docs" / "contract" / "README.md"
    if not readme.is_file():
        return []
    section = readme.read_text(encoding="utf-8").partition("## 契约文件清单")[2].partition("## ")[0]
    listed: set[str] = set()
    for line in section.splitlines():
        match = re.search(r"\]\(([^)]+)\)", line)
        if match and match.group(1).split("#")[0].endswith(".md"):
            listed.add(match.group(1).split("#")[0])
    contract = base / "docs" / "contract"
    actual = {
        str(path.relative_to(contract)).replace("\\", "/")
        for path in contract.rglob("*.md")
        if path.name != "README.md"
    }
    offenders: list[str] = []
    for href in sorted(actual - listed):
        offenders.append(f"docs/contract/README.md 清单未列出 {href}")
    for href in sorted(listed - actual):
        offenders.append(f"docs/contract/README.md 清单列了不存在的 {href}")
    return offenders


def docs_map(root: Path | None = None) -> list[str]:
    """docs/README 的文档地图与 docs/ 顶层条目双向一致。"""
    base = docs.ROOT if root is None else root
    readme = base / "docs" / "README.md"
    if not readme.is_file():
        return []
    section = readme.read_text(encoding="utf-8").partition("## 文档地图")[2].partition("## ")[0]
    targets: set[str] = set()
    for line in section.splitlines():
        match = re.search(r"\]\(([^)]+)\)", line)
        if match and not match.group(1).startswith("http"):
            targets.add(match.group(1).split("#")[0])
    offenders: list[str] = []
    for href in sorted(targets):
        if not (base / "docs" / href).exists():
            offenders.append(f"docs/README.md 地图指向不存在的 {href}")
    mentioned = {href.split("/")[0].removesuffix(".md") for href in targets}
    for path in sorted((base / "docs").iterdir()):
        if path.name == "README.md":
            continue
        if path.name.removesuffix(".md") not in mentioned:
            offenders.append(f"docs/README.md 地图未列出 docs/{path.name}")
    return offenders


# --- 汇总 ---------------------------------------------------------------------


def broken_doc_formats(root: Path | None = None) -> list[str]:
    """全部文档格式检查的合并结果。"""
    return (
        note_skeleton(root)
        + note_status(root)
        + note_conclusion(root)
        + note_registry(root)
        + spec_skeleton(root)
        + spec_lifecycle(root)
        + status_skeleton(root)
        + status_commits_exist(root)
        + contract_manifest(root)
        + docs_map(root)
    )
