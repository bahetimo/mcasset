"""发布产物判定：内容白名单、tag 一致性、两次构建一致与冒烟断言。

这里的函数只接收数据——条目名、tag 列表、哈希、命令输出——返回违规列表，
空列表表示通过。构建、`git`、`uv` 与进程调用都在 `gate.py` 的编排里；本模块
只额外提供一个读产物的薄封装，不决定构建方式，也不改工作区。

判据是「产物对不对」，不是产品行为：产品行为以 `docs/contract/` 与
`docs/acceptance.md` 为准，这里不重复它们。
"""

from __future__ import annotations

import tarfile
import zipfile
from dataclasses import dataclass
from pathlib import Path

# 这些目录段只要出现在 sdist 里，就说明本地状态被卷进了源码包。
FORBIDDEN_SEGMENTS = frozenset(
    {
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".venv",
        "build",
        "dist",
        "ignore",
        ".var",
    }
)

# sdist 少了任何一项都无法重建出 wheel。
SDIST_REQUIRED = ("pyproject.toml", "README.md", "src/mcasset/__init__.py")

CONSOLE_SCRIPT = "mcasset = mcasset.cli:main"


# --- 读产物 ---------------------------------------------------------------------


def wheel_entries(path: Path) -> tuple[list[str], str]:
    """wheel 的条目名，以及 `entry_points.txt` 的文本（缺失时为空串）。"""
    with zipfile.ZipFile(path) as bundle:
        names = bundle.namelist()
        target = next(
            (name for name in names if name.endswith(".dist-info/entry_points.txt")), None
        )
        points = bundle.read(target).decode("utf-8") if target else ""
    return names, points


def sdist_entries(path: Path) -> list[str]:
    """sdist 的条目名；目录条目不参与判定。"""
    with tarfile.open(path) as bundle:
        return [member.name for member in bundle.getmembers() if member.isfile()]


# --- wheel ---------------------------------------------------------------------


def wheel_problems(names: list[str], entry_points: str, version: str) -> list[str]:
    """wheel 只允许 `mcasset/` 与 dist-info，并且必须带着控制台入口。"""
    dist_info = f"mcasset-{version}.dist-info/"
    problems: list[str] = []
    for name in names:
        if name.startswith("mcasset/"):
            parts = name.split("/")
            if name.endswith("/"):
                continue
            if "__pycache__" in parts:
                problems.append(f"wheel 含缓存目录：{name}")
            elif name.endswith(".pyc"):
                problems.append(f"wheel 含字节码：{name}")
            elif not name.endswith(".py"):
                problems.append(f"wheel 含非源码条目：{name}")
        elif not name.startswith(dist_info):
            problems.append(f"wheel 含白名单外的条目：{name}")
    for required in ("mcasset/__init__.py", f"{dist_info}METADATA"):
        if required not in names:
            problems.append(f"wheel 缺少 {required}")
    if not entry_points.strip():
        problems.append(f"wheel 缺少 {dist_info}entry_points.txt")
    elif "[console_scripts]" not in entry_points or CONSOLE_SCRIPT not in entry_points:
        problems.append(f"entry_points.txt 未声明 {CONSOLE_SCRIPT}")
    return problems


# --- sdist ---------------------------------------------------------------------


def sdist_problems(names: list[str]) -> list[str]:
    """sdist 不得带本地数据，并且必须够重建。"""
    problems: list[str] = []
    for name in names:
        parts = name.split("/")
        hit = sorted(FORBIDDEN_SEGMENTS.intersection(parts))
        if hit:
            problems.append(f"sdist 含本地目录 {hit[0]}：{name}")
        elif parts[-1] == ".env" or name.endswith(".pyc"):
            problems.append(f"sdist 含本地文件：{name}")
    for required in SDIST_REQUIRED:
        if not any(name == required or name.endswith("/" + required) for name in names):
            problems.append(f"sdist 缺少 {required}")
    return problems


