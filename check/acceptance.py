"""验收台账：扫描编号集合、校验形状、转发执行。

判据在 `docs/acceptance.md` 的「验收标准」，记录在 `docs/acceptance-ledger.md`。
这里只保证三件事：编号对得上、引用能被收集、`auto` 行真的跑得绿。它**不**判断
引用的用例是否真的在验收那条 AC——那一层靠人读台账。
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ACCEPTANCE = Path("docs") / "acceptance.md"
LEDGER = Path("docs") / "acceptance-ledger.md"

SECTION = "## 验收标准"
HEADING = re.compile(r"^##\s+", re.MULTILINE)
AC_ROW = re.compile(r"^\|\s*AC-(\d+)\s*\|(.*)$")
SEPARATOR = re.compile(r"^\|[\s:|-]+\|\s*$")
NODE = re.compile(r"^[A-Za-z0-9_./\\-]+\.py::[A-Za-z0-9_]+$")
HEX = re.compile(r"^[0-9a-f]{7,40}$")

CONCLUDING = ("通过", "近似", "不通过", "未验证")
KINDS = ("auto", "real")
REAL_MARKS = ("方法：", "实测：", "仅本地：")
PENDING = ("缺契约细节", "缺本机环境", "缺交互", "用例未落地")
COLUMNS = ("编号", "结论", "类型", "引用", "复核提交", "环境与备注")

PREFIX = "验收台账未通过："


def _report(problems: list[str]) -> int:
    for item in problems:
        print(f"{PREFIX}{item}", file=sys.stderr)
    return 1


def _section(text: str) -> str:
    start = text.find(SECTION)
    if start < 0:
        return ""
    rest = text[start + len(SECTION) :]
    end = HEADING.search(rest)
    return rest[: end.start()] if end else rest


def ac_numbers(root: Path) -> tuple[list[int], list[str]]:
    """从验收基线里取编号集合；同时要求「验收标准」下恰好一张表。"""
    path = root / ACCEPTANCE
    if not path.is_file():
        return [], [f"缺少验收基线 {ACCEPTANCE.as_posix()}"]
    section = _section(path.read_text(encoding="utf-8"))
    problems: list[str] = []
    tables = sum(1 for line in section.splitlines() if SEPARATOR.match(line))
    if tables != 1:
        problems.append(f"「验收标准」下有 {tables} 张表，必须恰好 1 张")
    matches = (AC_ROW.match(line) for line in section.splitlines())
    numbers = [int(match.group(1)) for match in matches if match is not None]
    if len(set(numbers)) != len(numbers):
        problems.append("「验收标准」里有重复编号")
    if numbers != sorted(numbers):
        problems.append("「验收标准」的编号没有按升序排列")
    return numbers, problems


def ledger_rows(root: Path) -> tuple[list[dict[str, str]], list[str]]:
    """解析台账；列数不对的行单独报错，不参与后续判定。"""
    path = root / LEDGER
    if not path.is_file():
        return [], [f"缺少验收台账 {LEDGER.as_posix()}"]
    parsed: list[dict[str, str]] = []
    problems: list[str] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if AC_ROW.match(line) is None:
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != len(COLUMNS):
            problems.append(f"台账第 {number} 行有 {len(cells)} 列，应为 6 列（备注里不要写竖线）")
            continue
        parsed.append(dict(zip(COLUMNS, cells, strict=True)))
    return parsed, problems


def _ids(cell: str) -> list[str]:
    return [item.strip() for item in cell.split(",") if item.strip()]


def _row_problems(row: dict[str, str]) -> list[str]:
    label = row["编号"]
    conclusion, kind = row["结论"], row["类型"]
    refs, commit, note = row["引用"], row["复核提交"], row["环境与备注"]
    problems: list[str] = []
    if conclusion not in CONCLUDING:
        problems.append(f"{label} 的结论「{conclusion}」不在 {'、'.join(CONCLUDING)} 之内")
    if kind not in KINDS:
        problems.append(f"{label} 的类型「{kind}」不在 {'、'.join(KINDS)} 之内")
    if kind == "auto":
        if not refs and conclusion != "未验证":
            problems.append(f"{label} 是 auto，必须给出用例引用")
        for ref in _ids(refs):
            if NODE.match(ref) is None:
                problems.append(f"{label} 的引用不是合法的 node id：{ref}")
    elif refs:
        problems.append(f"{label} 是 real，引用必须留空")
    if HEX.match(commit) is None:
        problems.append(f"{label} 的复核提交不是 7–40 位十六进制")
    if conclusion == "未验证":
        if not note.startswith("待跑："):
            problems.append(f"{label} 结论是未验证，备注要以「待跑：」开头")
        elif not any(reason in note for reason in PENDING):
            problems.append(f"{label} 的待跑原因必须是 {'、'.join(PENDING)} 之一")
    elif kind == "real":
        for mark in REAL_MARKS:
            if mark not in note:
                problems.append(f"{label} 是 real，备注缺少「{mark}」")
    if conclusion == "近似" and "近似：" not in note:
        problems.append(f"{label} 结论是近似，备注里必须写明「近似：」")
    return problems


def _pytest(root: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", *args],
        cwd=str(root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def missing_nodes(root: Path, ids: list[str]) -> list[str]:
    """把全部引用交给一次收集，凡未出现的 node id 都报出来。"""
    result = _pytest(root, ["--collect-only", "-q", *ids])
    collected = {line.strip() for line in result.stdout.splitlines()}
    return [f"引用收集不到：{node}" for node in ids if node not in collected]


def is_ancestor(root: Path, sha: str) -> bool:
    """复核提交必须在 HEAD 的历史里。不在 git 仓库里时这一项无从核对，按通过处理。"""
    probe = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--git-dir"], capture_output=True, text=True
    )
    if probe.returncode != 0:
        return True
    result = subprocess.run(
        ["git", "-C", str(root), "merge-base", "--is-ancestor", sha, "HEAD"],
        capture_output=True,
        text=True,
    )
    return result.returncode == 0


def shape_problems(
    root: Path | None = None,
    *,
    verify_refs: bool = True,
    verify_commits: bool = True,
) -> list[str]:
    """形状检查：覆盖度、枚举、必填、引用存在、复核提交存在。"""
    base = ROOT if root is None else root
    numbers, problems = ac_numbers(base)
    parsed, ledger_problems = ledger_rows(base)
    problems += ledger_problems
    if not numbers or not parsed:
        return problems

    declared = [int(row["编号"].removeprefix("AC-")) for row in parsed]
    missing = sorted(set(numbers) - set(declared))
    extra = sorted(set(declared) - set(numbers))
    if missing:
        problems.append("台账缺少：" + "、".join(f"AC-{item:02d}" for item in missing))
    if extra:
        problems.append("台账多出：" + "、".join(f"AC-{item:02d}" for item in extra))
    if len(set(declared)) != len(declared):
        problems.append("台账里有重复编号")
    if declared != sorted(declared):
        problems.append("台账没有按编号升序排列")

    for row in parsed:
        problems += _row_problems(row)

    if verify_refs:
        ids: list[str] = []
        for row in parsed:
            if row["类型"] == "auto":
                ids += [ref for ref in _ids(row["引用"]) if NODE.match(ref) is not None]
        if ids:
            problems += missing_nodes(base, sorted(set(ids)))

    if verify_commits:
        for sha in sorted({row["复核提交"] for row in parsed if HEX.match(row["复核提交"])}):
            if not is_ancestor(base, sha):
                problems.append(f"台账里的复核提交不在 HEAD 历史里：{sha}")
    return problems


def shape(root: Path | None = None) -> int:
    problems = shape_problems(root)
    return _report(problems) if problems else 0


def execute(root: Path | None = None) -> int:
    """转发执行 `auto` 行；任何一行不绿就不算过。"""
    base = ROOT if root is None else root
    code = shape(base)
    if code:
        return code
    parsed, _problems = ledger_rows(base)
    blocked = [
        f"{row['编号']} 的结论是「{row['结论']}」，发布前必须转成通过或近似"
        for row in parsed
        if row["结论"] in ("不通过", "未验证")
    ]
    if blocked:
        return _report(blocked)
    failed: list[str] = []
    for row in parsed:
        if row["类型"] != "auto":
            continue
        label = row["编号"]
        result = _pytest(base, ["-q", "-rs", *_ids(row["引用"])])
        output = result.stdout + result.stderr
        if "SKIPPED" in output:
            failed.append(f"{label}：有用例被跳过，记为未验证")
        elif result.returncode != 0:
            tail = [line for line in output.splitlines() if line.strip()]
            failed.append(f"{label}：{tail[-1] if tail else '用例失败'}")
        else:
            print(f"验收台账通过：{label}", flush=True)
    return _report(failed) if failed else 0
