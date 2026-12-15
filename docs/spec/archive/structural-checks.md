# 结构检查补齐 实现规格（S-08）

- 轮次：2026-12-15
- 状态：已实现
- 上位契约：**无行为契约变更**。命令行为仍以 `docs/contract/` 与 `docs/acceptance.md` 为准；本文件细化 `AGENTS.md` 的「约束」中结构约束的自动检查，不改命令参数、输出、退出码。来源与现状见 S-08（`docs/note/Active/structural-check-gaps.md`）。
- 定位：补齐「输出边界」与「变更局部性（结构完整性部分）」的自动检查，并把实现与文档收到一致；不替代契约，也不虚构契约未定义的行为。
- 归档说明：2026-12-15 起本文件归入 `archive/`，正文保留原样，按写作时点理解；现行结构约束见 `AGENTS.md` 的「约束」，检查实现在 `check/kit.py` 与 `check/test_architecture.py`。

## 1. 范围

做：

- 把输出边界从「`cli/commands/` 不直接 `print`」扩展到「`cli/` 下除 `console.py` 外不直接 `print`」。
- 把 `cli/render/` 的 85 处直接 `print` 全部改为 `console.info`；把 `cli/parser.py` 的 3 处直接 `print` 改为 `console.error`。输出内容、顺序、stdout/stderr 分流与退出码逐项不变。
- 把 `check/kit.py` 中的旧检查 `prints_in_commands` 改为扫描整个 `cli/`（排除 `cli/console.py`），同步更新 `check/test_architecture.py` 与 `check/test_gate_self.py`。
- 新增命令结构完整性检查：`cli/parser.py` 中注册的每个子命令（`menu` 例外）都必须有 `app/<命令>.py` 与 `cli/render/<命令>.py`。
- 回写 `AGENTS.md` 的结构约束措辞、`docs/architecture.md` 的对应说明；实现并验证后按生命周期归档 S-08。
- 补检查的元测试与命令结构检查用例，运行提交门禁与推送门禁。

不做：

- 不改任何命令的参数、输出文本、输出流、退出码、工作区状态或清单行为；不改 `tests/golden/`。
- 不把「不修改既有命令文件」做成 git diff 门禁；重命名、格式化、合法抽取共用逻辑都会触碰既有文件，误报成本高于收益。该条仍由评审负责。
- 不检查 `check/`、`tests/` 里的 `print`（测试输出不受此约束）。
- 不迁移 `argparse` 的 `print_help` / `print_usage` 方法调用：它们不是裸 `print`，且属于参数解析框架的输出；`cli/dispatch.py` 的 `parser.print_help()` 与 `cli/parser.py` 的 `self.print_usage(sys.stderr)` 保持原样。
- 不拦截 `sys.stderr.write`、`logging` 等非 `print` 写法；本轮只把现有规则「不直接 print」落实到位。
- 不要求 `app/` 或 `cli/render/` 下的每个文件都对应一个子命令：`app/source.py`、`app/steps.py`、`cli/render/common.py` 等是共用模块。
- 不改 `docs/contract/` 与 `docs/acceptance.md`：结构检查不构成产品验收判据。

## 2. 数据来源与分层

| 输入 | 来源 | 用途 |
|---|---|---|
| `src/mcasset/cli/` 源文件 | `check/kit.py` 的 `sources` 与 AST | 输出边界检查：找出除 `cli/console.py` 外的裸 `print` 调用 |
| `src/mcasset/cli/parser.py` 的 `add_parser` 调用 | AST 首参数常量 | 提取已注册子命令名 |
| `app/<命令>.py`、`cli/render/<命令>.py` | 文件系统存在性 | 命令文件结构完整性检查 |

分层与边界：

- 检查逻辑全部放在 `check/`（代码类规则放 `check/kit.py`），`test_*.py` 只断言违规列表为空；元测试在 `check/test_gate_self.py` 对每个检查喂违规样本与合规样本。
- 运行时代码只动 `cli/` 层：`render/` 与 `parser.py` 通过同层 `console.py` 输出，不新增跨层依赖；`console.py` 只依赖 `app/Event` 与标准库，不反向依赖 `parser` 或 `render`，无循环导入。
- 检查函数不做导入执行，只解析源码文本与文件路径，因此可在临时目录小样本上独立运行。

输出流映射必须严格遵守：