# --- tag 与构建一致性 -----------------------------------------------------------


def tag_problems(entries: list[tuple[str, str]], version: str) -> list[str]:
    """HEAD 上只允许一个 `v<version>`，且必须是 annotated tag。"""
    expected = f"v{version}"
    if not entries:
        return [f"HEAD 没有 tag：先打 annotated tag {expected}"]
    if len(entries) > 1:
        listed = "、".join(name for name, _ in entries)
        return [f"HEAD 上有多个 tag：{listed}；只允许 {expected}"]
    name, kind = entries[0]
    problems: list[str] = []
    if name != expected:
        problems.append(f"HEAD 的 tag 是 {name}，与版本号期望的 {expected} 不一致")
    if kind != "tag":
        problems.append(f"tag {name} 是轻量 tag，必须是 annotated tag")
    return problems


def digest_problems(first: tuple[str, str], second: tuple[str, str]) -> list[str]:
    """两次构建的文件名与 SHA-256 都必须相同。"""
    first_name, first_digest = first
    second_name, second_digest = second
    problems: list[str] = []
    if first_name != second_name:
        problems.append(f"两次构建的文件名不同：{first_name} / {second_name}")
    if first_digest != second_digest:
        problems.append(
            f"两次构建的 {first_name} 哈希不同：{first_digest[:12]} / {second_digest[:12]}"
        )
    return problems


# --- 冒烟 -----------------------------------------------------------------------


@dataclass(frozen=True)
class Case:
    """一条冒烟用例：怎么调、期望什么。"""

    name: str
    argv: tuple[str, ...]
    code: int
    stdout_has: tuple[str, ...] = ()
    stdout_lacks: tuple[str, ...] = ()
    stderr_has: tuple[str, ...] = ()
    stdout_is: str = ""
    cwd_empty: bool = False


CASES: tuple[Case, ...] = (
    Case("版本", ("--version",), 0, stdout_is="mcasset {version}"),
    Case("帮助与编码", ("--help",), 0, stdout_has=("从本地已安装",)),
    Case("无参数非终端", (), 0, stdout_has=("usage",), stdout_lacks=("请选择命令",)),
    Case(
        "空目录状态", ("status",), 1, stderr_has=("不是已检出的工作区", "请先执行"), cwd_empty=True
    ),
)


def _decode(raw: bytes) -> tuple[str, bool]:
    try:
        return raw.decode("utf-8"), True
    except UnicodeDecodeError:
        return raw.decode("utf-8", "replace"), False


def smoke_problems(case: Case, code: int, stdout: bytes, stderr: bytes, version: str) -> list[str]:
    """退出码、关键内容与编码一起判；任一不满足都算不过。"""
    problems: list[str] = []
    if code != case.code:
        problems.append(f"{case.name}：退出码 {code}，期望 {case.code}")
    out, out_ok = _decode(stdout)
    err, err_ok = _decode(stderr)
    if not out_ok:
        problems.append(f"{case.name}：stdout 不是合法 UTF-8")
    if not err_ok:
        problems.append(f"{case.name}：stderr 不是合法 UTF-8")
    for stream, text in (("stdout", out), ("stderr", err)):
        if "Traceback (most recent call last)" in text:
            problems.append(f"{case.name}：{stream} 漏出堆栈")
    expected = case.stdout_is.format(version=version) if case.stdout_is else ""
    if expected and out.strip() != expected:
        problems.append(f"{case.name}：stdout 是 {out.strip()!r}，期望 {expected!r}")
    for piece in case.stdout_has:
        if piece not in out:
            problems.append(f"{case.name}：stdout 缺少「{piece}」")
    for piece in case.stdout_lacks:
        if piece in out:
            problems.append(f"{case.name}：stdout 不该出现「{piece}」")
    for piece in case.stderr_has:
        if piece not in err:
            problems.append(f"{case.name}：stderr 缺少「{piece}」")
    return problems
