"""门禁入口：提交、推送与 CI 共用一套判据。

三处调用同一个脚本，判据只有一份：钩子挡得住的，CI 也挡得住；CI 放过的，
本地不会更严。

    python check/gate.py commit      提交前：lint、格式、语义检查
    python check/gate.py push        推送前：再加类型、死代码、全量测试、
                                             STATUS 收口核对、逐提交 import
    python check/gate.py ci          CI 用，与 push 相同
    python check/gate.py commit-msg <文件>          校验一条提交信息
    python check/gate.py commit-msg-range <base> <head>   校验一段提交
"""

from __future__ import annotations

import io
import os
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

TYPES = (
    "feat",
    "fix",
    "docs",
    "refactor",
    "style",
    "test",
    "chore",
    "perf",
    "build",
    "ci",
    "revert",
)

HEADER = re.compile(r"^(?P<kind>[a-z]+)(?:\((?P<scope>[a-z0-9-]+)\))?: (?P<desc>\S.*)$")

ZERO = "0" * 40


def _configure_stdio() -> None:
    """Windows 控制台默认不是 UTF-8，打印中文会抛 UnicodeEncodeError。

    CI 的 windows runner 与 cmd 都是这种情况；Git Bash 本来就是 UTF-8，
    重设无副作用。
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")


def _run(args: list[str], **kwargs: object) -> int:
    print(f"$ {' '.join(args)}", flush=True)
    return subprocess.call(args, cwd=ROOT, **kwargs)  # type: ignore[arg-type]


def _module(name: str, *args: str) -> int:
    return _run([sys.executable, "-m", name, *args])


# --- 检查阶段 -------------------------------------------------------------------


def lint() -> int:
    return _module("ruff", "check", ".")


def formatting() -> int:
    return _module("ruff", "format", "--check", ".")


def gate_tests() -> int:
    return _module("pytest", "-m", "gate", "-q")


def unit_tests() -> int:
    return _module("pytest", "-q")


def typing() -> int:
    return _module("mypy")


def dead_code() -> int:
    # compress_type 与 create_system 是 zipfile.ZipInfo 的标准属性；赋值后由
    # ZipFile.open 跨库读取，vulture 看不到这次读取，只能按名字忽略。
    # whitespace_split 与 escape 是 shlex.shlex 的开关，由 get_token 内部读取，
    # 同样是「赋值后跨库使用」，vulture 只看到赋值。
    return _module(
        "vulture",
        "src/mcasset",
        "--min-confidence",
        "60",
        "--ignore-names=compress_type,create_system,whitespace_split,escape",
    )


def commit() -> int:
    for step in (lint, formatting, gate_tests):
        code = step()
        if code:
            return code
    return 0


def push() -> int:
    code = commit()
    if code:
        return code
    for step in (typing, dead_code, unit_tests):
        code = step()
        if code:
            return code
    code = status_closed()
    if code:
        return code
    return importable_commits()


# --- STATUS 收口核对 ------------------------------------------------------------


def status_closure(root: Path | None = None) -> list[str]:
    """STATUS.md 的「结束后」是否指向收口提交。

    任务以「当前任务的改动全部提交」为结束标志，因此结束后 HEAD 必须是
    真实提交哈希。收口用两步提交：先提交占位 STATUS，再提交一个只回填
    哈希的提交——提交哈希在写入文件前无法预知，amend 会丢弃占位提交、
    使回填值失去父提交身份。判据：结束后 HEAD 等于最后触碰
    `docs/STATUS.md` 的提交或其父提交；占位说明视为未收口。
    浅克隆里最后触碰提交没有父提交，取到空串就报错——空串参与前缀比较
    会让任何哈希都通过。
    放在 push 门禁：收口前 push 会被挡下。
    """
    base = ROOT if root is None else root
    status = base / "docs" / "STATUS.md"
    if not status.is_file():
        return [f"{status.relative_to(base).as_posix()} 不存在"]
    section = status.read_text(encoding="utf-8").partition("## 结束后")[2].partition("## ")[0]
    match = re.search(r"- HEAD：`?([0-9a-f]{7,40})`?", section)
    if match is None:
        return ["docs/STATUS.md 的「结束后」HEAD 是占位说明，任务未收口"]
    commit = match.group(1)
    probe = subprocess.run(
        ["git", "-C", str(base), "cat-file", "-e", f"{commit}^{{commit}}"],
        capture_output=True,
        check=False,
    )
    if probe.returncode != 0:
        return [f"docs/STATUS.md 的「结束后」HEAD {commit} 不在 git 历史中"]
    last = subprocess.run(
        ["git", "-C", str(base), "log", "-1", "--format=%H", "--", "docs/STATUS.md"],
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    parent = subprocess.run(
        ["git", "-C", str(base), "rev-parse", "--verify", "-q", f"{last}^"],
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    if not parent:
        return [
            "docs/STATUS.md 的「结束后」无法核对：最后触碰 STATUS 的提交没有父提交，可能是浅克隆"
        ]
    for candidate in (last, parent):
        if commit == candidate or candidate.startswith(commit) or commit.startswith(candidate):
            return []
    return [
        f"docs/STATUS.md 的「结束后」HEAD {commit} 不是最后触碰 STATUS 的提交 {last} 或其父提交"
    ]


def status_closed() -> int:
    problems = status_closure()
    if problems:
        for item in problems:
            print(f"STATUS 未收口：{item}", file=sys.stderr)
        return 1
    return 0


# --- 逐提交可导入 ---------------------------------------------------------------

# rebase 与 amend 会产生「测试没跑到」的中间提交，这类提交往往连 import 都过不了。
# 用 git archive 解到临时目录验证，不碰工作区，每个提交约 0.3 秒。


def pending_commits() -> list[str]:
    """有 origin/main 就查它之后的提交，没有就只查 HEAD。"""
    probe = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", "origin/main"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if probe.returncode != 0:
        return ["HEAD"]
    listed = subprocess.run(
        ["git", "rev-list", "origin/main..HEAD"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    return listed.stdout.split() or ["HEAD"]


def importable(commit: str) -> str | None:
    archive = subprocess.run(["git", "archive", commit], cwd=ROOT, capture_output=True)
    if archive.returncode != 0:
        return f"{commit}: git archive 失败"
    with tempfile.TemporaryDirectory() as tmp:
        with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as bundle:
            try:
                bundle.extractall(tmp, filter="data")
            except TypeError:  # 3.12 之前的 extractall 没有 filter 参数
                bundle.extractall(tmp)
        env = dict(os.environ, PYTHONPATH=str(Path(tmp) / "src"))
        probe = subprocess.run(
            [sys.executable, "-c", "import mcasset.cli"],
            cwd=tmp,
            env=env,
            capture_output=True,
            text=True,
        )
        if probe.returncode == 0:
            return None
        detail = probe.stderr.strip().splitlines()
        return f"{commit}: {detail[-1] if detail else 'import 失败'}"


def importable_commits() -> int:
    commits = pending_commits()
    failures = [problem for problem in map(importable, commits) if problem]
    if failures:
        print("以下提交无法 import 包：", file=sys.stderr)
        for item in failures:
            print(f"  {item}", file=sys.stderr)
        return 1
    print(f"逐提交 import 通过（{len(commits)} 个）")
    return 0


# --- 提交信息 -------------------------------------------------------------------


def validate_message(text: str) -> list[str]:
    lines = text.strip().splitlines()
    if not lines:
        return ["提交信息为空"]
    header = lines[0]
    if header.startswith("Merge ") or header.startswith('Revert "'):
        return []

    problems: list[str] = []
    match = HEADER.match(header)
    if match is None:
        problems.append(f"标题不符合 <type>(<scope>): <描述>：{header}")
    elif match.group("kind") not in TYPES:
        problems.append(f"未知类型 {match.group('kind')}，可用：{'、'.join(TYPES)}")
    if len(header) > 72:
        problems.append(f"标题 {len(header)} 字符，超过 72")
    if not any(line.strip() for line in lines[1:]):
        problems.append("缺少正文：标题之外要说明改了什么、为什么")
    return problems


def message(path: str) -> int:
    text = Path(path).read_text(encoding="utf-8")
    problems = validate_message(text)
    if problems:
        for item in problems:
            print(f"提交信息不合规：{item}", file=sys.stderr)
        return 1
    return 0


def message_range(base: str, head: str) -> int:
    if not head or set(base) == {"0"}:
        commits = [head or "HEAD"]
    else:
        listed = subprocess.run(
            ["git", "rev-list", "--no-merges", f"{base}..{head}"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        commits = listed.stdout.split()
        if not commits:
            return 0

    failed = 0
    for commit in commits:
        text = subprocess.run(
            ["git", "log", "-1", "--format=%B", commit],
            cwd=ROOT,
            capture_output=True,
            text=True,
        ).stdout
        problems = validate_message(text)
        for item in problems:
            print(f"{commit[:9]} 提交信息不合规：{item}", file=sys.stderr)
            failed = 1
    return failed


# --- 入口 -----------------------------------------------------------------------


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    stage, *rest = argv
    if stage == "commit":
        return commit()
    if stage in ("push", "ci"):
        return push()
    if stage == "commit-msg" and rest:
        return message(rest[0])
    if stage == "commit-msg-range" and len(rest) == 2:
        return message_range(rest[0], rest[1])
    print(f"未知阶段或参数不足：{' '.join(argv)}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    _configure_stdio()
    raise SystemExit(main(sys.argv[1:]))
