"""`cfg` 的输出：保存结果、实例一致性表、当前配置。"""

from __future__ import annotations

from ... import paths, settings
from ...app.cfg import Current, Outcome
from ...order import natural_key


def saved(outcome: Outcome) -> None:
    scan = outcome.scan
    print(f"配置已保存：{paths.display(outcome.target)}")
    print(f"扫描完成：{len(scan.versions)} 个游戏版本，{scan.index_count()} 个资源索引")
    consistency(outcome)


def consistency(outcome: Outcome) -> None:
    records = outcome.records
    multi = [
        version
        for version in sorted(records, key=lambda item: (natural_key(item), item))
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
            sizes = outcome.instance_sizes.get(version, {})
            name_width = max(len(name) for name in record.instances) + 2
            for name in record.instances:
                jar_size = sizes.get(name)
                shown = "缺失" if jar_size is None else f"{jar_size}"
                print(f"    {name:<{name_width}}{shown} 字节")
            print("  该版本检出时需用 --instance 指定实例。")


def show(current: Current) -> None:
    scan = current.scan
    print(f"仓库：{paths.display(current.repo)}")
    print(f"配置：{paths.display(settings.config_file())}")
    print(f"扫描：{scan.scanned_at}")
    print(f"版本：{len(scan.versions)} 个")
    print(f"索引：{scan.index_count()} 个")
