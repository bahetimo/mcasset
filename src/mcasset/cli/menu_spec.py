"""菜单表、参数组装与菜单自用的文本工具。

每条命令的主参数写成数据而不是一串分支：提示文案、对应开关与校验类型都放在
`ITEMS` 里，新增命令只加一条记录。这里不碰文件系统，也不认识 argparse。
"""

from __future__ import annotations

import shlex
import unicodedata
from dataclasses import dataclass

from .. import paths


@dataclass(frozen=True)
class Field:
    """一个主参数提示。

    `flag` 为 `None` 表示位置参数，否则按「开关 + 取值」追加。
    `kind` 决定就地校验的类型：`text` 不校验，其余交给 `menu_check`。
    """

    label: str
    flag: str | None = None
    required: bool = False
    kind: str = "text"


@dataclass(frozen=True)
class Item:
    """菜单里的一条命令。"""

    number: str
    command: str
    title: str
    fields: tuple[Field, ...] = ()


ITEMS: dict[str, Item] = {
    "1": Item(
        "1",
        "cfg",
        "配置仓库",
        (Field("仓库路径（默认当前配置）", kind="dir"),),
    ),
    "2": Item("2", "list", "列出可检出对象"),
    "3": Item(
        "3",
        "checkout",
        "检出资源",
        (
            Field("版本（可先选编号 2 查看版本列表）", required=True, kind="version"),
            Field("实例 --instance（可留空）", "--instance", kind="instance"),
            Field("只保留范围 --only（可留空）", "--only", kind="scope"),
            Field("排除范围 --exclude（可留空）", "--exclude", kind="scope"),
        ),
    ),
    "4": Item(
        "4",
        "export",
        "导出 ZIP",
        (
            Field("版本（可留空，回车表示以工作区为源）", kind="version"),
            Field("实例 --instance（可留空）", "--instance", kind="instance"),
            Field("输出路径 --output（可留空）", "--output"),
            Field("只保留范围 --only（可留空）", "--only", kind="scope"),
            Field("排除范围 --exclude（可留空）", "--exclude", kind="scope"),
        ),
    ),
    "5": Item(
        "5",
        "diff",
        "比较差异",
        (
            Field("版本 A", required=True, kind="version"),
            Field("版本 B（可留空，回车表示比较工作区）", kind="version"),
            Field("只保留范围 --only（可留空）", "--only", kind="scope"),
            Field("排除范围 --exclude（可留空）", "--exclude", kind="scope"),
        ),
    ),
    "6": Item(
        "6",
        "verify",
        "校验清单",
        (Field("版本（可留空，回车表示用工作区快照）", kind="version"),),
    ),
    "7": Item("7", "status", "查询状态"),
    "8": Item("8", "clean", "清理快照"),
}


def build_argv(item: Item, values: list[str], extras: list[str]) -> list[str]:
    """把字段取值与附加选项拼成一次正常命令调用：命令 → 位置参数 → 带值参数 → 附加选项。"""
    argv = [item.command]
    for field, value in zip(item.fields, values, strict=True):
        if not value:
            continue
        if field.flag is None:
            argv.append(value)
        else:
            argv.extend((field.flag, value))
    argv.extend(extras)
    return argv


def split_options(text: str) -> list[str]:
    """按空白切分附加选项；引号内空白不切分，反斜杠按字面保留。

    只做分词，不做变量、通配符或命令替换；引号不配对时抛 `ValueError`。
    """
    lexer = shlex.shlex(text, posix=True)
    lexer.whitespace_split = True
    lexer.escape = ""
    return list(lexer)


def quote_argv(argv: list[str]) -> str:
    """把参数拼成可读的一行；含空白的取值加引号，便于确认实际命令。"""
    return " ".join(f'"{item}"' if any(ch.isspace() for ch in item) else item for item in argv)


def clean_text(text: str) -> str:
    """去掉首尾空白与一对匹配的引号。"""
    value = text.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1].strip()
    return value


def choice_key(text: str) -> str:
    """菜单选择键：全角数字与字母折成半角，再去空白、转小写。"""
    return unicodedata.normalize("NFKC", text).strip().lower()


def pad(text: str, width: int) -> str:
    """按终端显示宽度补空格：全角字符占两列。"""
    used = sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)
    return text + " " * max(1, width - used)


def overlap_text(target: str, repo: str) -> str | None:
    """工作区与仓库重叠时返回说明，否则返回 `None`。

    相等、工作区在仓库内、仓库在工作区内都算重叠；比较按平台的大小写规则。
    """
    left = paths.match_key(paths.normalize(target))
    right = paths.match_key(paths.normalize(repo))
    if left == right:
        return f"工作区与仓库是同一目录：{paths.display(repo)}"
    if left.startswith(right + "/"):
        return f"工作区位于仓库内：{paths.display(repo)}"
    if right.startswith(left + "/"):
        return f"工作区包含仓库：{paths.display(repo)}"
    return None


def inside(target: str, base: str) -> bool:
    """`target` 等于 `base` 或位于其内。"""
    left = paths.match_key(paths.normalize(target))
    right = paths.match_key(paths.normalize(base))
    return left == right or left.startswith(right + "/")
