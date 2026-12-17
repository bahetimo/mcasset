# 状态记录检出范围与 status 展示 实现规格（FR-09）

- 轮次：2026-12-17
- 状态：已实现
- 上位契约：`docs/contract/data-model.md` 的「工作区状态」「schema 兼容规则」「文件损坏处理」；`docs/contract/checkout-model.md` 的「范围限定规则」；`docs/contract/commands/checkout.md` 的「默认行为」「范围提示」「--dry-run 输出」；`docs/contract/commands/status.md` 的「判定顺序」「统计口径」「输出」「准确性边界」「退出码」；`docs/contract/commands/diff.md` 的「比较范围与文件集合」「工作区范围推断」；`docs/acceptance.md` 的验收标准（FR-09，并影响 FR-04、FR-05 的既有断言）
- 定位：把「`state.json` 记录规范化后的检出范围、`status` 展示该范围」细化到可实现、可断言的程度。只覆盖 `status` 一侧；`diff` 改用该字段另见 S-15，不在本轮范围。不替代契约，行为以契约与验收为准，涉及契约变化先按「需要回写的权威文档」回写。
- 提交约定：本规格文件在实现开始前**单独提交**（只含本文件，状态保持「待实现」，放在 `docs/spec/` 根目录即可通过文档格式与引用检查）；该提交先于契约回写与代码提交，是后续工作的冻结依据。规格被确认后不再改方案，只修 bug。
- 归档说明：2026-12-17 起本文件归入 `archive/`，正文保留原样，按写作时点理解；现行契约见 `docs/contract/data-model.md` 与 `docs/contract/commands/status.md`。

## 1. 范围

做：

- `state.json` 增加可选顶层对象字段 `scope`，保存**最后一次成功检出**时使用的规范化 `--only` / `--exclude` 参数；schema 仍为 1。
- `checkout` 成功且非 `--dry-run` 时写入该字段（含全量检出的空范围）；旧状态缺失时按「未记录」处理。
- `differs()` 比较 `scope`，只有范围变化时也重写状态。
- `status` 增加固定输出行「检出范围：…」，只读取 `state.scope`，不做推断、不扫描磁盘，仍不读配置、扫描结果、清单，也不访问仓库。
- 契约、验收、决策、架构与测试的回写。

不做：

- 不改 `diff` 的工作区范围行为：`diff` 仍按 `state.files` 推断，不读取 `state.scope`（跟进项见 S-15）。
- 不改 `checkout` / `diff` / `export` / `clean` / `verify` 的命令行参数、范围语义、统计口径、退出码与其余输出。
- 不新增命令、参数、配置项或 schema 版本；不迁移或回写旧状态文件。
- 不改 `clean` / `export` / `verify` 对范围字段的使用（它们不读取该字段，只共享 `load_state` 的校验）。
- 不改空目录清理、路径安全、进度与菜单行为。

## 2. 数据来源与分层

| 输入 | 来源 | 用途 |
|---|---|---|
| 规范化范围参数 | `app.checkout` 解析后的 `manifest.Scope` | 构造写入状态的 `ScopeSpec` |
| 状态范围字段 | `State.scope`（`ScopeSpec \| None`） | `status` 展示；`checkout` 写入时与旧状态比较 |
| 状态文件 | `workspace.store.load_state` / `save_state` | 读写、类型校验与 `differs` |

分层：

- 工作区层（`workspace/model.py`）：新增纯数据 `ScopeSpec`（`only` / `exclude` 两个字符串元组），不导入 `manifest`；`State.scope` 类型为 `ScopeSpec | None`。
- 工作区层（`workspace/store.py`、`workspace/plan.py`）：读取校验、序列化、`differs()` 与 `next_state` 透传。
- 用例层（`app/checkout.py`）：从本次检出的 `manifest.Scope` 构造 `ScopeSpec` 传给 `_apply` / `next_state`；`app/status.py` 的 `Result` 已携带 `state`，无需新增数据流。
- 命令层（`cli/render/status.py`）：只把 `state.scope` 渲染成一行文本，不判断业务规则。
- 基础层不变；`workspace/ranges.py` 不参与本功能，只更新已失效的模块注释。

## 3. 本轮决策

