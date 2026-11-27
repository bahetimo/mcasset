"""命令层：解析参数、组织输出、决定退出码。

本层不接触仓库，只把参数翻译成对下层模块的调用，并把结果渲染成文本。
"""

from __future__ import annotations

import argparse
import re
import sys

from . import config, paths, repo as repo_mod
from .config import RepoScan, VersionRecord
from .errors import EXIT_INDEX_MISSING, EXIT_OK, EXIT_USAGE, McassetError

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

    def error(self, message: str) -> None:
        self.print_usage(sys.stderr)
        print(f"错误：{_translate(message)}。", file=sys.stderr)
        print(f"请运行 {self.prog} --help 查看用法。", file=sys.stderr)
        raise SystemExit(EXIT_USAGE)


def build_parser() -> Parser:
    parser = Parser(
        prog=PROG,
        description="从本地已安装的 Minecraft 版本中提取资源。",
        epilog="MVP 命令：cfg / list / checkout（list 与 checkout 尚未实现）。",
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
    return parser


def run(parser: Parser, argv: list[str] | None) -> int:
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return EXIT_OK
    if args.command == "cfg":
        return _cmd_cfg(args)
    parser.error(f"未知命令：{args.command}")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        return run(parser, argv)
    except McassetError as err:
        print(err.render(), file=sys.stderr)
        return err.exit_code
    except Exception as exc:  # noqa: BLE001 - 兜底，保证不把堆栈暴露给用户
        print(f"错误：执行命令时发生未预期的错误：{exc}", file=sys.stderr)
        print("这不是预期内的情况，请记录执行的命令与完整输出后再反馈。", file=sys.stderr)
        return EXIT_USAGE


# --- cfg ----------------------------------------------------------------------


def _cmd_cfg(args: argparse.Namespace) -> int:
    if args.path is None:
        return _show_config()
    return _configure(args.path)


def _configure(raw_path: str) -> int:
    target = paths.normalize(raw_path)
    repo_mod.validate(target)
    result = repo_mod.scan(target)
    records = result.versions

    for warning in result.warnings:
        print(f"警告：{warning}", file=sys.stderr)

    missing_index = [version for version, record in records.items() if record.index is None]
    for version in missing_index:
        tried = "、".join(records[version].index_error or []) or "（无候选）"
        print(f"警告：版本 {version} 找不到资源索引，已尝试 {tried}。", file=sys.stderr)
    if missing_index:
        print("该版本仍会出现在 mcasset list 中（索引列显示 -），但无法检出。", file=sys.stderr)

    if records and len(missing_index) == len(records):
        raise McassetError(
            EXIT_INDEX_MISSING,
            "所有版本都找不到资源索引。",
            "请确认该目录是完整的 .minecraft 仓库，或在启动器中启动一次游戏后重试。",
        )

    scan = RepoScan(repo=target, scanned_at=config.now_iso(), versions=records)
    config.save_config(target)
    config.save_scan(scan)

    print(f"配置已保存：{paths.display(target)}")
    print(f"扫描完成：{len(records)} 个游戏版本，{scan.index_count()} 个资源索引")
    _print_consistency(records, result.instance_sizes)
    return EXIT_OK


def _print_consistency(
    records: dict[str, VersionRecord],
    instance_sizes: dict[str, dict[str, int | None]],
) -> None:
    multi = [version for version in sorted(records) if len(records[version].instances) > 1]
    print("实例一致性检查：")
    if not multi:
        print("  无多实例版本。")
        return

    width = max(10, max(len(version) for version in multi) + 2)
    for version in multi:
        record = records[version]
        verdict = "全部一致" if record.consistent else (record.reason or "不一致")
        print(f"  {version:<{width}}{len(record.instances)} 个实例，{verdict}")
        if not record.consistent:
            sizes = instance_sizes.get(version, {})
            name_width = max(len(name) for name in record.instances) + 2
            for name in record.instances:
                jar_size = sizes.get(name)
                shown = "缺失" if jar_size is None else f"{jar_size}"
                print(f"    {name:<{name_width}}{shown} 字节")
            print("  该版本检出时需用 --instance 指定实例。")


def _show_config() -> int:
    cfg = config.load_config()
    scan = config.load_scan()
    print(f"仓库：{paths.display(cfg.repo)}")
    print(f"配置：{paths.display(config.config_file())}")
    print(f"扫描：{scan.scanned_at}")
    print(f"版本：{len(scan.versions)} 个")
    print(f"索引：{scan.index_count()} 个")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
