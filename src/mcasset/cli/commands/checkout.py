"""`checkout`：把「配置 → 版本 → 实例 → 目录 → 索引 → 清单 → 范围 → 计划 → 空间 → 执行 → 状态」串起来。"""

from __future__ import annotations

import argparse
import os
import time
from datetime import datetime

from ... import clock, manifest, materialize, paths, settings, workspace
from ... import repo as repo_mod
from ...repo import RepoScan, VersionRecord
from ...errors import (
    EXIT_DIR_CONFLICT,
    EXIT_INDEX_MISSING,
    EXIT_INSTANCE_REQUIRED,
    EXIT_OK,
    EXIT_USAGE,
    EXIT_VERSION_NOT_FOUND,
    McassetError,
)
from .. import console
from ..render import checkout as render


def run(args: argparse.Namespace) -> int:
    started = time.perf_counter()
    cfg = settings.load_config()
    scan = repo_mod.load_scan()
    root = paths.normalize(os.getcwd())

    version = _resolve_version(args, scan)
    record = scan.versions[version]
    instance = _pick_instance(args, version, record)
    # 默认实例走扫描记录里的真实路径；--instance 指定其他实例时按命名约定拼接
    jar_rel = record.jar_path if instance == record.selected else repo_mod.instance_jar_rel(instance)
    jar_abs = paths.join(cfg.repo, jar_rel)

    state = workspace.load_state(root)
    _guard_dir(args, workspace.classify(root, cfg.repo, state), state, root)

    index, tried = repo_mod.resolve_index_of(cfg.repo, jar_rel)
    if index is None:
        raise McassetError(
            EXIT_INDEX_MISSING,
            f"版本 {version} 找不到资源索引，已尝试 {'、'.join(tried) or '（无候选）'}。",
            "请确认仓库完整，或在启动器中启动一次游戏补全索引。",
        )
    _warn_index_drift(record, version, index)

    jar_size, jar_mtime_ns = paths.stat_ns(jar_abs) or (0, 0)
    cached = _obtain_manifest(
        args, version, index, instance, jar_abs, cfg.repo, jar_size, jar_mtime_ns
    )

    only = _scope_arg(args.only, "--only")
    exclude = _scope_arg(args.exclude, "--exclude")
    scope = manifest.Scope(only, exclude)
    target = scope.select(cached.files)
    for pattern in scope.unmatched(cached.files):
        console.warn(f'范围 "{pattern}" 未匹配任何文件。')

    plan = workspace.plan(target, state, root, force=args.force)
    materialize.check_space(plan, root)

    covered = 0
    if args.adopt and state is None:
        covered = sum(1 for write in plan.writes if paths.is_file(paths.join(root, write.path)))

    if not args.dry_run:
        materialize.touch_marker(root)
        stats = materialize.apply(plan, cfg.repo, jar_abs, root)
        fresh = workspace.next_state(
            state,
            plan,
            stats,
            repo=cfg.repo,
            version=version,
            index=index,
            checked_out_at=clock.now_iso(),
        )
        if workspace.differs(state, fresh):
            workspace.save_state(root, fresh)

    render.report(
        render.Run(args, state, version, index, scan, scope, target, plan, started, covered)
    )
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

    match = repo_mod.resolve(
        args.version, {name: record.index for name, record in scan.versions.items()}
    )
    if match.kind == "found" and match.version is not None:
        return match.version

    if match.kind == "ambiguous":
        raise McassetError(
            EXIT_VERSION_NOT_FOUND,
            f'版本 "{args.version}" 匹配到 {len(match.candidates)} 个候选，无法确定。',
            "请写出完整版本号：\n" + render.candidates_text(match.candidates, args.all),
        )

    hint = "可用版本：\n" + render.candidates_text(match.candidates, args.all)
    if _scan_expired(scan):
        hint += "\n扫描结果可能已过期，可重新执行 mcasset cfg 刷新。"
    raise McassetError(
        EXIT_VERSION_NOT_FOUND,
        f'版本 "{args.version}" 未找到。',
        hint,
    )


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
    console.warn(first + "\n扫描结果可能已过期，可重新执行 mcasset cfg 刷新。")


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
        console.warn(item)
    if not args.dry_run:
        manifest.save(path, built)
    return built
