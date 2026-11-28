"""JSON 文件的公共读取层：顶层对象、schema 拒绝、字段断言。

四个数据文件（配置、扫描结果、清单、工作区状态）共用同一套判定：文件比本工具新
时以退出码 10 拒绝，不得静默降级；语法或字段错误以退出码 11 报出，并给出恢复指引。

此前每个模块各写一份，已经漂移：配置侧漏捕 `OSError`，同一类权限错误会落到
「未分类」的退出码 1，而清单与状态侧报 11。合并后只有一个答案。
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from . import paths
from .errors import EXIT_CORRUPT, EXIT_SCHEMA_TOO_NEW, McassetError


@dataclass(frozen=True)
class Spec:
    """一个文件的自述：在消息里怎么称呼它、当前格式版本、坏了怎么恢复。"""

    name: str
    schema: int
    recovery: str


def corrupt(spec: Spec, detail: str) -> McassetError:
    return McassetError(EXIT_CORRUPT, f"{spec.name}的内容不符合预期：{detail}。", spec.recovery)


def read_object(path: str, spec: Spec) -> dict[str, object] | None:
    """读取顶层对象；文件不存在返回 `None`。

    语法错误与非 UTF-8 一律按损坏报出。`OSError` 也归到这一类：读不到文件和
    内容不合预期对用户是同一件事——该文件不可用，按恢复指引处理。
    """
    if not paths.exists(path):
        return None
    try:
        data = paths.read_json(path)
    except json.JSONDecodeError as exc:
        raise McassetError(
            EXIT_CORRUPT,
            f"{spec.name}无法解析：第 {exc.lineno} 行第 {exc.colno} 列：{exc.msg}。",
            spec.recovery,
        ) from exc
    except (UnicodeDecodeError, OSError) as exc:
        raise McassetError(
            EXIT_CORRUPT,
            f"{spec.name}无法读取，或不是 UTF-8 编码。",
            spec.recovery,
        ) from exc
    if not isinstance(data, dict):
        raise corrupt(spec, "顶层应为 JSON 对象")
    return data


def schema_of(data: dict[str, object], spec: Spec) -> int:
    """校验格式版本并返回；比本工具新时以退出码 10 拒绝。"""
    schema = data.get("schema", 1)
    if isinstance(schema, bool) or not isinstance(schema, int):
        raise corrupt(spec, "字段 schema 应为整数")
    if schema > spec.schema:
        raise McassetError(
            EXIT_SCHEMA_TOO_NEW,
            f"{spec.name}的格式版本为 {schema}，高于本工具支持的 {spec.schema}。",
            "请升级 mcasset 后再使用；降级读取会破坏该文件。",
        )
    return schema


def require_str(data: dict[str, object], key: str, spec: Spec) -> str:
    value = data.get(key)
    if not isinstance(value, str):
        raise corrupt(spec, f"字段 {key} 缺失或不是字符串")
    return value


def require_int(data: dict[str, object], key: str, spec: Spec) -> int:
    value = data.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise corrupt(spec, f"字段 {key} 缺失或不是整数")
    return value


def require_list(data: dict[str, object], key: str, spec: Spec) -> list[object]:
    value = data.get(key)
    if not isinstance(value, list):
        raise corrupt(spec, f"字段 {key} 缺失或不是数组")
    return value