| 编号 | 决策 | 理由 |
|---|---|---|
| 1 | `scope` 为顶层可选对象：`{"only": [...], "exclude": [...]}`，两个键始终存在；缺失表示「未记录」，空数组表示该参数未使用 | 全量检出也必须写入（两个空数组），否则无法区分全量检出与旧状态；单字段对象比两个散落字段更难出现半套状态 |
| 2 | 存入的是 `checkout` 实际用于裁剪的规范化结果：已剥离 `assets/minecraft/` 前缀、统一 `/`、去首尾斜杠、空段忽略、去重，再按 Unicode 码位升序排序；保留原大小写；不丢弃零匹配前缀 | 复用 `manifest.parse_scope` / `app.source.parse_scope_arg`，不另造规则；排序保证相同范围的不同输入顺序写出同一份状态，`differs()` 稳定；范围匹配大小写敏感，不能做大小写折叠；零匹配也是用户声明的范围 |
| 3 | 字段保持 schema 1 的可选字段；读取时缺失按 `None`（未记录）；存在时必须是对象，`only` / `exclude` 必须都是数组且元素为非空字符串，否则按文件损坏退出 11；对象内未知键忽略 | 沿用 `empty_dirs_pruned` 与「schema 兼容规则」先例：缺失有默认值、类型不符损坏、旧工具忽略未知字段；无需升 schema |
| 4 | 只在成功且非 `--dry-run` 的检出结束时随状态写入；`--adopt`、`--force`、跳过与缺失不影响所记录的范围 | 状态写入发生在全部文件与目录操作之后，失败或中断时旧状态保持不变；字段语义固定为「最后一次成功检出时声明的范围」，不承诺磁盘现状与范围完全相等 |
| 5 | `differs()` 比较 `scope`；旧状态的 `None` 与新检出的空 `ScopeSpec()` 不相等 | 只改变范围、文件集合恰好相同的检出必须重写状态，否则下一次读到的仍是旧范围 |
| 6 | `status` 固定输出一行「检出范围」，位置在「检出时间」之后、「文件」之前；旧状态输出「未记录」；范围列表完整输出、不截断，`--all` 不影响该行 | 输出结构稳定，所有状态都有明确口径；范围前缀通常很少，截断会藏掉用户声明的范围；`--all` 的既有语义只控制文件列表 |
| 7 | 渲染文案：全量「检出范围：全部」；仅 only「检出范围：仅 a、b」；仅 exclude「检出范围：全部，排除 a、b」；两者都给「检出范围：仅 a、b，排除 c、d」；旧状态「检出范围：未记录」 | 与 `checkout` 的「只保留 / 排除」语义一致，单行可读，且能明确区分「没有 only」与「全部」 |
| 8 | `status` 不从 `files` 推断范围、不读取 `scope` 之外的字段参与判断；`diff` 本轮不读取 `scope` | 快而精确地展示声明范围；推断是近似，且 `diff` 的行为变化需要单独改契约与验收，留在 S-15 |

## 4. 行为规格

### 状态文件字段

顶层新增可选字段 `scope`，schema 仍为 `1`。新检出状态示例（全量）：

```json
{
  "schema": 1,
  "repo": "D:/Games/.minecraft",
  "version": "1.20.1",
  "index": "5",
  "checked_out_at": "2026-12-17T10:00:00+08:00",
  "scope": {
    "only": [],
    "exclude": []
  },
  "empty_dirs_pruned": true,
  "files": {}
}
```

只给 `--only textures --exclude textures/block` 时：

```json
"scope": {
  "only": ["textures"],
  "exclude": ["textures/block"]
}
```

规则：

1. **规范化**：`ScopeSpec(only, exclude)` 构造时对两个列表各自去重并按 Unicode 码位排序，存为元组；原始大小写保留，不再次解析前缀。`load_state` 读取后同样构造 `ScopeSpec`，因此内存与写回都是规范形式。
2. **写入**：`save_state` 在 `state.scope` 非 `None` 时写入 `scope` 对象（两个数组，顺序为规范顺序）；`state.scope` 为 `None` 时不写该键（仅用于不经过新检出的状态对象，真实检出始终写入）。
3. **读取校验**：
   - 键 `scope` 缺失 → `State.scope = None`（旧状态）。
   - `scope` 存在但不是对象（含 `null`、数组、字符串、数字）→ 文件损坏，退出 11。
   - `scope` 内缺少 `only` 或 `exclude`，或任一不是数组 → 文件损坏，退出 11。
   - 数组元素不是字符串，或为空字符串（含纯空白按非空检查；空串 `""` 拒绝）→ 文件损坏，退出 11。
   - 对象内未知键忽略；数组内重复项与乱序不视为损坏，读取时规范化为去重排序后的元组。
   - 校验在 `load_state` 统一执行：`status`、`diff`、`checkout`、`clean`、`export` 读到非法 `scope` 均按状态损坏退出 11（这些命令的错误消息与恢复指引沿用 `state.json` 的损坏处理）。
