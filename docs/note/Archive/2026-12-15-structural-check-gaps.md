# 两条结构约束没有对应的自动检查

- 编号：S-08
- 状态：Archived
- 提出：2026-11-30
- 关联：`AGENTS.md` 的「约束」（[结构约束] 依赖方向、单文件规模、封装边界、输出边界、变更局部性五条）；`check/test_architecture.py`、`check/kit.py`、`src/mcasset/cli/console.py`

## 已知事实

- 结构约束列了五条，`check/test_architecture.py` 覆盖四条：依赖方向、单文件 250 行、不导入下划线名字、`cli/commands/` 不直接 print。
- 「变更局部性」（新增命令只新增文件、不改既有命令的 `app/` 与 `render/`）没有检查。它需要与基线比较，单靠 AST 看当前文件判断不了。
- 「输出边界」只查 `cli/commands/`，`cli/render/` 的 8 个文件到 2026-12-15 共有 85 处直接 `print`。这些 `print` 都输出到 stdout；警告已经过 `console.warn` 走 stderr。`docs/contract/errors.md` 将带 `注意：` 前缀的提示归为 stdout，render 里名为 `note` 的局部变量就是这类提示，不是走 stderr 的 `console.note`。`console.py` 声称「两条出口分开、散在各处直接 print 会让流失去唯一出处」，这个目标目前没有机制保证。

## 当前猜想

- 变更局部性可以退化成结构完整性检查：parser 注册的每个子命令都有对应的 `app/<命令>.py` 与 `cli/render/<命令>.py`；真正的「不改既有文件」交给评审，或放进推送前的 git diff 检查。
- 输出边界要么把 `render/` 也纳入检查（允许 `console.info`，禁止裸 `print`），要么把规则文字收窄到 `commands/`，不要声称「唯一出处」。

## 待验证

- 统计 `render/` 的 print 是否都能换成 `console.info`；注意 `note` 走 stderr，不能混用。
- 评估 git diff 式检查的成本与误报（重命名、格式化都会动既有文件）。

## 结论

- 输出边界：规则扩展到 `cli/` 下除 `console.py` 外的全部模块；render 的 85 处裸 print 改为 `console.info`，parser 的 3 处改为 `console.error`，检查改为 `kit.prints_in_cli`。
- 变更局部性：不实现 git diff 门禁；新增 `kit.command_module_gaps`，从 parser 的 `add_parser` 注册核对 `app/<命令>.py` 与 `cli/render/<命令>.py`（`menu` 例外），把结构完整性纳入自动检查；「不修改既有文件」仍由评审负责。