| 原调用 | 新调用 | 目标流 | 说明 |
|---|---|---|---|
| render 中 `print(message)` | `console.info(message)` | stdout | 两条实现都是 `print(message)`；`注意：` 提示仍走 stdout |
| `parser.Parser.error` 中 `print(..., file=sys.stderr)` | `console.error(...)` | stderr | `console.error` 不加前缀，调用方保留 `错误：` 与后续提示原文 |
| render 中的 `console.warn(...)` | 不改 | stderr | 已带 `警告：` 前缀 |
| `console.note(...)` | 不改 | stderr | 只用于无前缀补充说明；不用于 render 中名为 `note` 的局部变量（那些是 stdout 提示） |

## 3. 本轮决策

| 编号 | 决策 | 理由 |
|---|---|---|
| 1 | 输出边界扩展到 `cli/` 下除 `console.py` 外的全部模块，而不是把规则文字收窄到 `commands/` | `console.py` 的目标是让流与前缀有唯一出处；若允许 render 裸 `print`，该目标目前没有机制保证。替换是机械的且不改变行为，比修改文档降低目标更符合已有设计 |
| 2 | render 统一用 `console.info`，parser 统一用 `console.error`；不使用 `warn` / `note` 代替 | 现有 render 裸 `print` 都是 stdout 正常结果或 `注意：` 提示；parser 的裸 `print` 都是 stderr 错误与提示原文。按流选原语才能逐字保持现状 |
| 3 | 检查函数改为 `kit.prints_in_cli`，不保留旧名 `prints_in_commands` | 语义范围已变，旧名会误导后来者；它是仓库内部检查接口，调用点仅 `test_architecture.py` 与 `test_gate_self.py`，重命名可控 |
| 4 | `cli/console.py` 是唯一允许裸 `print` 的模块，按路径精确排除 | `console.py` 正是输出原语的实现处；只排除 `cli/console.py` 本身，不排除其他名为 `console.py` 的文件 |
| 5 | 用 `print` 调用的 AST 形态（`ast.Name` 且 id 为 `print`）判定，不把 `argparse` 方法调用算进去 | 与既有检查口径一致，避免误报 `parser.print_help()` 与 `self.print_usage()`；代价是极端写法（如 `getattr(builtins, "print")`）不在覆盖内，记录为非目标 |
| 6 | 「变更局部性」不实现 git diff 门禁，只新增命令文件结构完整性检查 | git 基线在分支、重命名、格式化、抽取共用逻辑时充满误报；结构完整性检查无基线、成本低，能防止新增命令漏掉 `app/` 或 `render/` 文件 |
| 7 | 结构检查以 `cli/parser.py` 中 `add_parser` 的字面量首参数为命令来源，不从 `app/` 反推，也不导入 parser 运行 | 不执行代码、无误导入副作用；parser 注册是变更局部性约束中唯一的注册点，符合「parser 注册一处」 |
| 8 | `menu` 是显式例外，不要求 `app/` 与 `cli/render/` 下存在对应的 `menu` 模块 | 菜单本身是引导层，实现在 `cli/menu.py` 及 `menu_*.py`，不经过用例层与 render；用常量显式列出，不靠文件名白名单静默跳过 |
| 9 | 结构检查只查「注册命令 → 文件存在」，不查反向、不查文件内容 | `app/source.py`、`cli/render/common.py` 等共用模块合理存在；文件是否被修改属于评审，不在这条检查的承诺里 |
| 10 | parser 文件缺失或 `add_parser` 参数不是字面量时报告违规，不静默通过 | 否则重构改路径或改为变量注册会让检查无声失效；违规列表是显式信号 |
| 11 | 实现完成后归档 S-08，不把 S-08 改写为已解决以外的状态 | note 已给出猜想，本轮确认并落地；保留判断过程与结论，符合 note 生命周期 |

## 4. 行为规格

### 输出边界检查

`check/kit.py` 提供：

```python
def prints_in_cli(root: Path | None = None) -> list[str]:
    """`cli/` 下除 `console.py` 外不允许直接 print：输出经 console 分流。"""
```

规则：

1. `base = SRC if root is None else root`；目标目录为 `base / "cli"`。目标目录不存在时返回 `[]`（便于元测试小样本）。
2. 遍历 `sources(base / "cli")`（跳过 `__pycache__`），跳过相对于 `base / "cli"` 路径恰好为 `console.py` 的文件。
3. 解析 AST，命中 `ast.Call` 且 `func` 是 `ast.Name` 且 `id == "print"` 的节点；注释、docstring、函数名、属性调用（如 `parser.print_help()`）不算。
4. 每处违规返回 `"{相对 base 的路径}:{行号} 直接 print"`，格式与旧函数一致，只是路径可能是 `cli/render/...`、`cli/parser.py` 等。

