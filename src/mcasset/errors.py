"""退出码与错误类型。

新增或修改退出码属于契约变更，需先更新文档再改这里。
错误消息分两段：发生了什么 + 下一步做什么，且不得输出堆栈。
"""

from __future__ import annotations

# --- 退出码 ------------------------------------------------------

EXIT_OK = 0
"""成功。"""

EXIT_USAGE = 1
"""参数错误 / 未分类错误。参数错误给用法提示，未分类异常给「发生了什么 + 下一步」。"""

EXIT_NOT_CONFIGURED = 2
"""未配置 / 路径无效：无配置文件，或 cfg 的路径不存在、不是目录。"""

EXIT_BAD_REPO = 3
"""仓库结构不符：缺 versions/、assets/indexes/，或其中无任何索引文件。"""

EXIT_VERSION_NOT_FOUND = 4
"""版本未找到 / 有歧义：解析失败、命中多个候选，或扫描记录的版本 json 已不存在。"""

EXIT_INDEX_MISSING = 5
"""索引缺失：全部回退尝试后仍失败；cfg 时仅当所有版本都失败。"""

EXIT_NO_SPACE = 6
"""空间不足：目标卷剩余空间小于本次需写入的总体积。"""

EXIT_DIR_CONFLICT = 7
"""目录冲突：非空目录无状态记录（且未加 --adopt），或状态记录的仓库与配置不符。"""

EXIT_PARTIAL = 8
"""部分失败：个别文件读写失败，整体未完成。"""

EXIT_INSTANCE_REQUIRED = 9
"""实例必需 / 不存在：一致性检查未通过却未指定实例，或指定实例不在候选内。"""

EXIT_SCHEMA_TOO_NEW = 10
"""配置过新：任一配置 / 扫描 / 清单 / 状态文件的 schema 高于本工具支持的版本。"""

EXIT_CORRUPT = 11
"""文件损坏：JSON 语法错误、必填字段缺失、字段类型错误。"""

EXIT_OUTPUT_EXISTS = 12
"""输出已存在：export 的输出文件已存在且未给 --force。"""

EXIT_REFERENCE_MISSING = 13
"""引用缺失：verify 完成核对，但清单引用的内容缺失、体积不符或无法校验。"""


class McassetError(Exception):
    """可预期的失败，携带退出码与两段式消息，由命令层统一渲染。

    非预期异常不由此类型承载：那是退出码 1 的「未分类错误」，同样由命令层兜底，
    但不得把堆栈暴露给用户。
    """

    def __init__(self, exit_code: int, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.exit_code = exit_code
        self.message = message
        self.hint = hint

    def render(self) -> str:
        """渲染为 stderr 文本：第一段发生了什么，第二段下一步做什么。"""
        if self.hint:
            return f"错误：{self.message}\n{self.hint}"
        return f"错误：{self.message}"
