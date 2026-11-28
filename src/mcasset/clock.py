"""时间戳：本地时区的 ISO 8601，精确到秒。"""

from __future__ import annotations

from datetime import datetime


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")