替换范围与改法：

- `src/mcasset/cli/render/` 的 8 个有输出文件共 85 处 `print(...)` → `console.info(...)`，参数原样保留，不合并、不拆分字符串、不改缩进以外的文本内容：
  - `cli/render/cfg.py` 12 处、`cli/render/checkout.py` 9 处、`cli/render/clean.py` 8 处、`cli/render/diff.py` 18 处、`cli/render/export.py` 7 处、`cli/render/list.py` 10 处、`cli/render/status.py` 8 处、`cli/render/verify.py` 13 处。
  - 已导入 `console` 的保持；尚未导入的 `cli/render/cfg.py`、`cli/render/diff.py`、`cli/render/list.py`、`cli/render/status.py` 增加 `from .. import console`（`render/` 在 `cli/` 下一层）。`cli/render/common.py` 与渲染包初始化文件无 `print`，不改。
  - 多行 `print(` 改名为 `console.info(` 后如 ruff format 调整换行，只允许格式变化，运行时输出字符串不变。
- `src/mcasset/cli/parser.py` 的 3 处裸 `print`（`Parser.error` 中错误消息、可选提示、`请运行 ... --help`）→ `console.error(...)`，并增加同层导入；`self.print_usage(sys.stderr)` 保留。
- `src/mcasset/cli/console.py` 的 docstring 补充说明：`cli/` 其他模块统一经这里输出，`console.py` 是唯一直接调用 `print` 的模块；函数体不改。
- 完成后 `rg '\bprint\(' src/mcasset/cli` 只应在 `cli/console.py` 命中；`console.info`、`console.error` 的行为与原来对应 `print` 逐字节相同，所有既有输出快照必须原样通过。

### 命令结构完整性检查

`check/kit.py` 提供：

```python
CLI_ONLY_COMMANDS = {"menu"}


def command_module_gaps(root: Path | None = None) -> list[str]:
    """parser 注册的每个子命令（menu 例外）都要有 app/<命令>.py 与 cli/render/<命令>.py。"""
```

规则：

1. `base = SRC if root is None else root`；读取 `base / "cli" / "parser.py"`。文件不存在时返回一条违规「缺少 `cli/parser.py`，无法检查命令结构」。
2. 解析 AST，收集所有 `ast.Call` 中 `func` 是 `ast.Attribute` 且 `attr == "add_parser"` 的调用：
   - 取第一个位置参数的 `ast.Constant` 字符串，或关键字参数 `name` 的 `ast.Constant` 字符串；
   - 取不到字面量字符串时记一条违规，指出所在行无法提取命令名，不静默跳过；
   - 名称去重后按稳定顺序（源码出现顺序或排序，实现固定为排序）检查。
3. 对每个名称：
   - 若属于 `CLI_ONLY_COMMANDS`，跳过，不要求对应文件；
   - 否则检查 `base / "app" / f"{name}.py"` 与 `base / "cli" / "render" / f"{name}.py"`，每个缺失文件各记一条违规，包含子命令名与缺失的相对路径。
4. 不检查 `app/`、`cli/render/` 下是否存在多余的模块；不读取文件内容；不导入 `mcasset` 包。
5. 当前仓库预期全部通过：`cfg`、`list`、`checkout`、`export`、`diff`、`verify`、`status`、`clean` 都有 `app/` 与 `cli/render/` 文件；`menu` 由例外覆盖。

### 检查接入与元测试

- `check/test_architecture.py`：
  - 将 `test_commands_do_not_print` 改为 `test_cli_does_not_print_directly`（或等价名称），调用 `kit.prints_in_cli()`，失败消息说明 `cli/` 下除 `console.py` 外禁止直接 print、应经 `console` 分流。
  - 新增 `test_commands_have_app_and_render_modules`，调用 `kit.command_module_gaps()`，失败消息列出缺失项。
