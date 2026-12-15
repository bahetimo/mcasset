"""参数解析：子命令定义与报错文案。"""

from __future__ import annotations

import argparse
import re
import sys
from typing import NoReturn

from .. import __version__
from ..errors import EXIT_USAGE
from . import console

PROG = "mcasset"

# argparse 的原生报错是英文，这里翻译成与错误消息规范一致的文案；未覆盖的保持原文
_TRANSLATIONS = (
    (re.compile(r"^unrecognized arguments: (.+)$"), "无法识别的参数：{0}"),
    (re.compile(r"^the following arguments are required: (.+)$"), "缺少必需参数：{0}"),
    (re.compile(r"^invalid choice: (.+?) \(choose from (.+)\)$"), "无效的选项 {0}，可选值：{1}"),
    (re.compile(r"^argument (.+?): expected one argument$"), "参数 {0} 缺少取值"),
)


def _translate(message: str) -> str:
    for pattern, template in _TRANSLATIONS:
        matched = pattern.match(message)
        if matched:
            return template.format(*matched.groups())
    return message


class Parser(argparse.ArgumentParser):
    """参数错误一律以退出码 1 结束。

    argparse 默认以 2 退出，但 2 在本工具中表示「未配置 / 路径无效」。沿用默认值会让
    脚本无法把「用户打错命令」与「还没配置仓库」区分开，因此覆盖 error()。
    """

    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        console.error(f"错误：{_translate(message)}。")
        if message.startswith("unrecognized arguments"):
            extras = message.partition(":")[2].split()
            if any(not item.startswith("-") for item in extras):
                console.error(
                    "如果这是 --only / --exclude 的取值：逗号后不要留空格，"
                    "也可以重复给出（--only textures --only lang）。"
                )
        console.error(f"请运行 {self.prog} --help 查看用法。")
        raise SystemExit(EXIT_USAGE)


