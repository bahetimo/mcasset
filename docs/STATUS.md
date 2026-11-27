# 任务状态

> 只保留**最新一次任务**的快照；每次任务结束时整体重写，不累积历史。
> **任务以「当前任务的改动全部提交」为结束标志**，因此「结束后」描述的是提交之后的状态。
> 历史变更看 `git log`，未解决的问题进 `docs/note/`。

## 任务

- 目标：实现 `mcasset list`（FR-03）：默认表格、`--by-index`、`--json`、`--all`，并把截断、分组与注意行的口径回写权威文档
- 附带：`cfg` 一致性摘要改用自然序；扫描记录的条件必填校验
- 分支：`main`
- 时间：2026-11-28 00:34 → 01:05

## 开始前

- HEAD：`3c3c0e4 docs: 约定注释不引用规格编号`
- 工作区：干净，无未提交改动
- 测试：`uv run pytest -q` → 53 passed
- 开发期配置：`MCASSET_HOME=.var/mcasset`；仓库 `D:/BHTM/game/SCC/.minecraft`（15 个版本、12 个索引）

## 变更说明

| 提交 | 变更 |
|---|---|
| `docs: 新增 list 本轮实现规格` | 新增 `docs/spec/list.md`：范围、8 条决策、行为规格、回写清单、T1–T20、提交拆分；`AGENTS.md` / `README.md` / `docs/architecture.md` 登记 `docs/spec/`；新增两份遗留 note |
| `docs: 明确 list 的截断口径与分组呈现` | AC-01 方法改为 `list --all`；6.2 补齐 20 行截断、`--by-index` 分组版式、注意行顺序与计数、空扫描、JSON 的 `count` / 条件字段 / 开关组合 |
| `fix(config): 校验扫描记录的条件必填字段` | `load_scan` 在 `consistent=false` 缺 `reason`、`index=null` 缺 `index_error` 时以 11 退出；新增 4 项测试 |
| `feat(cli): 实现 list 命令` | 新增 `order.py`（自然序、`null` 最后、原串兜底）；`cli.py` 增加 `list` 子命令、表格 / 分组 / JSON 渲染、注意行与空扫描；新增 5 项排序测试、17 项端到端测试；同步 README/AGENTS/architecture |
| `fix(cli): cfg 一致性摘要按自然序排列` | 多实例摘要改用 `(natural_key(version), version)`；新增 1 项测试 |
| 本次提交 `docs: 约定提交正文并记录 list 任务状态` | 重写本文件；AGENTS 要求提交正文；architecture 更新测试数与 `repo` 调用方向；`docs/spec/list.md` 标记已实现与完成判据 |

行为结果：

- 默认视图三列，按「索引自然序 → 版本自然序」；`null` 索引排最后并显示 `-`；超过 20 行截断，`--all` 显示全部。
- `--by-index` 以 `索引 <id>（N 个版本）` 为组标题，版本行缩进；截断只计版本行。
- 注意行固定为「缺索引 → 多实例不一致 → 共用索引」，截断与分组下都输出，JSON 下不输出。
- `--json` 为 ASCII、`count` 等于数组长度、不受截断影响；`consistent=false` 带 `reason`，`index=null` 带 `index_error`。
- 空扫描文本只输出一条注意行，JSON 输出 `count: 0`。
- `list` 只读扫描结果，不调用 `repo`；配置后删除仓库仍可执行。

## 结束后

- HEAD：本文件所在提交，短哈希用 `git log -1 --format=%h -- docs/STATUS.md` 取得
- 工作区：干净，任务改动全部提交
- 测试：`uv run pytest -q` → 80 passed
- 冒烟（真实仓库 `D:/BHTM/game/SCC/.minecraft`）：
  - `list`：15 行数据 + 3 条共用索引注意行；同一索引的版本相邻
  - `list --by-index`：12 个索引组；含 `-` 的组由测试覆盖，本仓库无缺索引版本
  - `list --json`：输出为 ASCII，`count=15`，可被 `json.loads` 解析
  - `list --all`：19 行（表头 + 15 数据 + 3 注意）
  - AC-01 三方：`cfg` 15/12、`list --all` 15 行/12 索引、`--json` 15/12
  - `cfg` 摘要：`1.21.8` 排在 `1.21.10` 之前
- 遗留：
  - `docs/note/Active/single-instance-missing-jar.md`
  - `docs/note/Active/scan-repo-mismatch.md`
  - `checkout` 未实现
  - `cfg` 摘要是否受 20 行截断约束，规格未明确（见 `docs/spec/list.md` 第 9 节）
- 版本：`0.1.0` 未变（按约定只在发布节点升）
