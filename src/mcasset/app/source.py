"""检出与导出共用的步骤：清单获取、范围参数解析。

两者对「清单从哪来、范围参数怎么算」的要求完全一致：同一版本、同一索引、
同一实例必须得到同一份清单，否则导出内容与检出结果无法逐条对齐。放在这里
是为了让两处调用同一个实现，而不是各自复制一份。
"""

from __future__ import annotations

from .. import manifest, paths
from ..errors import EXIT_USAGE, McassetError
from . import Event, info, warn


def parse_scope_arg(values: list[str], flag: str) -> list[str]:
    """解析范围参数。

    只认英文逗号：cmd 与 PowerShell 会把英文逗号当参数分隔符，全角逗号虽然能
    原样到达，却不会被切分——静默变成一个匹配不到任何文件的前缀，反而更危险。
    """
    parsed: list[str] = []
    for text in values:
        if "，" in text or "、" in text:
            raise McassetError(
                EXIT_USAGE,
                f'{flag} 的取值含全角逗号或顿号："{text}"。',
                f"请改用英文逗号（{flag} textures,lang），"
                f"或重复给出（{flag} textures {flag} lang）。",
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


def obtain_manifest(
    events: list[Event],
    *,
    version: str,
    index: str,
    instance: str,
    jar_abs: str,
    repo_root: str,
    jar_size: int,
    jar_mtime_ns: int,
    rebuild: bool,
    dry_run: bool,
) -> manifest.Manifest:
    """取版本清单：缓存可用则复用，过期或强制重建时重新生成。"""
    path = manifest.cache_path(version)
    exists = paths.is_file(path)
    cached = manifest.load(path) if exists and not rebuild else None

    if cached is not None and not manifest.is_stale(
        cached, version, index, instance, jar_size, jar_mtime_ns
    ):
        events.append(
            info(f"复用清单：{version}（索引 {index}，来源 {instance}，{len(cached.files)} 条）")
        )
        return cached

    label = f"{version}（索引 {index}，来源 {instance}）"
    events.append(info(f"清单已过期，正在重建：{label}" if exists else f"正在生成清单：{label}"))
    built, warnings = manifest.build(repo_root, version, index, instance, jar_abs)
    events.extend(warn(item) for item in warnings)
    if not dry_run:
        manifest.save(path, built)
    return built