def build_parser() -> Parser:
    parser = Parser(
        prog=PROG,
        description="从本地已安装的 Minecraft 版本中提取资源。",
        epilog="命令：cfg / list / checkout / export / diff / verify / status / clean / menu。",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
        help="显示版本号并退出",
    )
    subparsers = parser.add_subparsers(dest="command", metavar="命令")

    cfg = subparsers.add_parser(
        "cfg",
        help="配置仓库并扫描版本",
        description="配置 Minecraft 仓库：校验结构、扫描版本与索引、检查实例一致性。",
        epilog="省略路径时显示当前配置。",
    )
    cfg.add_argument(
        "path",
        nargs="?",
        metavar="路径",
        help="仓库根目录（.minecraft）；省略时显示当前配置",
    )

    listing = subparsers.add_parser(
        "list",
        help="列出可检出的版本",
        description="按索引与版本的自然序列出已保存扫描结果中的游戏版本。",
        epilog="默认最多显示 20 行；用 --all 显示全部。",
    )
    listing.add_argument("--by-index", action="store_true", help="按索引分组显示")
    listing.add_argument("--json", action="store_true", help="输出机器可读的 JSON")
    listing.add_argument("--all", action="store_true", help="显示全部版本，不截断")

    checkout = subparsers.add_parser(
        "checkout",
        help="检出版本资源到当前目录",
        description="把指定版本的资源写入当前目录；目录已有本工具的快照时只处理差异。",
        epilog="默认检出完整资源；用 --only / --exclude 裁剪范围。",
    )
    checkout.add_argument("version", metavar="版本", help="版本号，或唯一对应某版本的索引 id")
    checkout.add_argument("--instance", metavar="名称", help="指定实例目录名，多实例不一致时必需")
    checkout.add_argument(
        "--only",
        action="append",
        metavar="列表",
        help="只保留指定范围，英文逗号分隔；可重复给出",
    )
    checkout.add_argument(
        "--exclude",
        action="append",
        metavar="列表",
        help="排除指定范围，英文逗号分隔；可重复给出",
    )
    checkout.add_argument("--force", action="store_true", help="覆盖被改动过的文件")
    checkout.add_argument("--adopt", action="store_true", help="接管已有内容的目录")
    checkout.add_argument("--dry-run", action="store_true", help="只计算并报告，不写任何文件")
    checkout.add_argument("--rebuild", action="store_true", help="忽略已缓存的清单")
    checkout.add_argument("--all", action="store_true", help="列表不截断")
    checkout.add_argument(
        "--progress", action="store_true", help="向 stderr 输出逐阶段、逐项目的实时进度明细"
    )

    export = subparsers.add_parser(
        "export",
        help="导出版本资源为压缩包",
        description="把指定版本的资源导出为单个 ZIP；省略版本时导出当前工作区快照。",
        epilog="默认 ZIP_STORED；用 --compress 启用 DEFLATE。",
    )
    export.add_argument("version", nargs="?", metavar="版本", help="版本号；省略时以当前工作区为源")
    export.add_argument("--instance", metavar="名称", help="指定实例目录名，多实例不一致时必需")
    export.add_argument(
        "--only",
        action="append",
        metavar="列表",
        help="只保留指定范围，英文逗号分隔；可重复给出",
    )
    export.add_argument(
        "--exclude",
        action="append",
        metavar="列表",
        help="排除指定范围，英文逗号分隔；可重复给出",
    )
    export.add_argument(
        "--output",
        metavar="路径",
        help="输出文件路径；省略时为当前目录下 <版本>.zip",
    )
    export.add_argument("--compress", action="store_true", help="用 DEFLATE 压缩条目")
    export.add_argument("--force", action="store_true", help="覆盖已存在的输出文件")
    export.add_argument("--dry-run", action="store_true", help="只计算并报告，不写任何文件")
    export.add_argument("--rebuild", action="store_true", help="忽略已缓存的清单")
    export.add_argument("--all", action="store_true", help="候选与改动/缺失列表不截断")
    export.add_argument(
        "--progress", action="store_true", help="向 stderr 输出逐阶段、逐项目的实时进度明细"
    )

    diff = subparsers.add_parser(
        "diff",
        help="比较版本或工作区差异",
        description="比较两个版本的资源清单，或比较当前工作区与目标版本的差异。",
        epilog="省略第二个版本时比较当前工作区；用 --only / --exclude 裁剪范围。",
    )
    diff.add_argument("version_a", metavar="版本A", help="第一个版本；工作区模式下是目标版本")
    diff.add_argument(
        "version_b",
        nargs="?",
        metavar="版本B",
        help="第二个版本；省略时比较当前工作区与版本A",
    )
    diff.add_argument("--instance", metavar="名称", help="工作区模式指定目标版本的实例")
    diff.add_argument("--instance-a", metavar="名称", help="两版本模式指定版本A的实例")
    diff.add_argument("--instance-b", metavar="名称", help="两版本模式指定版本B的实例")
    diff.add_argument(
        "--only",
        action="append",
        metavar="列表",
        help="只比较指定范围，英文逗号分隔；可重复给出",
    )
    diff.add_argument(
        "--exclude",
        action="append",
        metavar="列表",
        help="排除指定范围，英文逗号分隔；可重复给出",
    )
    diff.add_argument("--rebuild", action="store_true", help="忽略已缓存的清单")
    diff.add_argument("--all", action="store_true", help="差异列表不截断")

    verify = subparsers.add_parser(
        "verify",
        help="校验清单引用",
        description="校验已缓存清单引用的内容是否仍存在于仓库。",
        epilog="省略版本时使用当前工作区；用 --total 校验全部清单缓存。",
    )
    verify.add_argument(
        "version",
        nargs="?",
        metavar="版本",
        help="版本号；省略时取当前工作区快照的版本",
    )
    verify.add_argument("--total", action="store_true", help="校验全部清单缓存")
    verify.add_argument("--all", action="store_true", help="缺失与体积不符列表不截断")
    verify.add_argument(
        "--progress", action="store_true", help="向 stderr 输出逐阶段、逐项目的实时进度明细"
    )

    status = subparsers.add_parser(
        "status",
        help="报告当前工作区快照状态",
        description="报告当前目录工作区快照的版本、文件数，以及已修改与缺失的文件数。",
        epilog="默认最多显示 20 行；用 --all 显示全部。",
    )
    status.add_argument("--all", action="store_true", help="已修改与缺失列表不截断")

    clean = subparsers.add_parser(
        "clean",
        help="清理当前工作区快照",
        description="删除本工具写入的快照文件，保留用户改动过的文件与自建文件。",
        epilog="清理后 .mcasset/ 一并移除；用 --dry-run 只预览，不删任何文件。",
    )
    clean.add_argument("--force", action="store_true", help="删除被改动过的文件")
    clean.add_argument("--dry-run", action="store_true", help="只计算并报告，不删任何文件")
    clean.add_argument("--all", action="store_true", help="跳过与强制删除列表不截断")
    clean.add_argument(
        "--progress", action="store_true", help="向 stderr 输出逐阶段、逐项目的实时进度明细"
    )

    subparsers.add_parser(
        "menu",
        help="进入交互式引导菜单",
        description="逐项引导配置仓库、选择工作区，并按编号执行其他命令。",
        epilog="无参数运行 mcasset 时，在终端中也会进入本菜单。",
    )
    return parser
