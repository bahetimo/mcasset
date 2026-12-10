"""菜单里的就地校验：只调用用例层已有的判定，不另立规则。

版本、实例与范围的判定在 `app.steps` / `app.source` 里各只有一份实现；菜单直接
调同一份函数，规则变化时不会出现「菜单说能过、命令说不能」的两套结论。
"""

from __future__ import annotations

from typing import Any

from .. import paths
from ..app import cfg as cfg_use_case
from ..app import steps
from ..app.source import parse_scope_arg
from ..errors import EXIT_NOT_CONFIGURED, McassetError
from .menu_spec import Field


def refresh() -> Any:
    """重读扫描结果；配置缺失或损坏时返回 `None`，让命令执行时报真正的错误。"""
    try:
        return cfg_use_case.current().scan
    except McassetError:
        return None


def check(
    scan: Any, field: Field, value: str, context: dict[str, Any]
) -> tuple[str, McassetError | None]:
    """校验一个字段，返回（可能被规范化的取值, 错误）。

    版本解析成功后把版本号与版本记录写进 `context`，供同一命令的实例字段使用。
    """
    if field.kind == "version":
        return _version(scan, value, context)
    if field.kind == "instance":
        return _instance(value, context)
    if field.kind == "scope":
        return _scope(value, field.flag or "--only")
    if field.kind == "dir":
        return _directory(value)
    return value, None


def _version(scan: Any, value: str, context: dict[str, Any]) -> tuple[str, McassetError | None]:
    try:
        version = steps.resolve_version(value, False, scan)
    except McassetError as error:
        return value, error
    context["version"] = version
    context["record"] = scan.versions.get(version)
    return version, None


def _instance(value: str, context: dict[str, Any]) -> tuple[str, McassetError | None]:
    version = context.get("version")
    record = context.get("record")
    if version is None or record is None:
        return value, None
    try:
        steps.pick_instance(value, version, record)
    except McassetError as error:
        return value, error
    return value, None


def _scope(value: str, flag: str) -> tuple[str, McassetError | None]:
    try:
        parse_scope_arg([value], flag)
    except McassetError as error:
        return value, error
    return value, None


def _directory(value: str) -> tuple[str, McassetError | None]:
    target = paths.join(value, "")
    if paths.is_dir(target):
        return target, None
    return value, McassetError(
        EXIT_NOT_CONFIGURED,
        f"目录不存在：{paths.display(target)}。",
        "请给出 .minecraft 根目录。",
    )