- `check/test_gate_self.py`：
  - 原 `test_prints_in_commands_detects_violation` 改为 `test_prints_in_cli_detects_violation`：在临时目录的 `cli/render/` 下放带裸 `print` 的样本模块（以及 `cli/parser.py`），断言返回违规；写 `cli/console.py` 的裸 `print`，断言不报；写 `cli/` 外的裸 `print`，不报。
  - 新增结构检查元测试：`cli/parser.py` 注册样本子命令但缺少 `app/` 与 `cli/render/` 两个文件时返回两条违规；补齐对应文件后返回空；只注册 `menu` 且无对应文件时返回空；`add_parser(NAME)` 非字面量时返回违规；缺少 `cli/parser.py` 时返回违规。
  - 更新反向合规样本 `test_clean_sample_has_no_offenders`：在样本根目录放入最小的 `cli/parser.py`（空 `build_parser` 即可），并对新函数断言为空。
- 现有 `tests/` 行为用例与 `tests/golden/` 不改；它们用于证明替换 `print` 没有改变任何输出、流与退出码。

### 文档与 note 收口

- `AGENTS.md` 的「约束」中结构约束部分改为：
  - 输出边界：`cli/` 下除 `console.py` 外不直接 `print`，输出经 `console` 分流，才能保证流与前缀唯一。
  - 变更局部性：保留「新增一条命令只新增文件（`app/<命令>.py`、`cli/render/<命令>.py`，parser 注册一处），不修改既有命令的 `app/` 与 `render/` 文件」；补充说明命令文件齐全由自动检查核对（`menu` 例外），是否改动既有文件由评审把关，不做 git diff 门禁。
- `docs/architecture.md` 的「目录布局」中 `console.py` 的说明补「唯一直接 print 的模块」或等价一句；分层与数据流不放宽。
- S-08 实现并验证完成后，把「结论」写为：输出边界已扩展到整个 `cli/` 并替换 render/parser 的直接 print；变更局部性不做 git diff 检查，已增加 parser 注册与 `app/`、`render/` 文件的结构完整性检查，剩余部分由评审负责。状态改 `Archived`，移动到 `docs/note/Archive/2026-12-15-structural-check-gaps.md`（日期取实际完成日），注册表 S-08 的 slug 不变，不新增编号。

## 5. 需要回写的权威文档

| 文档 | 回写内容 |
|---|---|
| `AGENTS.md` | 「约束」中结构约束的输出边界改为 `cli/` 除 `console.py` 外不直接 `print`；变更局部性补充结构完整性自动检查、`menu` 例外与既有文件改动交评审 |
| `docs/architecture.md` | 命令层说明补充 `console.py` 是 `cli/` 下唯一直接 `print` 的模块；其余分层、数据流不变 |
| `docs/note/Active/structural-check-gaps.md` | 完成后填写「结论」，状态改 `Archived` 并移入 `docs/note/Archive/`；`docs/note/README.md` 注册表条目不变 |
| `docs/contract/`、`docs/acceptance.md` | **不改**：结构约束不是产品验收判据，输出行为不变 |
| 本文件 | 实现完成后状态改「已实现」，勾选完成判据，并按规格生命周期移入 `docs/spec/archive/` |

## 6. 实现落点

```text
src/mcasset/cli/render/{cfg,checkout,clean,diff,export,list,status,verify}.py（改） — 裸 print 改为 console.info；cfg/diff/list/status 增加 console 导入
src/mcasset/cli/parser.py（改） — Parser.error 的 3 处裸 print 改为 console.error；增加 console 导入
src/mcasset/cli/console.py（改） — 仅补充 docstring 说明，函数不变
check/kit.py（改） — 删除 prints_in_commands，新增 prints_in_cli 与 command_module_gaps、CLI_ONLY_COMMANDS
check/test_architecture.py（改） — 更新输出边界用例名与断言；新增命令文件结构完整性用例
check/test_gate_self.py（改） — 更新输出边界元测试与合规样本；新增命令结构检查的违规/合规/菜单例外/非字面量/缺 parser 样本
docs/note/Archive/YYYY-MM-DD-structural-check-gaps.md（移入并填写结论） — 替换原 Active 条目
docs/note/README.md（不改） — S-08 已登记，slug 不变
tests/、tests/golden/（不改） — 既有行为与快照作为不回归证据
```

行数预估：render 各文件最大 `cli/render/diff.py` 120 行、`check/kit.py` 191 行，新增导入与检查函数后仍远低于 250 行上限。

## 7. 测试清单