4. **兼容**：schema 保持 1；旧版本工具读到 `scope` 作为未知顶层字段忽略；旧版本工具写回的状态不含 `scope`，新工具按「未记录」读取；不做迁移。

### 检出写入

- `checkout` 在范围解析后得到 `only` / `exclude`（已由 `parse_scope_arg` 校验并去重），用它们构造 `ScopeSpec`；无论是否给出范围参数、是否 `--adopt` / `--force` / 有跳过文件，都把本次 `ScopeSpec` 传给 `next_state`。
- `next_state` 把 `scope` 写入新 `State`；`differs(old, new)` 增加 `old.scope != new.scope` 比较。
- `--dry-run` 不进入执行阶段，不写状态，`scope` 不变。
- 检出在状态写入前失败（路径安全、空间不足、写入 / 删除 / 目录删除失败等）时状态不更新，旧 `scope` 保留；首次检出失败不产生状态。
- 旧状态检出后重写为新状态，并带上本次 `scope`（即使本次范围与旧状态推断一致）。

### `status` 输出

判定顺序与只读保证不变，仍只读 `state.json` 与工作区资源，不读配置、扫描结果、清单，不访问仓库。

输出结构（`检出范围` 行位于「检出时间」之后、「文件」之前；前六行总是输出）：

```text
工作区：D:/work
仓库：D:/Games/.minecraft
快照版本：1.20.1（索引 5）
检出时间：2026-12-17T10:00:00+08:00
检出范围：全部
文件：7846 个，其中 0 个已修改、0 个缺失
```

各情形的范围行：

| 状态 | 输出 |
|---|---|
| 旧状态，无 `scope` 字段 | `检出范围：未记录` |
| `only: []`、`exclude: []` | `检出范围：全部` |
| `only: ["sounds", "textures"]`、`exclude: []` | `检出范围：仅 sounds、textures` |
| `only: []`、`exclude: ["textures/block"]` | `检出范围：全部，排除 textures/block` |
| `only: ["textures"]`、`exclude: ["textures/block"]` | `检出范围：仅 textures，排除 textures/block` |

- 列表用 `、` 连接；按存储的规范顺序（Unicode 码位升序）输出；不截断，`--all` 不改变该行。
- 零匹配前缀照常显示（如 `检出范围：仅 nope`），`files` 为空也显示范围而非推断全量。
- 不新增警告、不改变退出码：有范围、有改动、有缺失都退出 0；无状态 1、读取失败 8、schema 过新 10、状态损坏（含 `scope` 类型非法）11。

### 其他命令

- `diff` 本轮不读取 `state.scope`，工作区模式继续按「工作区范围推断」使用 `state.files`，输出与现在一致；`state.json` 带 `scope` 字段时当前加载逻辑忽略未知字段，行为不变。仅作为共享 `load_state` 的后果，非法 `scope` 类型在 `diff` 中也退出 11。
- `export`、`clean`、`verify` 不读取范围字段，行为不变（共享损坏校验）。
- `workspace/ranges.py` 的推断与磁盘扫描逻辑不变，只把注释 / 文档字符串里「状态文件不记录原始 `--only` / `--exclude`」改为说明该字段存在但 `diff` 暂未使用（见 S-15）。

## 5. 需要回写的权威文档

先改文档、再实现：

