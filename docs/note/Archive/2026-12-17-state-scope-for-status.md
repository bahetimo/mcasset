# state.json 记录检出范围以支撑 status 展示

- 编号：S-14
- 状态：Archived
- 提出：2026-12-14
- 关联：FR-09、D-26、D-27、`contract/data-model.md` 的「工作区状态」「schema 兼容规则」、`contract/commands/status.md` 的「统计口径」、`src/mcasset/workspace/ranges.py`

## 已知事实

- `state.json` 当前字段为 `repo` / `version` / `index` / `checked_out_at` / `empty_dirs_pruned` / `files`；`empty_dirs_pruned` 是可选布尔值，缺失按 `false` 读取，类型不符退出码 11。`files` 是路径到 `{hash, size, mtime_ns}` 的映射，不含目录，也不含原始的 `--only` / `--exclude`。
- 契约的「schema 兼容规则」已规定同 schema 可选字段的语义：缺失按默认值读取，存在但类型不符按文件损坏退出码 11，旧版本工具读到未知字段时忽略。`empty_dirs_pruned` 是保持 schema 1 新增可选字段的先例。
- `workspace/ranges.py` 明确写了「状态文件不记录原始 `--only` / `--exclude`」，`diff` 的工作区模式只能从 `state.files` 反推一级子包与顶层文件；嵌套范围（如 `textures/block`）与 `--exclude` 无法还原。
- `status` 的契约是只读 `state.json` 与工作区资源，不读配置、扫描结果、清单，也不扫描磁盘；文件数直接取 `files` 的条目数。
- 空目录清理已落地（`workspace/prune.py`、`empty_dirs_pruned`），候选集合来自本次 `Plan` 的移除列表与检出时的遗留扫描，不读取范围字段；相关决策与实现已记录在 `docs/spec/archive/checkout-empty-dirs.md`。
- 状态读取对未知顶层字段没有显式校验，当前实现会忽略。
- `workspace/store.py` 的 `differs()` 比较 `repo` / `version` / `index` / `files` / `empty_dirs_pruned`；若 `State` 新增字段而不加入比较，只有范围变化的检出不会重写状态。

## 当前猜想

- 空目录清理与 `status` 展示范围是两件事，前者不依赖后者，已由实现证实。
- 若引入范围字段，它只能用于展示，不能反过来驱动检出计划、范围裁剪或空目录清理；`state.files` 与当次 `Plan` 仍是唯一权威。
- 存原始参数会在检出中断、`--force`、跳过文件、`--adopt` 等情况下与磁盘现状不一致，因此字段值只表示「最后一次成功检出时使用的范围参数」，不能当作当前工作区的事实来源。

## 待验证

- 字段名与结构：保存规范化后的 `--only` / `--exclude`，还是保存规范化后的范围谓词；需要定义前缀剥离、逗号切分、重复项合并、`--exclude` 叠加、大小写与顶层文件的存储形式。
- 全量检出、`--exclude` 单独使用、顶层文件（如 `sounds.json`）、嵌套范围、零匹配范围分别存储为什么值、`status` 分别显示什么。
- 旧状态（无字段）与新状态被旧版本工具读取时的展示与兼容口径；字段保持 schema 1 的可选字段，缺失时的默认值（未知）如何渲染。
- 若新增字段，`differs()`、`save_state` / `load_state`、`status` / `diff` / `export` / `clean` 各消费方的读取策略，以及测试与快照的改动范围。

## 结论

已解决（2026-12-17）：`state.json` 新增可选 `scope` 字段，记录最后一次成功检出的规范化 `only` / `exclude`（schema 保持 1）；`status` 固定输出「检出范围」行，旧状态显示「未记录」。决策见 D-69，实现规格见 `docs/spec/archive/state-scope.md`，验收见 AC-59、AC-60。空目录清理不依赖该字段；`diff` 改用范围字段另行跟进，见 S-15。