| 编号 | 用例 | 对应 |
|---|---|---|
| T1 | 在临时目录的 `cli/render/` 下放带裸 `print` 的样本模块，`kit.prints_in_cli` 返回一条带行号与路径的违规 | 本规格「输出边界检查」 |
| T2 | 在 `cli/parser.py` 写裸 `print`，`kit.prints_in_cli` 返回违规；在 `cli/commands/` 下放带裸 `print` 的样本模块同样被扫到 | 本规格「输出边界检查」 |
| T3 | `cli/console.py` 的裸 `print` 不报；`cli/` 外（`app/` 下样本模块）的裸 `print` 不报 | 本规格「输出边界检查」、第 1 节不做 |
| T4 | 真实仓库运行 `kit.prints_in_cli()` 返回空；`test_architecture.py` 输出边界用例通过 | 本规格「检查接入与元测试」 |
| T5 | `cli/parser.py` 注册样本子命令且 `app/`、`cli/render/` 对应文件缺失，返回包含子命令名与缺失路径的违规；补齐两个文件后返回空 | 本规格「命令结构完整性检查」 |
| T6 | 只注册 `menu` 且 `app/`、`cli/render/` 下无对应模块，不报违规；真实仓库的结构检查通过 | 本规格「命令结构完整性检查」、决策 8 |
| T7 | `add_parser(NAME)` 非字面量，或 `cli/parser.py` 不存在时返回违规，不静默通过 | 本规格「命令结构完整性检查」、决策 10 |
| T8 | 既有全部行为用例与 golden 通过；代表性命令的 stdout/stderr/退出码与改动前一致，`console.info` 与 `console.error` 输出文本逐字相同 | 本规格第 1 节、第 2 节输出流映射 |
| T9 | `uv run python check/gate.py commit` 与 `uv run python check/gate.py push` 通过；S-08 移入归档后 note 格式检查通过 | 本规格第 5 节、第 10 节 |

## 8. 提交拆分

1. `docs: 新增结构检查补齐实现规格` —— 仅本文件。
2. `docs: 明确输出边界与变更局部性约束` —— `AGENTS.md`、`docs/architecture.md`；纯文档。
3. `refactor(cli): 输出统一经 console 分流` —— render 与 parser 的裸 `print` 替换、console docstring；不改输出行为，由既有测试与快照验证。
4. `feat(check): 扩展输出边界并核对命令结构完整性` —— `check/kit.py`、`check/test_architecture.py`、`check/test_gate_self.py`。
5. `docs: 归档 S-08 结构检查缺口` —— 移动并填写 note 结论；不新增 S 编号。
6. `docs: 收口本轮任务` —— 全部实现提交完成后整体重写 `STATUS.md`，按任务收口顺序执行。

## 9. 非目标与遗留

- 「不修改既有命令的 `app/` 与 `render/` 文件」仍无自动检查；git diff 门禁因重命名、格式化、共用逻辑提取的误报被明确搁置，由评审承担。
- 裸 `print` 检查只识别 `ast.Name` 形式，不覆盖 `getattr`、`builtins.print` 或 `sys.stdout.write` / `sys.stderr.write` 等绕过写法；这是与现有检查一致的边界。
- `argparse` 的 `print_help` / `print_usage` 仍直接写流，不纳入 `console` 分流；本轮只覆盖裸 `print`。
- `menu` 不经过 `app/` 与 render 的结构保持现状；若未来菜单拆到用例层，需要同步调整 `CLI_ONLY_COMMANDS` 与检查用例。
- 结构完整性检查不保证新命令的文件被注册进 dispatch，也不检查命令文件内容；新增命令的完整接线仍由测试与评审保证。

## 10. 完成判据

- [x] `AGENTS.md` 和 `docs/architecture.md` 的结构约束说明已更新，与本实现一致。
- [x] `src/mcasset/cli/` 下除 `console.py` 外没有裸 `print`；render 的 85 处与 parser 的 3 处已按输出流改为 `console.info` / `console.error`。
- [x] `check/kit.py` 的旧输出边界检查已替换为扫描整个 `cli/` 的新检查，且元测试同时覆盖违规与合规样本。
- [x] 新增命令文件结构完整性检查与元测试，覆盖违规、合规、`menu` 例外、非字面量与缺失 parser 样本。
- [x] 既有测试、golden 快照与 `check/gate.py commit` / `push` 全部通过。
- [x] S-08 的「结论」已填写，移动并归档到 `docs/note/Archive/`，注册表编号与 slug 不变。
- [x] 本规格状态改为「已实现」、完成判据全部勾选并移入 `docs/spec/archive/`；`STATUS.md` 在全部实现提交后按收口规则重写。
