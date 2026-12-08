# clean 实现规格（FR-10）

- 轮次：2026-12-08
- 状态：已实现
- 上位契约：`docs/contract/commands/clean.md` 全文；需求 FR-10（`docs/requirement.md`）
- 定位：把契约细化到判定顺序、模块落点、可断言的行为与测试。不替代契约：行为以契约为准，这里只补契约没区分清楚的实现细节。
- 归档说明：2026-12-08 起本文件归入 `archive/`，正文保留原样；文中的章节号、路径与 STATUS 小节按写作时点理解。未勾项：push 门禁与 STATUS 收口在后续提交完成。现行契约见 [`docs/contract/commands/clean.md`](../../contract/commands/clean.md)。

## 1. 范围

做：

- `clean` 的全部契约行为：四类判定、删除顺序、空目录、残留标记、`--dry-run`、截断、退出码
- 领域层新增一个模块承载路径校验、判定与执行；基础层增加删除空目录的原语
- 单元用例与端到端用例

不做（本轮交付物只有契约与规格，没有任何代码改动）：

- `requirement.md` 的 FR-10 细化与 AC 编号——验收回写在实现轮
- AC-25 的路径包含校验（中间目录被换成链接的逃逸）
- `--json`、`--only` / `--exclude`、部分清理

## 2. 数据来源与分层

| 输入 | 来源 | 说明 |
|---|---|---|
| 快照记录 | `.mcasset/state.json` | 经 `workspace.load_state`；唯一数据源 |
| 磁盘现状 | `stat` + 按需哈希 | 经 `workspace.physical`，与检出、`status` 共用同一判定 |
| `.mcasset/` 的直接子项 | 目录枚举 | 只用于判断目录能否删除 |
| 仓库、配置、扫描结果、清单缓存 | 不读 | 与 `status` 相同 |

分层：

- `workspace` 增 `clean` 子模块，承载路径校验、四类判定与删除执行。它只用 `paths` 与同包的 `judge`、`model`、`store`，不接触仓库，符合工作区层的依赖方向。
- `app` 增 `clean`，负责顺序：读状态 → 判残留 → 校验路径 → 判定 → `--dry-run` 短路 → 执行。
- `cli` 增命令与渲染两个文件，只做参数与文本；不新增 `print` 调用点。

## 3. 本轮决策

| 编号 | 决策 | 理由 |
|---|---|---|
| 1 | 判定顺序为「存在 → 是目录 → 改动判定」，不走单一 `physical` | `physical` 在路径被用户换成目录时会让哈希打开目录失败、抛退出码 8；一次正常清理不该被一个被替换的目录卡住 |
| 2 | 路径是目录时归「已改动」，`--force` 也不删 | `--force` 放弃的是对**文件内容**的保护，不是允许删用户建的目录；`os.remove` 对目录本身也会失败 |
| 3 | `.mcasset/` 两段删除：先 `state.json`、再 `rmdir`；非空则保留 | 契约的「只读与不动保证」已定行为，这里只需定义返回两个结果：状态文件删没删、目录标记删没删 |
| 4 | `--dry-run` 也预测 `.mcasset/` 的结局 | 预演要与真实执行同格式；因此预演也要读一次 `.mcasset/` 的直接子项，判断目录会不会被删 |
| 5 | 体积求和用判定时的实际 `stat`，不用状态记录的 `size` | `--force` 删的是已改动文件，记录的体积可能已经变了；契约的「输出」已要求实际体积 |
| 6 | 父链用 `posixpath.dirname` 计算，候选目录按段数降序处理 | 路径在本工具内部统一为正斜杠；由深到浅才能把一整条链上连续变空的目录都删掉 |
| 7 | 空目录删除失败按退出码 8，与检出的删除失败同口径 | 契约的「删除顺序与中断」把「删除某个文件或目录时失败」统一指向 8；单开一个「忽略」会让同一类失败有两种结论 |

## 4. 行为规格

### 参数

`Request` 只有三个布尔字段：`force`、`dry_run`、`show_all`。

位置参数、`--only` / `--exclude`、`--instance`、`--json`、`--rebuild`、`--adopt` 一律由 argparse 拒绝，沿用既有 `Parser.error()` 的文案与退出码 1，命令层不额外判断。

### 判定

逐条对 `state.files` 按路径升序判定，每条恰好归入一类：

1. 路径不存在（`paths.exists` 为假）→ 缺失。断开的符号链接也归这一条：`os.path.exists` 对断链返回假。
2. 路径是目录（`paths.is_dir` 为真，含指向目录的链接）→ 计入跳过。它同样不是「未改动」：记录里是一条文件，磁盘上已经不是。`--force` 也不删它（决策 2）。
3. 其余走 `workspace.physical`：
   - 返回「缺失」——`exists` 与 `stat` 之间被删掉的竞态——按缺失计。
   - 返回「未改动」→ 已删除；给了 `--force` 也一样。
   - 返回「已改动」→ `--force` 时强制删除，否则跳过。
4. `physical` 读内容失败（被占用、权限不足）照它的退出码 8 中止，不做降级。

