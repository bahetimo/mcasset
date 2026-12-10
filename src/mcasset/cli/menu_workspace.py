"""工作区选择：路径解析、创建确认、风险目录提示与进入。

启动与 `e` 重设共用同一条流程，差别只在默认值与取消语义：启动时取消退出菜单，
`e` 时取消保留原工作区。
"""

from __future__ import annotations

import os

from .. import paths
from ..errors import EXIT_USAGE
from . import console
from .menu_model import MenuExit, Session
from .menu_spec import clean_text, inside, overlap_text


def select(session: Session, default: str, base: str, *, startup: bool) -> str | None:
    """提示并进入工作区；`None` 表示取消（只可能出现在按 `e` 重设时）。"""
    while True:
        label = "回车使用启动目录" if startup else "回车保留当前工作区"
        tail = "q 退出" if startup else "q 取消"
        try:
            text = console.ask(f"工作区目录（{label} {paths.display(default)}，{tail}）：")
        except EOFError:
            raise MenuExit(EXIT_USAGE if startup else session.last) from None
        except KeyboardInterrupt:
            if startup:
                raise MenuExit(EXIT_USAGE) from None
            return None
        value = clean_text(text)
        if value.lower() == "q":
            if startup:
                raise MenuExit(EXIT_USAGE)
            return None
        target = paths.join(base, value) if value else default
        workspace = _prepare(session, target)
        if workspace is None:
            continue
        try:
            os.chdir(paths.fs(workspace))
        except OSError as exc:
            console.error(f"错误：无法进入工作区 {paths.display(workspace)}：{exc}。")
            continue
        return workspace


def restore(launch: str) -> None:
    """退出时回到启动目录；失败只警告，不覆盖原退出码。"""
    try:
        os.chdir(paths.fs(launch))
    except OSError as exc:
        console.warn(f"退出后无法回到启动目录：{exc}。")


def confirm(prompt: str, *, default_yes: bool) -> bool:
    """是 / 否确认；输入结束与 Ctrl+C 按「否」处理。"""
    try:
        answer = clean_text(console.ask(prompt)).lower()
    except (EOFError, KeyboardInterrupt):
        return False
    if not answer:
        return default_yes
    return answer == "y"


def _prepare(session: Session, target: str) -> str | None:
    """确认目录可创建、可进入且不是风险目录；`None` 表示重新提示。"""
    if not paths.exists(target):
        if not confirm("目录不存在，创建？(Y/n)：", default_yes=True):
            return None
        try:
            paths.makedirs(target)
        except OSError as exc:
            console.error(f"错误：无法创建目录：{exc}。")
            return None
    elif not paths.is_dir(target):
        console.error(f"错误：路径不是目录：{paths.display(target)}。")
        return None
    return target if _risks_ok(session, target) else None


def _risks_ok(session: Session, target: str) -> bool:
    """仓库重叠与安装目录两类风险逐项确认；任一项被拒绝即返回 False。"""
    overlap = overlap_text(target, session.repo)
    if overlap is not None:
        console.info(overlap)
        console.info("在此检出会把资源写进仓库。")
        if not confirm("仍要使用？(y/N)：", default_yes=False):
            return False
    if session.program_dir is not None and inside(target, session.program_dir):
        console.info(f"工作区位于 mcasset 所在目录：{paths.display(session.program_dir)}")
        console.info("在此检出会把资源写入安装目录。")
        if not confirm("仍要使用？(y/N)：", default_yes=False):
            return False
    return True