- `docs/contract/data-model.md` 的「工作区状态」：字段表、JSON 示例、规范化与写入语义；「schema 兼容规则」：`scope` 缺失 / 类型非法的口径。
- `docs/contract/checkout-model.md` 的「范围限定规则」：成功检出把规范化范围写入状态；`--dry-run` 与失败不写。
- `docs/contract/commands/checkout.md` 的「默认行为」或「范围提示」：状态记录了本次规范范围（一句话指针到 `data-model.md` 即可，不复制规则）。
- `docs/contract/commands/status.md` 的「判定顺序」「统计口径」「输出」「准确性边界」：新增固定行、四种文案 + 未记录、位置、不截断、只读不变；把所有输出示例补上范围行。
- `docs/contract/commands/diff.md` 的「工作区范围推断」：删除「状态文件不记录原始 `--only` / `--exclude`」这一已失效表述，改为「状态记录了范围，但本命令当前仍按 `files` 推断（见 S-15）」；行为描述不变。
- `docs/decisions.md`：新增一条 D（取当时的下一个可用编号）记录「状态记录规范化范围、schema 保持 1、仅 `status` 展示、`diff` 跟进见 S-15」，并在 D-18 的理由里标注状态已记录范围但 `diff` 暂未改用。
- `docs/acceptance.md`：在「验收标准」末尾新增两条 AC（按编号只增原则取当时的下一个可用编号，回写时再定编号）：
  - 检出范围写入状态：全量、只有 `only`、只有 `exclude`、两者、嵌套前缀、顶层文件、零匹配；排序去重；`--dry-run` / 失败不改状态；旧状态检出后补写；
  - `status` 展示范围：上述各情形 + 旧状态「未记录」+ `scope` 类型非法退出 11 + 只读不变；
  并在 `docs/acceptance-ledger.md` 登记待跑。
  - 既有 AC-37 / AC-38 的描述不包含固定输出行数之外的具体行文，保持成立；对应验收测试若断言整段输出需同步更新。
- `docs/architecture.md`：数据流与状态字段说明补一行 `scope`（`status` 只读展示）；`workspace/ranges.py` 的角色仍是 `diff` 的推断与工作区扫描。

## 6. 实现落点

| 文件 | 内容 |
|---|---|
| `src/mcasset/workspace/model.py` | 新增冻结 dataclass `ScopeSpec(only: tuple[str, ...] = (), exclude: tuple[str, ...] = ())`，构造时去重排序；`State.scope: ScopeSpec \| None = None` |
| `src/mcasset/workspace/store.py` | `_load_scope` 校验并构造 `ScopeSpec`；`load_state` 读取 `scope`；`save_state` 写 `scope`（非 None 时）；`differs` 增加比较 |
| `src/mcasset/workspace/plan.py` | `next_state` 增加关键字参数 `scope: ScopeSpec`（或默认 `ScopeSpec()`），写入新 `State` |
| `src/mcasset/app/checkout.py` | 构造本次 `ScopeSpec`，经 `_apply` 传给 `next_state` |
| `src/mcasset/cli/render/status.py` | `report` 在「检出时间」后输出 `检出范围：…`；新增私有格式化函数 |
| `src/mcasset/workspace/ranges.py` | 更新模块注释中「状态文件不记录原始参数」的失效表述 |
| `tests/test_workspace.py`、`tests/test_cli_status.py`、`tests/test_cli_checkout.py`、`tests/test_cli_diff.py`、`tests/acceptance/` | 见测试清单；现有 `status` 输出断言统一补范围行 |

依赖与行数：`workspace` 不导入 `manifest`，`ScopeSpec` 是纯数据；`cli/render/status.py` 只读 `result.state.scope`；各文件远低于 250 行。

## 7. 测试清单