体积：只对进入「已删除」与「强制删除」的路径取 `paths.stat_ns` 的 `size` 求和；缺失、跳过、目录不参与。

### 执行

1. 被删路径按路径升序逐个 `paths.remove`：
   - `FileNotFoundError` 忽略（契约的「删除顺序与中断」）；
   - 其他 `OSError` → 退出码 8，消息 `删除 <路径> 时失败：<原因>。`，补充说明写「已删除的文件保持删除结果；`.mcasset/` 未删除，处理占用后重新执行会接着清理。」
2. 父链收尾：把每个被删文件的全部祖先（不含工作区根）去重，按段数降序、同段数按路径升序逐个处理。目录不存在或非空都跳过；为空则 `paths.remove_dir`，失败按退出码 8。
3. 删除 `state.json`（存在才删）；失败 → 退出码 8，`.mcasset/` 保持原样。
4. `.mcasset/` 的直接子项为空才 `rmdir`；非空保留目录，不视为失败。

### 残留标记

`state` 为空且 `.mcasset/` 存在时：删 `state.json`（若有），再按上节的第 4 步处理目录。一个资源文件都不碰，退出 0。`--dry-run` 时只报告将删除标记，不执行删除，警告里的动词换成「将删除」。

### 渲染

按契约「输出」的模板逐行组装，顺序固定：

1. `清理快照：<版本>（索引 <id>）`
2. 计数行；四类全为 0 时换成 `没有需要处理的文件。`
3. 体积行（两者之和为 0 时不出现）
4. `.mcasset/` 的两条注意之一
5. 强制删除注意（有才出）
6. 跳过警告（有才出；走 stderr）
7. 预演末行（`--dry-run` 才有）

计数行与体积行的动词由 `--dry-run` 决定：真实执行 `已删除` / `释放`，预演 `将删除` / `将释放`。`.mcasset/` 的注意同样按这个动词切换，但「非空保留」在预演里也照实说 `目录标记保留`——它描述的是会不会保留，不是已经做了什么。

跳过与强制删除列表走 `text.page`：超过 20 行显示前 20 行 + 截断提示，`--all` 显示全部。路径按 Unicode 码位升序。

### 退出码映射

| 情形 | 码 |
|---|---|
| 正常完成、残留标记被处理、有跳过文件 | 0 |
| 当前目录没有 `.mcasset/` | 1 |
| 删除资源文件、空目录或 `state.json` 失败 | 8 |
| 状态文件 schema 过新 | 10 |
| 状态文件损坏，或路径校验不通过 | 11 |

## 5. 需要回写的权威文档

| 文档 | 回写内容 |
|---|---|
| `docs/requirement.md` | FR-10 的表格补全（行为、可观察输出、约束、失败时、契约、验收）；11.2 追加 clean 的验收项；12 章追溯矩阵；4.2 的「可直接删除目录」改为已实现并指向验收 |
| `docs/decisions.md` | 新增 4 条决策：按状态精确删除、`.mcasset/` 一并删除、空目录沿父链清理、路径字面校验整次中止 |
| `docs/architecture.md` | 数据流加 clean 一节；目录布局加 4 个新文件；现状表加一行；扩展点里「clean 在实现时才注册入口」改为已落地 |
| `README.md` | 快速开始加 `clean`；命令列表加一行；「七条命令」改八条；删除「`clean` 为后续版本」 |
| `AGENTS.md` | 「命令」表加 clean；「简短说明」末尾的进度句改八条 |
| 本文件 | 实现完成后状态改「已实现」，勾选完成判据，移入 `docs/spec/archive/` |

## 6. 实现落点

```text
src/mcasset/paths.py（改） — remove_dir：os.rmdir，只用于删空目录
src/mcasset/workspace/clean.py（新） — Cleaning（root、deleted、forced、skipped、missing、bytes）、MarkerOutcome（state_removed、marker_removed）、invalid_paths、classify、execute、remove_marker
src/mcasset/workspace/__init__.py（改） — 导出 clean 子模块
src/mcasset/app/clean.py（新） — Request、Result、run
src/mcasset/cli/parser.py（改） — 注册 clean；epilog 加命令
src/mcasset/cli/dispatch.py（改） — clean 分支
src/mcasset/cli/commands/clean.py（新） — Namespace → Request → run → render → 0
src/mcasset/cli/render/clean.py（新） — 摘要、两条注意、跳过警告、预演末行
tests/test_workspace_clean.py（新） — 路径校验、四类判定、父链与状态删除的单元用例
tests/test_cli_clean.py（新） — 四类计数、退出码、预演、截断、只读的端到端
```

行数预估：`workspace.clean` 约 95 行、`app.clean` 约 70 行、`cli/render/clean` 约 65 行，均在 250 行上限内；`cli/commands/clean` 与 `status` 的同构。

## 7. 测试清单

