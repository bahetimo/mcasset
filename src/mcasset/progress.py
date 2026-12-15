"""进度事件与阶段累计：业务循环上报，命令层决定怎么显示。

基础层模块，不导入任何上层。领域层只在执行循环上接收可选回调，回调为空时
所有上报都是空操作，不改变原有结果。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

STAGE_WRITE = "写入文件"
STAGE_DELETE = "删除文件"
STAGE_EXPORT = "导出 ZIP"
ACTION_WRITE = "写入"
ACTION_DELETE = "删除"
ACTION_PACKAGE = "打包"
ACTION_VERIFY = "校验"

EventKind = Literal["start", "item", "finish"]


@dataclass(frozen=True)
class ProgressEvent:
    """一次进度上报：阶段开始、单个项目完成或阶段完成。

    字节总量为 0 表示该阶段只按条目计量；`path` 只在项目事件上有值。
    """

    kind: EventKind
    label: str
    action: str
    done: int
    total: int
    bytes_done: int
    bytes_total: int
    path: str | None = None


ProgressCallback = Callable[[ProgressEvent], None]


def verify_label(version: str) -> str:
    """`verify` 的阶段提示带版本，便于 `--total` 时区分各份清单。"""
    return f"校验 {version}"


class Tracker:
    """一个阶段的进度累计器；回调为空或总数为 0 时所有方法都是空操作。"""

    def __init__(
        self,
        callback: ProgressCallback | None,
        *,
        label: str,
        action: str,
        total: int,
        bytes_total: int,
    ) -> None:
        self._callback = callback
        self._label = label
        self._action = action
        self._total = total
        self._bytes_total = bytes_total
        self._done = 0
        self._bytes_done = 0

    @property
    def active(self) -> bool:
        return self._callback is not None and self._total > 0

    def start(self) -> None:
        if self.active:
            self._emit("start", None)

    def item(self, path: str, size: int = 0) -> None:
        if not self.active:
            return
        self._done += 1
        self._bytes_done += size
        self._emit("item", path)

    def finish(self) -> None:
        if self.active:
            self._emit("finish", None)

    def _emit(self, kind: EventKind, path: str | None) -> None:
        assert self._callback is not None
        self._callback(
            ProgressEvent(
                kind=kind,
                label=self._label,
                action=self._action,
                done=self._done,
                total=self._total,
                bytes_done=self._bytes_done,
                bytes_total=self._bytes_total,
                path=path,
            )
        )