| 编号 | 断言 | 对应 |
|---|---|---|
| T1 | `ScopeSpec` 规范化：乱序、重复、大小写保留、空列表；`only` / `exclude` 独立 | 契约「工作区状态」；第 3 节决策 1–3 |
| T2 | `state.json` 序列化 / 读取往返：全量、仅 only、仅 exclude、两者都写两个数组；`scope` 缺失读为 `None`；旧格式 `files` 字符串记录并存时正常 | 契约「工作区状态」「schema 兼容规则」 |
| T3 | `scope` 损坏：非对象、`null`、缺 `only` / `exclude`、非数组、元素非字符串、空字符串——`load_state` 抛损坏，`status` 退出 11 | 契约「文件损坏处理」 |
| T4 | `differs`：`None` 与空 `ScopeSpec` 不等；只改 `only` 不同即重写；相同范围不重写 | 契约「工作区状态」 |
| T5 | `checkout` 写入：全量、`--only`、`--exclude`、两者、嵌套、顶层文件、零匹配各写规范 `scope`；`--only` 输入顺序不同得到同一 JSON | 契约「范围限定规则」 |
| T6 | `checkout` 不写 / 不改：`--dry-run`、路径安全失败、空间失败、写入中失败后 `state.json` 内容与 `scope` 不变；旧状态检出后补写 `scope` | 契约「--dry-run 输出」；AC-23 |
| T7 | 跳过与接管：`--force` 未给时跳过文件、`--adopt` 覆盖后，`scope` 仍为本次声明范围，不被磁盘残留改写 | 第 3 节决策 4 |
| T8 | `status` 输出：无 `scope` → 未记录；全量 → 全部；仅 only、仅 exclude、两者、多个前缀、嵌套前缀、顶层文件、零匹配逐字断言；长列表完整不截断；`--all` 不改变范围行 | `commands/status.md` 输出 |
| T9 | `status` 兼容与只读：旧状态、删除配置与仓库后执行；执行前后 `state.json` 与资源内容 / mtime 不变；范围行来自状态而不依赖磁盘文件 | AC-38 扩展 |
| T10 | `diff` 回归：带 `scope` 字段的新检出状态仍按原来 `state.files` 推断输出，不出现新提示；旧状态行为不变 | 本轮不做范围；S-15 |
| T11 | 其他消费者：`clean` / `export` / `verify` 在新状态（带 `scope`）下行为与输出不变；`scope` 非法时统一 11 | 契约「schema 兼容规则」 |

验收测试：在 `tests/acceptance/` 为上述两条新 AC 增补用例（回写验收时确定编号；或扩展既有 status 验收文件），并在台账登记待跑后再跑通过。

## 8. 提交拆分

1. `docs: 增加 S-15 diff 范围改用状态字段分析` —— 新 note 与 S 编号注册（仅 note 与 `docs/note/README.md`）。
2. `docs: 增加检出范围与 status 展示实现规格` —— 仅 `docs/spec/state-scope.md`，状态保持「待实现」；在契约回写与任何代码改动之前单独提交，并通过 `check/gate.py commit`。
3. `docs: 回写检出范围字段与 status 展示契约` —— `contract/` 四处、`decisions.md`、`acceptance.md` 与台账登记、`architecture.md`。
4. `feat(workspace): 状态记录规范化检出范围` —— `ScopeSpec`、`store`、`plan` 与 T1–T4。
5. `feat(cli): checkout 写入检出范围` —— `app/checkout` 与 T5–T7。
6. `feat(cli): status 展示检出范围` —— `cli/render/status`、测试与输出示例对齐，以及 T8–T11。
7. `test: 补充检出范围验收用例` / `docs: 勾选验收台账` —— 新 AC 用例、台账记录（如按流程需要拆分）。

每个提交过一个可独立验证的事；文档回写在功能提交之前，同一提交内不混格式化。

## 9. 非目标与遗留

- `diff` 工作区范围改用 `state.scope`：不在本轮，分析、待拍板项与改动清单见 S-15。本轮完成后 `state.json` 已有精确范围，但 `diff` 仍按 `files` 推断。
- 不记录每次检出历史，不记录实际成功写入的范围统计，不记录被跳过 / 被接管文件；`scope` 只是最后一次成功检出的声明范围。
- 不定义范围变更迁移策略：旧状态在下一次成功检出时自然补写。
- 不改变 `status` 的文件统计口径（仍只数 `files`，仍不扫描磁盘、不统计用户自建文件）。
- 不为 `status` 增加 `--json` 或范围截断参数。

## 10. 完成判据

- [x] 规格已在实现开始前单独提交并通过 `commit` 门禁。
- [x] 契约与决策、验收条目已先回写，`docs/spec/state-scope.md` 状态改为已实现并归档。
- [x] `state.json` 的 `scope` 读写、规范化、校验、`differs` 与 `next_state` 均有实现与测试；旧状态读取为 `None`。
- [x] `checkout` 成功（非预演）写入范围；`--dry-run` 与各类失败不改变状态中的范围。
- [x] `status` 在正确位置输出范围行，五种情形逐字符合第 4 节；仍只读、不读配置 / 清单 / 仓库、不扫描磁盘。
- [x] `diff` / `clean` / `export` / `verify` 行为无回归（非法 `scope` 统一按状态损坏 11 除外）。
- [x] `uv run pytest -q` 全绿；新增的两条范围 AC 验收通过并登记台账；`check/gate.py push` 通过。
