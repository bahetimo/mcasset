"""`cfg` 的输出：保存结果、实例一致性表、当前配置。"""

from __future__ import annotations

from ... import paths, settings
from ...app.cfg import Current, Outcome
from ...order import natural_key
from .. import console


def saved(outcome: Outcome) -> None:
    scan = outcome.scan
    console.info(f"配置已保存：{paths.display(outcome.target)}")
    console.info(f"扫描完成：{len(scan.versions)} 个游戏版本，{scan.index_count()} 个资源索引")
    consistency(outcome)


def consistency(outcome: Outcome) -> None:
    records = outcome.records
    multi = [
        version
        for version in sorted(records, key=lambda item: (natural_key(item), item))
        if len(records[version].instances) > 1
    ]
    console.info("实例一致性检查：")
    if not multi:
        console.info("  无多实例版本。")
        return

    width = max(10, max(len(version) for version in multi) + 2)
    for version in multi:
        record = records[version]
        verdict = "全部一致" if record.consistent else (record.reason or "不一致")
        console.info(f"  {version:<{width}}{len(record.instances)} 个实例，{verdict}")
        if not record.consistent:
            sizes = outcome.instance_sizes.get(version, {})
            name_width = max(len(name) for name in record.instances) + 2
            for name in record.instances:
                jar_size = sizes.get(name)
                shown = "缺失" if jar_size is None else f"{jar_size}"
                console.info(f"    {name:<{name_width}}{shown} 字节")
            console.info("  该版本检出时需用 --instance 指定实例。")


def show(current: Current) -> None:
    scan = current.scan
    console.info(f"仓库：{paths.display(current.repo)}")
    console.info(f"配置：{paths.display(settings.config_file())}")
    console.info(f"扫描：{scan.scanned_at}")
    console.info(f"版本：{len(scan.versions)} 个")
    console.info(f"索引：{scan.index_count()} 个")
