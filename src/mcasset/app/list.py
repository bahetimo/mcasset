"""`list` 用例：读扫描结果并按展示顺序排好。

不实时扫描仓库——扫一次要几秒，列表要秒回。`VersionRecord` 从这个模块转出，
命令层渲染表格时标注元素类型用，不必直接依赖仓库域。
"""

from __future__ import annotations

from dataclasses import dataclass

from .. import repo as repo_mod
from .. import settings
from ..order import version_order
from ..repo import RepoScan, VersionRecord


@dataclass
class Listing:
    scan: RepoScan
    entries: list[tuple[str, VersionRecord]]


def collect() -> Listing:
    settings.load_config()  # 只用于判定「已配置」；展示数据全部来自扫描结果
    scan = repo_mod.load_scan()
    entries = sorted(
        scan.versions.items(),
        key=lambda item: version_order(item[1].index, item[0]),
    )
    return Listing(scan, entries)
