"""门禁入口：提交、推送、CI 与发布共用一套判据。

四处调用同一个脚本，判据只有一份：钩子挡得住的，CI 也挡得住；CI 放过的，
本地不会更严。

    python check/gate.py commit      提交前：lint、格式、语义检查
    python check/gate.py push        推送前：再加类型、死代码、全量测试、
                                             STATUS 收口核对、逐提交 import
    python check/gate.py ci          CI 用，与 push 相同
    python check/gate.py release     发布前：push 再加产物判定与安装冒烟
    python check/gate.py package     构建独立可执行并判定它（不做发布判定）
    python check/gate.py commit-msg <文件>          校验一条提交信息
    python check/gate.py commit-msg-range <base> <head>   校验一段提交
"""

from __future__ import annotations

import hashlib
import importlib.util
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as distribution_version
from pathlib import Path

import acceptance
import kit
import package
import release

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"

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
    for step in (lint, formatting, gate_tests, acceptance.shape):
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


# --- 发布门禁 -----------------------------------------------------------------

# 发布判据分四层：工作树与 tag 属于「环境前提」，产物内容属于「纯判定」，
# 装进干净环境属于「构建验证」，四条命令属于「冒烟」。纯判定都在 release.py，
# 这里只负责把它们串起来。

DIST = ROOT / "dist"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _single(directory: Path, pattern: str) -> Path | None:
    """目录里恰好一个匹配才算确定；零个或多个都交给调用方报错。"""
    found = sorted(directory.glob(pattern))
    return found[0] if len(found) == 1 else None


def _report(problems: list[str]) -> int:
    for item in problems:
        print(f"发布门禁未通过：{item}", file=sys.stderr)
    return 1