| 编号 | 用例 | 对应 |
|---|---|---|
| T1 | 全量清理：检出后 `clean`，资源文件与 `.mcasset/` 全部消失，退出 0，计数四段与契约一致 | 契约验收第 1 条 |
| T2 | 用户自建文件保留：目录根的 `notes.txt` 与 `textures/block/my.png` 清理后仍在 | 契约验收第 1 条 |
| T3 | 空目录：全删后 `assets/` 消失；用户在 `textures/block/` 下建的空目录会让 `block/` 及其祖先保留 | 契约「空目录」 |
| T4 | 改动默认保留：改一个文件的内容（体积变化），`跳过 1 个`，文件仍在，`.mcasset/` 消失，警告列出路径 | 契约验收第 2 条 |
| T5 | `--force`：同 T4 加开关，文件消失，`强制删除 1 个`，注意列出去向 | 契约验收第 3 条 |
| T6 | 缺失：删掉一个已检出文件后 `clean`，`缺失 1 个`，退出 0 | 契约验收第 4 条 |
| T7 | 无 `.mcasset/`：退出 1，两段消息 | 契约验收第 6 条 |
| T8 | 残留标记：只留 `.mcasset/` 与几个资源文件，退出 0，三行警告，资源文件不动 | 契约验收第 6 条 |
| T9 | 损坏 11、schema 过新 10 | 契约验收第 6 条 |
| T10 | 路径逃逸：把一条记录改成 `assets/minecraft/../../evil.png`，退出 11，所有合法条目也没被删 | 契约验收第 7 条 |
| T11 | 预演：`--dry-run` 前后 `state.json` 与资源文件的内容、mtime 不变，输出为「将删除」并带末行 | 契约验收第 8 条 |
| T12 | 截断：21 个改动文件，默认 20 行 + 提示，`--all` 全量 | 契约验收第 9 条 |
| T13 | 中文与空格路径的分类与列表输出 | 契约验收第 10 条 |
| T14 | 只删不改：留下（跳过、自建）的文件内容与 mtime 不变；仓库文件（路径、体积、mtime）不变 | 契约「只读与不动保证」 |
| T15 | 空记录：`files` 为 `{}` 时输出「没有需要处理的文件」并删除 `.mcasset/` | 契约「输出」 |
| T16 | 目录替换：把记录中的一个文件换成目录，计入跳过；加 `--force` 仍跳过、目录还在 | 决策 1、2 |
| T17 | 参数拒绝：`clean 1.20.1`、`clean --only textures`、`clean --json` 均退出 1 且带用法提示 | 契约「参数」 |
| T18 | `.mcasset/` 非空：放入一个额外文件，`state.json` 被删、目录保留，输出 `目录标记保留` | 决策 3 |
| T19 | 排序：跳过与强制删除列表按码位升序，与 `--all` 无关 | 契约「输出」 |
| T20 | 结构门禁：新增文件通过分层、封装边界、250 行与不 `print` 检查 | `AGENTS.md` 的「约束」与 `check/test_architecture.py` |

## 8. 提交拆分

| 序 | 提交 | 内容 |
|---|---|---|
| 1 | `docs: 定义 clean 命令契约` | `commands/clean.md`、`contract/README.md` 的清单与截断约定 |
| 2 | `docs: 记录 clean 实现规格` | 本文件 |
| 3 | `feat(workspace): 增加快照清理的判定与执行` | `paths.remove_dir`、`workspace.clean`、`workspace/__init__.py`、T1–T3 / T16 / T18 的单元部分 |
| 4 | `feat(cli): 增加 clean 命令` | `app.clean`、parser、dispatch、commands、render、T1–T19 的端到端 |
| 5 | `docs: 回写 FR-10 与 clean 的验收、决策与架构` | 第 5 节列出的五份文档 + 本文件归档 |
| 6 | `docs: 收口 clean 任务状态` | `docs/STATUS.md`；按收口规则先提交占位版本再回填哈希 |

## 9. 非目标与遗留

- AC-25 的路径包含不在本轮：中间目录被换成指向外部的链接时，删除对象可能落在工作区之外。契约的「准确性边界」已如实写明。
- 不提供 `--json`：`clean` 是一次性动作，脚本化需求低；与 `status` 保持一致。
- 用户建的空目录会让整条祖先链保留，这是「不动用户结构」的代价，不为此加规则。
- 被跳过的文件在清理后失去归属记录，再次检出按目录冲突拒绝并需要 `--adopt`。这是契约「准确性边界」接受的结果，不是缺陷。

## 10. 完成判据

- [x] 契约与规格通过评审并落盘
- [x] `paths.remove_dir`、`workspace.clean` 的单元用例通过（T1–T3、T16、T18 的判定部分）
- [x] `clean` 的端到端用例通过（T1–T19）
- [x] 真实仓库冒烟：`checkout 1.20.1` 后 `clean`，资源文件与 `.mcasset/` 全部消失；同一目录再跑 `clean` 退出 1
- [x] 有改动时默认保留、`--force` 删除，两次输出与契约示例逐字一致
- [x] `--dry-run` 前后 `state.json` 与资源文件的内容、mtime 不变
- [ ] 门禁 `commit` / `push` 通过；新增文件符合分层与 250 行上限
- [x] `requirement.md` 的 FR-10、clean 的验收项、追溯矩阵与实现一致
- [x] 本文件状态改「已实现」并归档到 `docs/spec/archive/`
- [ ] `docs/STATUS.md` 收口，本任务改动全部提交
