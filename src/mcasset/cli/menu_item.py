"""选中编号之后：收集参数、就地校验、危险确认、执行与失败重试。

字段校验只调用 `menu_check`，执行只经 `boundary.guard`；本模块不判断业务规则，
只决定「问什么、问几次、结果怎么折算成退出码」。
"""

from __future__ import annotations

from ..errors import EXIT_OK, EXIT_USAGE
from . import console, menu_check
from .boundary import guard
from .menu_model import RETRY_CODES, MenuExit, Session
from .menu_spec import Field, Item, build_argv, clean_text, quote_argv, split_options
from .menu_workspace import confirm


def run_item(session: Session, item: Item, run_command) -> None:
    """执行一条菜单命令；取消、失败与重试都在这里收束。"""
    previous: list[str] | None = None
    extras = ""
    while True:
        collected = _collect(session, item, previous, extras)
        if collected is None:
            return
        argv, values, extras = collected
        if not _execute(session, argv, run_command):
            return
        if session.last not in RETRY_CODES:
            return
        if not confirm("参数可调整后重试？(Y/n)：", default_yes=True):
            return
        previous = values


def _collect(
    session: Session, item: Item, previous: list[str] | None, extras: str
) -> tuple[list[str], list[str], str] | None:
    """逐项收集主参数与附加选项；`None` 表示放弃当前命令。"""
    if any(field.kind in ("version", "instance") for field in item.fields):
        scan = menu_check.refresh()
        if scan is not None:
            session.scan = scan
    values: list[str] = []
    context: dict[str, object] = {}
    for index, field in enumerate(item.fields):
        default = previous[index] if previous and index < len(previous) else ""
        if not default and field.kind == "dir":
            default = session.repo
        value = _ask_field(session, field, default, context)
        if value is None:
            return None
        values.append(value)
    parsed = _ask_extras(session, extras)
    if parsed is None:
        return None
    tokens, extras = parsed
    return build_argv(item, values, tokens), values, extras


def _ask_field(
    session: Session, field: Field, default: str, context: dict[str, object]
) -> str | None:
    while True:
        shown = f"{field.label}（回车沿用 {default}）：" if default else f"{field.label}："
        try:
            text = console.ask(shown)
        except EOFError:
            raise MenuExit(session.last) from None
        except KeyboardInterrupt:
            return None
        value = clean_text(text)
        if value.lower() == "q":
            return None
        if not value:
            if default:
                value = default
            elif field.required:
                console.info("该项必填，请重新输入。")
                continue
            else:
                return ""
        if field.kind == "text":
            return value
        checked, error = menu_check.check(session.scan, field, value, context)
        if error is not None:
            console.error(error.render())
            default = ""
            continue
        return checked


def _ask_extras(session: Session, default: str) -> tuple[list[str], str] | None:
    while True:
        suffix = f"，回车沿用 {default}" if default else ""
        try:
            text = console.ask(f"附加选项（可留空，如 --dry-run；q 取消{suffix}）：")
        except EOFError:
            raise MenuExit(session.last) from None
        except KeyboardInterrupt:
            return None
        text = text.strip()
        if text.lower() == "q":
            return None
        if not text:
            text = default
        if not text:
            return [], ""
        try:
            tokens = split_options(text)
        except ValueError as exc:
            console.error(f"错误：附加选项无法解析：{exc}。")
            continue
        return tokens, text


def _execute(session: Session, argv: list[str], run_command) -> bool:
    """危险操作先确认再执行；返回是否真的执行过。"""
    if _needs_confirm(argv):
        console.info("将执行：" + quote_argv(["mcasset", *argv]))
        if not confirm("确认执行？(y/N)：", default_yes=False):
            return False
    session.last = run_once(run_command, argv)
    return True


def _needs_confirm(argv: list[str]) -> bool:
    if "--dry-run" in argv:
        return False
    return argv[0] == "clean" or "--force" in argv or "--adopt" in argv


def run_once(run_command, argv: list[str]) -> int:
    """执行一条命令；参数解析的 `SystemExit` 与中断都折算成退出码。"""
    try:
        return guard(lambda: run_command(argv))
    except SystemExit as stopped:
        return _exit_code(stopped.code)
    except KeyboardInterrupt:
        return EXIT_USAGE


def _exit_code(code: object) -> int:
    if isinstance(code, int):
        return code
    return EXIT_OK if code is None else EXIT_USAGE
