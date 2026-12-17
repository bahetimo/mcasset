# 任务状态

> 只保留**最新一次任务**的快照；每次任务结束时整体重写，不累积历史。
> **任务以「当前任务的改动全部提交」为结束标志**，因此「结束后」描述的是提交之后的状态。
> 历史变更看 `git log`，产品待决策进 `docs/decisions.md`，开发疑惑进 `docs/note/`。

## 任务

- 目标：在 `state.json` 记录最后一次成功检出的规范化范围，并在 `status` 展示检出范围
- 判据：按 `docs/spec/archive/state-scope.md` 完成范围字段的读写、校验、写入时机与 `status` 输出；AC-59、AC-60 通过并登记台账
- 方式：先写 S-14/S-15 note 与规格并单独提交，再回写契约、实现 workspace / checkout / status 与测试，`diff` 暂不改用并记入 S-15
- 分支：`main`
- 时间：2026-12-17

## 开始前

- HEAD：`397b4d7`（工作区干净；分支 `main`）
- 现状：`state.json` 尚无范围字段；`status` 输出五行摘要；`diff` 工作区范围按 `state.files` 推断子包
- 环境：Windows 11 / Python 3.10.20

## 变更说明

| 提交 | 变更 |
|---|---|
| `1d51556` | 更新 S-14 状态范围字段分析的已知事实，记录选定方向 |
| `2be3120` | 登记 S-15，记录 `diff` 改用状态范围字段的分析 |
| `ca7afc9` | 单独提交 `docs/spec/state-scope.md` 实现规格（待实现） |
| `d9b48c4` | 回写 data-model、checkout-model、checkout、status、diff 契约，新增 D-69 与 AC-59/AC-60，更新架构 |
| `81408ed` | workspace 层新增 `ScopeSpec`、`State.scope`、读写校验与 `differs` |
| `44d6a0e` | `checkout` 成功检出时写入规范化范围，测试覆盖预演、失败、跳过与接管 |
| `23455a7` | `status` 增加固定「检出范围」输出行，更新 ranges 注释与测试 |
| `86463cb` | 新增 AC-59、AC-60 验收用例 |
| `580c9ef` | 归档 S-14 与实现规格，勾选验收台账 |
| 本文件 | 整体重写 |

## 结束后

- HEAD：`580c9ef`（本文件提交的父提交）
- 工作区：干净；分支 `main`
- 测试：`ruff`、格式与 `pytest -m gate` 通过；`uv run pytest -q` → 926 passed, 6 skipped
- 核对：
  - `state.json` 新检出始终写入 `scope`（全量为两个空数组），旧状态缺失按未记录读取，非法类型退出 11
  - `status` 输出「检出范围」行：全部 / 仅 / 全部，排除 / 仅，排除 / 未记录；不截断且不受 `--all` 影响
  - AC-59、AC-60 通过并登记台账；规格归档至 `docs/spec/archive/state-scope.md`
  - `diff` 行为不变，改用范围字段的后续事项保留在 S-15

## 与规格/计划的偏差

- 无。
