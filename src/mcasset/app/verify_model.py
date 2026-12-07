"""`verify` 的请求、报告与结果模型。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .. import paths
from ..manifest.verify import ReferenceReport


@dataclass(frozen=True)
class Request:
    version: str | None = None
    total: bool = False
    show_all: bool = False


@dataclass(frozen=True)
class Report:
    """一份可读清单的校验结果，供渲染层直接使用。"""

    version: str
    index: str
    jar_source: str
    reference: ReferenceReport
    warnings: tuple[str, ...] = ()

    @property
    def total(self) -> int:
        return self.reference.total

    @property
    def missing(self) -> tuple[str, ...]:
        return self.reference.missing

    @property
    def size_mismatch(self) -> tuple[str, ...]:
        return self.reference.size_mismatch

    @property
    def unverifiable(self) -> int:
        return self.reference.unverifiable

    @property
    def has_issues(self) -> bool:
        return self.reference.has_issues

    @property
    def unverifiable_note(self) -> str | None:
        if not self.reference.jar_missing:
            return None
        return f"版本 jar 不存在：{paths.display(self.reference.jar_abs)}"


@dataclass(frozen=True)
class Unreadable:
    """`--total` 中无法读取的一份清单或它的来源 jar。"""

    label: str
    reason: str
    exit_code: int


@dataclass(frozen=True)
class Result:
    mode: Literal["single", "total"]
    report: Report | None
    items: tuple[Report | Unreadable, ...]
    show_all: bool
    exit_code: int
    repo: str | None = None

    @property
    def unreadable(self) -> int:
        return sum(1 for item in self.items if isinstance(item, Unreadable))
