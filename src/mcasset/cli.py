"""命令层：解析参数、组织输出、决定退出码。

本层不接触仓库，只把参数翻译成对下层模块的调用，并把结果渲染成文本。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from dataclasses import dataclass
from datetime import datetime

from . import config, manifest, order, paths, repo as repo_mod, sync, workspace
from .config import RepoScan, VersionRecord
from .errors import (
    EXIT_DIR_CONFLICT,
    EXIT_INDEX_MISSING,
    EXIT_INSTANCE_REQUIRED,
    EXIT_OK,
    EXIT_USAGE,
    EXIT_VERSION_NOT_FOUND,
    McassetError,
)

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
        if message.startswith("unrecognized arguments"):
            extras = message.partition(":")[2].split()
            if any(not item.startswith("-") for item in extras):
                print(
                    "如果这是 --only / --exclude 的取值：逗号后不要留空格，"
                    "也可以重复给出（--only textures --only lang）。",
                    file=sys.stderr,
                )
        print(f"请运行 {self.prog} --help 查看用法。", file=sys.stderr)
        raise SystemExit(EXIT_USAGE)


def build_parser() -> Parser:
    parser = Parser(
        prog=PROG,
        description="从本地已安装的 Minecraft 版本中提取资源。",
        epilog="MVP 命令：cfg / list / checkout。",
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
    return parser


def run(parser: Parser, argv: list[str] | None) -> int:
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return EXIT_OK
    if args.command == "cfg":
        return _cmd_cfg(args)
    if args.command == "list":
        return _cmd_list(args)
    if args.command == "checkout":
        return _cmd_checkout(args)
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
    multi = [
        version
        for version in sorted(records, key=lambda item: (order.natural_key(item), item))
        if len(records[version].instances) > 1
    ]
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


# --- list ---------------------------------------------------------------------

_PAGE_SIZE = 20


def _cmd_list(args: argparse.Namespace) -> int:
    config.load_config()  # 只用于判定「已配置」；展示数据全部来自扫描结果
    scan = config.load_scan()
    entries = sorted(
        scan.versions.items(),
        key=lambda item: order.version_order(item[1].index, item[0]),
    )

    if args.json:
        _print_json(scan, entries)
        return EXIT_OK

    if not entries:
        print("注意：没有可列出的版本，请确认仓库内容后重新执行 mcasset cfg。")
        return EXIT_OK

    if args.by_index:
        _render_by_index(entries, args.all)
    else:
        _render_table(entries, args.all)
    _print_notes(entries)
    return EXIT_OK


def _print_json(scan: RepoScan, entries: list[tuple[str, VersionRecord]]) -> None:
    versions: list[dict[str, object]] = []
    for version, record in entries:
        item: dict[str, object] = {
            "version": version,
            "index": record.index,
            "instances": len(record.instances),
            "consistent": record.consistent,
        }
        if not record.consistent:
            item["reason"] = record.reason
        if record.index is None:
            item["index_error"] = list(record.index_error or [])
        versions.append(item)

    payload = {
        "schema": config.SCHEMA,
        "repo": scan.repo,
        "scanned_at": scan.scanned_at,
        "count": len(versions),
        "versions": versions,
    }
    print(json.dumps(payload, ensure_ascii=True, indent=2))


def _render_table(entries: list[tuple[str, VersionRecord]], show_all: bool) -> None:
    version_width = max([len("VERSION")] + [len(version) for version, _ in entries])
    index_width = max([len("INDEX")] + [len(_index_cell(record)) for _, record in entries])
    instances_width = max(
        [len("INSTANCES")] + [len(str(len(record.instances))) for _, record in entries]
    )
    print(
        f"{'VERSION':<{version_width}}  {'INDEX':<{index_width}}  "
        f"{'INSTANCES':<{instances_width}}".rstrip()
    )

    visible = entries if show_all else entries[:_PAGE_SIZE]
    for version, record in visible:
        print(
            f"{version:<{version_width}}  {_index_cell(record):<{index_width}}  "
            f"{len(record.instances)}".rstrip()
        )
    if len(visible) < len(entries):
        print(f"…（共 {len(entries)} 项，用 --all 显示全部）")


def _render_by_index(entries: list[tuple[str, VersionRecord]], show_all: bool) -> None:
    version_width = max(len(version) for version, _ in entries)
    count_width = max(len(str(len(record.instances))) for _, record in entries)

    groups: dict[str | None, list[tuple[str, VersionRecord]]] = {}
    for version, record in entries:
        groups.setdefault(record.index, []).append((version, record))

    remaining = len(entries) if show_all else _PAGE_SIZE
    shown = 0
    for index, group in groups.items():
        if shown >= remaining:
            break
        label = "索引 -" if index is None else f"索引 {index}"
        suffix = "，不可检出" if index is None else ""
        print(f"{label}（{len(group)} 个版本{suffix}）")
        for version, record in group:
            if shown >= remaining:
                break
            print(f"  {version:<{version_width}}  {len(record.instances):>{count_width}} 个实例")
            shown += 1
    if shown < len(entries):
        print(f"…（共 {len(entries)} 项，用 --all 显示全部）")


def _print_notes(entries: list[tuple[str, VersionRecord]]) -> None:
    missing = sum(1 for _, record in entries if record.index is None)
    if missing:
        print(f"注意：{missing} 个版本缺少资源索引，不可检出。")

    inconsistent = sum(
        1 for _, record in entries if len(record.instances) > 1 and not record.consistent
    )
    if inconsistent:
        print(f"注意：{inconsistent} 个版本有多个实例且不一致，检出时需用 --instance 指定。")

    shared: dict[str, int] = {}
    for _, record in entries:
        if record.index is not None:
            shared[record.index] = shared.get(record.index, 0) + 1
    for index in sorted(
        (item for item, count in shared.items() if count > 1),
        key=lambda item: (order.natural_key(item), item),
    ):
        print(f"注意：索引 {index} 被 {shared[index]} 个版本共用，产出完全相同。")


def _index_cell(record: VersionRecord) -> str:
    return record.index if record.index is not None else "-"


# --- checkout -----------------------------------------------------------------


@dataclass
class _Run:
    """一次 checkout 的上下文，供渲染阶段使用。"""

    args: argparse.Namespace
    state: workspace.State | None
    version: str
    index: str
    scan: RepoScan
    scope: manifest.Scope
    target: dict[str, manifest.Entry]
    plan: workspace.Plan
    started: float
    covered: int = 0


def _cmd_checkout(args: argparse.Namespace) -> int:
    started = time.perf_counter()
    cfg = config.load_config()
    scan = config.load_scan()
    root = paths.normalize(os.getcwd())

    version = _resolve_version(args, scan)
    record = scan.versions[version]
    instance = _pick_instance(args, version, record)
    jar_abs, _ = repo_mod.instance_paths(cfg.repo, instance)

    state = workspace.load_state(root)
    _guard_dir(args, workspace.classify(root, cfg.repo, state), state, root)

    index, tried = repo_mod.resolve_index_of(cfg.repo, instance)
    if index is None:
        raise McassetError(
            EXIT_INDEX_MISSING,
            f"版本 {version} 找不到资源索引，已尝试 {'、'.join(tried) or '（无候选）'}。",
            "请确认仓库完整，或在启动器中启动一次游戏补全索引。",
        )
    _warn_index_drift(record, version, index)

    jar_size, jar_mtime_ns = paths.stat_ns(jar_abs) or (0, 0)
    cached = _obtain_manifest(args, version, index, instance, jar_abs, cfg.repo, jar_size, jar_mtime_ns)

    only = _scope_arg(args.only, "--only")
    exclude = _scope_arg(args.exclude, "--exclude")
    scope = manifest.Scope(only, exclude)
    target = scope.select(cached.files)
    for pattern in scope.unmatched(cached.files):
        _warn(f'范围 "{pattern}" 未匹配任何文件。')

    plan = workspace.plan(target, state, root, force=args.force)
    sync.check_space(plan, root)

    covered = 0
    if args.adopt and state is None:
        covered = sum(1 for write in plan.writes if paths.is_file(paths.join(root, write.path)))

    if not args.dry_run:
        sync.touch_marker(root)
        stats = sync.apply(plan, cfg.repo, jar_abs, root)
        fresh = workspace.next_state(
            state,
            plan,
            stats,
            repo=cfg.repo,
            version=version,
            index=index,
            checked_out_at=workspace.clock(),
        )
        if workspace.differs(state, fresh):
            workspace.save_state(root, fresh)

    run = _Run(args, state, version, index, scan, scope, target, plan, started, covered)
    _render_checkout(run)
    return EXIT_OK


def _scope_arg(values: list[str] | None, flag: str) -> list[str]:
    """解析范围参数。

    只认英文逗号：cmd 与 PowerShell 会把英文逗号当参数分隔符，全角逗号虽然能
    原样到达，却不会被切分——静默变成一个匹配不到任何文件的前缀，反而更危险。
    因此遇到全角逗号直接报错，并给出两种可用写法。
    """
    if not values:
        return []

    parsed: list[str] = []
    for text in values:
        if "，" in text or "、" in text:
            raise McassetError(
                EXIT_USAGE,
                f'{flag} 的取值含全角逗号或顿号："{text}"。',
                f"请改用英文逗号（{flag} textures,lang），或重复给出（{flag} textures {flag} lang）。",
            )
        items = manifest.parse_scope(text)
        if not items:
            raise McassetError(
                EXIT_USAGE,
                f"{flag} 的取值为空。",
                "请给出范围前缀，如 textures 或 textures,sounds。",
            )
        for item in items:
            if item not in parsed:
                parsed.append(item)
    return parsed


def _resolve_version(args: argparse.Namespace, scan: RepoScan) -> str:
    if not scan.versions:
        raise McassetError(
            EXIT_VERSION_NOT_FOUND,
            "扫描结果里没有任何版本。",
            "请先执行 mcasset cfg <仓库路径> 扫描仓库。",
        )

    match = manifest.resolve(args.version, {name: record.index for name, record in scan.versions.items()})
    if match.kind == "found" and match.version is not None:
        return match.version

    if match.kind == "ambiguous":
        raise McassetError(
            EXIT_VERSION_NOT_FOUND,
            f'版本 "{args.version}" 匹配到 {len(match.candidates)} 个候选，无法确定。',
            "请写出完整版本号：\n" + _candidate_text(match.candidates, args.all),
        )

    hint = "可用版本：\n" + _candidate_text(match.candidates, args.all)
    if _scan_expired(scan):
        hint += "\n扫描结果可能已过期，可重新执行 mcasset cfg 刷新。"
    raise McassetError(
        EXIT_VERSION_NOT_FOUND,
        f'版本 "{args.version}" 未找到。',
        hint,
    )


def _candidate_text(items: list[str], show_all: bool) -> str:
    ordered = sorted(items, key=lambda item: (order.natural_key(item), item))
    limit = len(ordered) if show_all else _PAGE_SIZE
    lines = [f"  {item}" for item in ordered[:limit]]
    if len(ordered) > limit:
        lines.append(f"  …（共 {len(ordered)} 项，用 --all 显示全部）")
    return "\n".join(lines)


def _scan_expired(scan: RepoScan) -> bool:
    try:
        moment = datetime.fromisoformat(scan.scanned_at)
    except (TypeError, ValueError):
        return False
    now = datetime.now(moment.tzinfo) if moment.tzinfo else datetime.now()
    return (now - moment).total_seconds() > 7 * 24 * 3600


def _pick_instance(args: argparse.Namespace, version: str, record: VersionRecord) -> str:
    if args.instance is not None:
        if args.instance not in record.instances:
            raise McassetError(
                EXIT_INSTANCE_REQUIRED,
                f"版本 {version} 没有名为 {args.instance} 的实例。",
                "可用实例：" + "、".join(record.instances) + "。",
            )
        return args.instance

    if not record.consistent:
        raise McassetError(
            EXIT_INSTANCE_REQUIRED,
            f"版本 {version} 有 {len(record.instances)} 个实例且不一致（{record.reason or '原因未知'}），"
            "无法确定使用哪个。",
            "请用 --instance 指定：" + "、".join(record.instances) + "。",
        )
    return record.selected


def _guard_dir(
    args: argparse.Namespace,
    status: workspace.DirStatus,
    state: workspace.State | None,
    root: str,
) -> None:
    if status is workspace.DirStatus.REPO_MISMATCH:
        where = state.repo if state is not None else "（未知）"
        raise McassetError(
            EXIT_DIR_CONFLICT,
            f"该目录的快照属于另一个仓库：{paths.display(where)}。",
            "请换一个空目录，或删除 .mcasset/ 后重新检出。",
        )
    if status is workspace.DirStatus.FOREIGN and not args.adopt:
        raise McassetError(
            EXIT_DIR_CONFLICT,
            f"当前目录已有 {workspace.content_count(root)} 项内容，且没有本工具的快照记录。",
            "请换一个空目录，或加 --adopt 接管该目录（既有文件不会被删除）。",
        )


def _warn_index_drift(record: VersionRecord, version: str, index: str) -> None:
    """扫描缓存的索引与实际解析不一致时提示，但始终用当前解析结果。"""
    if record.index == index:
        return
    if record.index is None:
        first = f"扫描结果中版本 {version} 缺少资源索引，本次按当前解析结果（{index}）检出。"
    else:
        first = (
            f"版本 {version} 的索引与扫描结果不一致"
            f"（扫描为 {record.index}，当前为 {index}），按当前结果检出。"
        )
    _warn(first + "\n扫描结果可能已过期，可重新执行 mcasset cfg 刷新。")


def _obtain_manifest(
    args: argparse.Namespace,
    version: str,
    index: str,
    instance: str,
    jar_abs: str,
    repo_root: str,
    jar_size: int,
    jar_mtime_ns: int,
) -> manifest.Manifest:
    path = manifest.cache_path(version)
    exists = paths.is_file(path)
    cached = manifest.load(path) if exists and not args.rebuild else None

    if cached is not None and not manifest.is_stale(
        cached, version, index, instance, jar_size, jar_mtime_ns
    ):
        print(f"复用清单：{version}（索引 {index}，来源 {instance}，{len(cached.files)} 条）")
        return cached

    label = f"{version}（索引 {index}，来源 {instance}）"
    print(f"清单已过期，正在重建：{label}" if exists else f"正在生成清单：{label}")
    built, warnings = manifest.build(repo_root, version, index, instance, jar_abs)
    for item in warnings:
        _warn(item)
    if not args.dry_run:
        manifest.save(path, built)
    return built


def _render_checkout(run: _Run) -> None:
    elapsed = time.perf_counter() - run.started
    plan = run.plan

    if run.state is None:
        print(
            f"已检出 {len(plan.writes)} 个文件，"
            f"共 {_size_text(plan.required_bytes)}，耗时 {elapsed:.1f} 秒"
        )
    else:
        print(f"当前版本：{run.state.version} → {run.version}")
        print(
            f"新增 {plan.added} 个，更新 {plan.updated} 个，"
            f"移除 {plan.removed} 个，跳过 {plan.skipped} 个"
        )
        if plan.empty:
            print("没有需要处理的文件。")
        else:
            print(f"共 {_size_text(plan.required_bytes)}，耗时 {elapsed:.1f} 秒")

    note = _scope_note(run.scope)
    if note:
        print(note)

    if run.covered:
        print(f"注意：接管目录，{run.covered} 个既有文件已被目标内容覆盖。")

    _warn_skips(run.args, plan, run.target)

    line = _shared_index_line(run.scan, run.index)
    if line:
        print(line)

    if run.args.dry_run:
        print("（预演，未写入任何文件）")


def _scope_note(scope: manifest.Scope) -> str | None:
    """范围限定决定了工作区内容，用一行话说清这件事，避免「删掉一万个文件」毫无交代。"""
    if scope.only and scope.exclude:
        return (
            f"注意：范围限定生效，工作区只保留 {'、'.join(scope.only)} 内、"
            f"且不在 {'、'.join(scope.exclude)} 范围内的文件。"
        )
    if scope.only:
        return f"注意：范围限定生效，工作区只保留 {'、'.join(scope.only)} 内的文件。"
    if scope.exclude:
        return f"注意：范围限定生效，工作区已移除 {'、'.join(scope.exclude)} 范围内的文件。"
    return None


def _warn_skips(
    args: argparse.Namespace,
    plan: workspace.Plan,
    target: dict[str, manifest.Entry],
) -> None:
    """按「本来要覆盖」与「本来要删除」分开报告，两种处置方式不同。"""
    if not plan.skips:
        return

    kept = [path for path in plan.skips if path in target]
    dropped = [path for path in plan.skips if path not in target]
    for paths_, verb, action in (
        (kept, "未覆盖", "如需覆盖"),
        (dropped, "未删除", "如需删除"),
    ):
        if not paths_:
            continue
        limit = len(paths_) if args.all else _PAGE_SIZE
        lines = [f"{len(paths_)} 个文件已被修改，{verb}："]
        lines.extend(f"  {path}" for path in paths_[:limit])
        if len(paths_) > limit:
            lines.append(f"…（共 {len(paths_)} 项，用 --all 显示全部）")
        lines.append(f"{action}，加 --force 重新执行。")
        _warn("\n".join(lines))


def _shared_index_line(scan: RepoScan, index: str) -> str | None:
    peers = sorted(
        (name for name, record in scan.versions.items() if record.index == index),
        key=lambda item: (order.natural_key(item), item),
    )
    if len(peers) < 2:
        return None
    if len(peers) <= 5:
        return f"注意：{_join_versions(peers)} 使用同一资源索引（{index}），产出完全相同。"
    return f"注意：索引 {index} 被 {len(peers)} 个版本共用（{'、'.join(peers[:3])} 等），产出完全相同。"


def _join_versions(names: list[str]) -> str:
    if len(names) == 1:
        return names[0]
    return "、".join(names[:-1]) + " 与 " + names[-1]


def _size_text(total: int) -> str:
    if total < 1024:
        return f"{total} B"
    if total < 1024**2:
        return f"{total / 1024:.1f} KB"
    if total < 1024**3:
        return f"{total / 1024**2:.1f} MB"
    return f"{total / 1024**3:.1f} GB"


def _warn(message: str) -> None:
    print(f"警告：{message}", file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
