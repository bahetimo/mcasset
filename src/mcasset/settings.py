"""全局配置文件：位置与 `<MCASSET_HOME>/config.json`。

只管「仓库路径记在哪」。仓库扫描结果的读写随版本与索引的数据模型一起放在
`repo` 里——那份文件的字段由仓库域定义，读写跟着数据走，才不会出现基础模块
反向依赖领域模型的情况。

schema 兼容规则：文件比本工具新时必须以退出码 10 拒绝，不得静默降级；
语法或字段错误以退出码 11 报出，并给出恢复指引。
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass

from . import jsonfile, paths
from .errors import EXIT_NOT_CONFIGURED, McassetError

SCHEMA = 1

CONFIG_NAME = "config.json"

_SPEC = jsonfile.Spec(CONFIG_NAME, SCHEMA, "删除该文件后重新执行 mcasset cfg <仓库路径>。")


# --- 位置 ---------------------------------------------------------------------


def home() -> str:
    """全局目录：`MCASSET_HOME` 优先，其次按平台取默认位置。

    Windows 用 `%APPDATA%/mcasset`（缺失时退回 `~/mcasset`），macOS 用
    `~/Library/Application Support/mcasset`，其它平台用 `~/mcasset`。
    """
    override = os.environ.get("MCASSET_HOME")
    if override:
        return paths.normalize(override)
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        base = appdata if appdata else os.path.expanduser("~")
        return paths.join(base, "mcasset")
    if sys.platform == "darwin":
        return paths.join(os.path.expanduser("~"), "Library", "Application Support", "mcasset")
    return paths.join(os.path.expanduser("~"), "mcasset")


def config_file() -> str:
    return paths.join(home(), CONFIG_NAME)


# --- config.json --------------------------------------------------------------


@dataclass(frozen=True)
class Config:
    repo: str


def load_config() -> Config:
    data = jsonfile.read_object(config_file(), _SPEC)
    if data is None:
        raise McassetError(
            EXIT_NOT_CONFIGURED,
            "尚未配置仓库。",
            "请执行 mcasset cfg <仓库路径> 完成配置。",
        )
    jsonfile.schema_of(data, _SPEC)
    return Config(repo=paths.normalize(jsonfile.require_str(data, "repo", _SPEC)))


def save_config(repo: str) -> None:
    paths.write_json(config_file(), {"schema": SCHEMA, "repo": paths.normalize(repo)})
