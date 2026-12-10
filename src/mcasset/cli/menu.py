"""交互式引导菜单：启动检查、工作区选择与编号循环。

菜单只做输入与转发：版本、实例与范围的就地校验直接调用用例层的同一份函数，
不另立规则；某条命令失败也不会掀掉整个会话。工作区在本进程内用当前目录表示，
退出时恢复启动目录。
"""

from __future__ import annotations

import os
import sys

from .. import paths
from ..app import cfg as cfg_use_case
from ..errors import EXIT_NOT_CONFIGURED, EXIT_USAGE, McassetError
from . import console, menu_workspace
from .menu_item import run_item, run_once
from .menu_model import MenuExit, Session
from .menu_spec import ITEMS, choice_key, clean_text, pad

TITLE_WIDTH = 18


def start(run_command, program_dir: str | None = None) -> int:
    """进入菜单；`run_command` 接收 argv 列表并返回退出码。"""
    if sys.stdin is None:
        raise McassetError(
            EXIT_USAGE,
            "菜单需要可读取的标准输入。",
            "请在终端中运行 mcasset，或直接执行 mcasset <命令>。",
        )
    launch = os.getcwd()
    session = Session(launch, program_dir if program_dir is not None else _program_dir())
    try:
        session.repo, session.scan = _ensure_configured(session, run_command)
        workspace = menu_workspace.select(session, launch, launch, startup=True)
        if workspace is None:
            raise MenuExit(EXIT_USAGE)
        os.chdir(paths.fs(workspace))
        session.workspace = workspace
        return _loop(session, run_command)
    except MenuExit as stopped:
        return stopped.code
    finally:
        menu_workspace.restore(launch)


def _program_dir() -> str | None:
    """独立可执行文件运行时返回其所在目录；其余运行方式返回 `None`。"""
    if not getattr(sys, "frozen", False) or not sys.executable:
        return None
    return paths.normalize(os.path.dirname(sys.executable))


def _ensure_configured(session: Session, run_command) -> tuple[str, object]:
    """按需引导 `cfg`，直到配置、扫描结果与仓库路径都可用。"""
    default: str | None = None
    last = EXIT_NOT_CONFIGURED
    while True:
        try:
            current = cfg_use_case.current()
        except McassetError as error:
            if error.exit_code != EXIT_NOT_CONFIGURED:
                raise
        else:
            default = current.repo
            if paths.is_dir(current.repo):
                return current.repo, current.scan
        path = _prompt_repo(default, last)
        last = run_once(run_command, ["cfg", path])


def _prompt_repo(default: str | None, fallback: int) -> str:
    while True:
        hint = f"，回车使用 {paths.display(default)}" if default else ""
        try:
            text = console.ask(f"仓库路径（.minecraft 根目录{hint}，q 退出）：")
        except (EOFError, KeyboardInterrupt):
            raise MenuExit(fallback) from None
        value = clean_text(text)
        if value.lower() == "q":
            raise MenuExit(fallback)
        if not value:
            if default:
                value = default
            else:
                console.info("仓库路径不能为空。")
                continue
        target = paths.join(os.getcwd(), value)
        if not paths.is_dir(target):
            console.error(f"错误：目录不存在：{paths.display(target)}。")
            console.error("请给出 .minecraft 根目录。")
            continue
        return target


def _loop(session: Session, run_command) -> int:
    while True:
        _render(session)
        try:
            text = console.ask("请选择命令（0 退出，e 重设工作区）：")
        except (EOFError, KeyboardInterrupt):
            return session.last
        key = choice_key(text)
        if key in ("0", "q"):
            return session.last
        if key == "e":
            workspace = menu_workspace.select(
                session, session.workspace, session.workspace, startup=False
            )
            if workspace is not None:
                session.workspace = workspace
                console.info("")
            continue
        item = ITEMS.get(key)
        if item is None:
            console.info("编号无效，请输入 0–8 或 e。")
            continue
        run_item(session, item, run_command)
        console.info("")


def _render(session: Session) -> None:
    console.info("mcasset 引导菜单")
    console.info(f"仓库：{paths.display(session.repo)}")
    console.info(f"工作区：{paths.display(session.workspace)}")
    console.info("")
    for item in ITEMS.values():
        console.info(f"  {item.number}) {pad(item.title, TITLE_WIDTH)}{item.command}")
    console.info("  e) 重新设置工作区")
    console.info("  0) 退出")
    console.info("")
