"""命令输出共用的提示：哪些版本共用同一个资源索引。"""

from __future__ import annotations

from collections.abc import Mapping

from ...order import natural_key
from ...text import join_names


def shared_index_line(index: str, indexes: Mapping[str, str | None]) -> str | None:
    """索引相同的版本共享索引资源，但 jar 内资源可能不同；只有一个版本时不提示。

    `indexes` 是版本名到索引 id 的映射，由调用方从自己的扫描结果投影出来。
    这样这里不必依赖仓库层的类型，检出与导出共用同一套排序与措辞。
    """
    peers = sorted(
        (name for name, value in indexes.items() if value == index),
        key=lambda item: (natural_key(item), item),
    )
    if len(peers) < 2:
        return None
    if len(peers) <= 5:
        return (
            f"注意：{join_names(peers)} 使用同一资源索引（{index}），"
            "索引资源相同；jar 内资源可能不同。"
        )
    return (
        f"注意：索引 {index} 被 {len(peers)} 个版本共用"
        f"（{'、'.join(peers[:3])} 等），索引资源相同；jar 内资源可能不同。"
    )