def worktree_problems(prefix: str = "工作树不干净") -> list[str]:
    """发布必须对着一个干净的提交：脏树构建出的东西复现不了。"""
    result = subprocess.run(
        ["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True
    )
    if result.returncode != 0:
        return ["git status 失败：不在 git 仓库里？"]
    return [f"{prefix}：{line}" for line in result.stdout.splitlines() if line.strip()]


def head_tags() -> list[tuple[str, str]]:
    """HEAD 上的 tag 与 objecttype：annotated 是 tag，轻量 tag 是 commit。"""
    listed = subprocess.run(
        ["git", "tag", "--points-at", "HEAD"], cwd=ROOT, capture_output=True, text=True
    ).stdout.split()
    entries: list[tuple[str, str]] = []
    for name in listed:
        kind = subprocess.run(
            ["git", "for-each-ref", f"refs/tags/{name}", "--format=%(objecttype)"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        ).stdout.strip()
        entries.append((name, kind))
    return entries


def clean_dist() -> int:
    """只清本工具产出的两种模式，不碰 dist/ 里的其他文件。"""
    try:
        DIST.mkdir(exist_ok=True)
        for pattern in ("mcasset-*.whl", "mcasset-*.tar.gz"):
            for path in DIST.glob(pattern):
                path.unlink()
    except OSError as error:
        print(f"清理 dist 失败：{error}", file=sys.stderr)
        return 1
    return 0


def install(uv: str, wheel: Path, env_dir: Path) -> Path | None:
    """把 wheel 装进干净环境，返回它的命令行入口；任一步失败返回 None。"""
    if _run([uv, "venv", str(env_dir)]):
        return None
    binary = env_dir / ("Scripts" if os.name == "nt" else "bin")
    python = binary / ("python.exe" if os.name == "nt" else "python")
    if _run([uv, "pip", "install", "--python", str(python), "--no-index", str(wheel)]):
        return None
    return binary / ("mcasset.exe" if os.name == "nt" else "mcasset")


def smoke_problems(target: Path, tmp: Path, version: str) -> list[str]:
    """四条用例都跑一遍：退出码、关键内容与编码一起判。"""
    home = tmp / "home"
    empty = tmp / "empty"
    home.mkdir()
    empty.mkdir()
    # 本机可能带着 PYTHONUTF8=1；去掉它，才是普通用户机器的默认状态。
    env = {key: value for key, value in os.environ.items() if key != "PYTHONUTF8"}
    env["MCASSET_HOME"] = str(home)
    problems: list[str] = []
    for case in release.CASES:
        # 用空管道而不是 DEVNULL：Windows 的 NUL 是字符设备，isatty() 会返回真，
        # 无参数调用就会误进菜单。
        result = subprocess.run(
            [str(target), *case.argv],
            cwd=empty if case.cwd_empty else ROOT,
            input=b"",
            capture_output=True,
            env=env,
        )
        problems += release.smoke_problems(
            case, result.returncode, result.stdout, result.stderr, version
        )
    return problems


def release_stage() -> int:
    uv = shutil.which("uv")
    if uv is None:
        print("发布门禁需要 uv，见 README 的「开发环境」。", file=sys.stderr)
        return 1
    problems = worktree_problems()
    if problems:
        return _report(problems)
    code = push()
    if code:
        return code
    code = acceptance.execute()
    if code:
        return code
    version = kit.declared_version()
    if version is None:
        return _report(["找不到版本号：pyproject.toml 缺少 version"])
    mismatch = kit.version_mismatch()
    if mismatch is not None:
        return _report([mismatch])
    code = clean_dist()
    if code:
        return code

    with tempfile.TemporaryDirectory() as tmp:
        again = Path(tmp) / "again"
        code = _run([uv, "build", "--out-dir", str(DIST)])
        if code:
            return code
        code = _run([uv, "build", "--out-dir", str(again)])
        if code:
            return code

        wheel = _single(DIST, "mcasset-*.whl")
        other = _single(again, "mcasset-*.whl")
        sdist = _single(DIST, "mcasset-*.tar.gz")
        if wheel is None or other is None or sdist is None:
            return _report(
                ["构建产物缺失或重复：dist 与临时目录各应有 1 个 wheel，dist 应有 1 个 sdist"]
            )
        problems = release.digest_problems(
            (wheel.name, _sha256(wheel)), (other.name, _sha256(other))
        )
        entries, points = release.wheel_entries(wheel)
        problems += release.wheel_problems(entries, points, version)
        problems += release.sdist_problems(release.sdist_entries(sdist))
        problems += release.tag_problems(head_tags(), version)
        if problems:
            return _report(problems)

        target = install(uv, wheel, Path(tmp) / "env")
        if target is None:
            return 1
        problems = smoke_problems(target, Path(tmp), version)
        if problems:
            return _report(problems)

        # 构建之后再看一次：`uv build` 若改写了锁文件或带出别的文件，这批产物
        # 就不对应任何提交，前面的干净检查也管不到——它跑在构建之前。
        problems = worktree_problems("构建改动了工作树")
        if problems:
            return _report(problems)

        print(f"发布门禁通过：{wheel.name}")
        print(f"SHA-256：{_sha256(wheel)}")
    return 0


# --- 打包门禁 -----------------------------------------------------------------

# 与发布门禁的区别：这里只回答「这个提交能不能打包、包对不对」。不判 tag、
# 不查工作树、不跑 push()——那些是发布的事。判据在 package.py，这里只编排。

EXE_PATTERN = "mcasset-*-windows-x64.exe"


def _package_report(problems: list[str]) -> int:
    for item in problems:
        print(f"打包门禁未通过：{item}", file=sys.stderr)
    return 1


def pyinstaller_version() -> str:
    try:
        return distribution_version("pyinstaller")
    except PackageNotFoundError:
        return "未安装"


def clean_exe() -> int:
    """只清 exe；release 的清理模式是 whl 与 tar.gz，两者互不干扰。"""
    try:
        DIST.mkdir(exist_ok=True)
        for path in DIST.glob(EXE_PATTERN):
            path.unlink()
    except OSError as error:
        print(f"清理 dist 失败：{error}", file=sys.stderr)
        return 1
    return 0


def startup_samples(target: Path, tmp: Path) -> list[float]:
    """预热一次再取三次 `--version` 的耗时：onefile 首次要自解压，不预热会虚高。"""
    home = tmp / "timing"
    home.mkdir(exist_ok=True)
    env = {key: value for key, value in os.environ.items() if key != "PYTHONUTF8"}
    env["MCASSET_HOME"] = str(home)
    command = [str(target), "--version"]

    def once() -> float:
        start = time.perf_counter()
        subprocess.run(command, input=b"", capture_output=True, env=env, check=False)
        return time.perf_counter() - start

    once()
    return [once() for _ in range(package.SAMPLES)]


def package_stage() -> int:
    if os.name != "nt":
        print("独立可执行只构建 Windows x64：当前平台不是 Windows。", file=sys.stderr)
        return 1
    if sys.version_info[:2] != (3, 10):
        print(
            f"独立可执行要求 Python 3.10，当前是 {sys.version.split()[0]}；"
            "先运行 uv sync --group build --locked。",
            file=sys.stderr,
        )
        return 1
    if importlib.util.find_spec("PyInstaller") is None:
        print("找不到 PyInstaller：先运行 uv sync --group build --locked。", file=sys.stderr)
        return 1
    version = kit.declared_version()
    if version is None:
        return _package_report(["找不到版本号：pyproject.toml 缺少 version"])
    mismatch = kit.version_mismatch()
    problems = [mismatch] if mismatch else []
    problems += package.version_problems(version)
    if problems:
        return _package_report(problems)
    code = clean_exe()
    if code:
        return code

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        icon = ROOT / "res" / "icon.ico"
        spec = package.prepare(work, SRC, version, icon if icon.is_file() else None)
        code = package.launch(spec, work, DIST)
        if code:
            return code
        exe = package.rename(DIST, version)
        if not exe.is_file():
            return _package_report([f"构建没有产出 {exe.name}"])
        problems = smoke_problems(exe, work, version)
        samples = startup_samples(exe, work)
        problems += package.resource_problems(exe, version)
        problems += package.size_problems(exe.stat().st_size)
        problems += package.startup_problems(samples)
        problems += package.warn_problems(package.warnings(work))
        if problems:
            return _package_report(problems)
        print(f"打包门禁通过：{exe.name}")
        print(f"解释器 {sys.version.split()[0]}，PyInstaller {pyinstaller_version()}")
        print(f"体积 {exe.stat().st_size / 1024 / 1024:.1f} MiB（上限 15.0）")
        print(f"启动中位数 {package.median(samples):.3f} 秒（上限 3.0，采样三次）")
        print(f"SHA-256：{_sha256(exe)}")
    return 0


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
    if stage == "release":
        return release_stage()
    if stage == "package":
        return package_stage()
    if stage == "commit-msg" and rest:
        return message(rest[0])
    if stage == "commit-msg-range" and len(rest) == 2:
        return message_range(rest[0], rest[1])
    print(f"未知阶段或参数不足：{' '.join(argv)}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    _configure_stdio()
    raise SystemExit(main(sys.argv[1:]))
