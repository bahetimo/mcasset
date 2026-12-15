# 任务状态

> 只保留**最新一次任务**的快照；每次任务结束时整体重写，不累积历史。
> **任务以「当前任务的改动全部提交」为结束标志**，因此「结束后」描述的是提交之后的状态。
> 历史变更看 `git log`，产品待决策进 `docs/decisions.md`，开发疑惑进 `docs/note/`。

## 任务

- 目标：按 S-08 实现规格补齐两项结构约束检查——输出边界扩展到 `cli/` 下除 `console.py` 外的全部模块并替换直接 `print`；新增 parser 注册与 `app/`、`cli/render/` 命令文件的结构完整性检查
- 判据：规格「完成判据」全部勾选；输出与既有快照逐字一致；全量测试与提交 / 推送门禁通过
- 方式：先提交实现规格与约束文档，再替换 CLI 输出、扩展检查与元测试，最后归档 S-08 与规格并收口；不推送
- 分支：`main`
- 时间：2026-12-15

## 开始前

- HEAD：`784dfd2`；工作区干净
- 现状：`cli/render/` 8 个文件共 85 处裸 `print`，`cli/parser.py` 有 3 处裸 `print`；输出边界只检查 `cli/commands/`；变更局部性没有自动检查
- 环境：Windows 11 / Python 3.10.20；`gate.py push` 基线 845 passed，6 skipped
- 待办：S-08（`structural-check-gaps`）为 Active，待按规格实现

## 变更说明

| 提交 | 变更 |
|---|---|
| `c1ee72b` | 新增结构检查补齐实现规格，细化两项结构约束缺口的处理与验证 |
| `87ba62c` | 明确 `AGENTS.md` 与架构文档中的输出边界和变更局部性约束 |
| `76559e0` | render 的 85 处裸 `print` 改为 `console.info`，parser 的 3 处改为 `console.error`；console docstring 说明唯一输出出处 |
| `577f93e` | 修正规格中对已重命名旧检查函数的引用 |
| `8a4a8ed` | 输出边界检查扩展为 `prints_in_cli`；新增 `command_module_gaps` 与元测试 |
| `f75b9a2` | 填写 S-08 结论并归档；规格标记已实现、勾选判据并移入 `docs/spec/archive/` |
| 本文件 | 整体重写 |

## 结束后

- HEAD：`f75b9a2`（本文件提交的父提交）
- 工作区：干净
- 测试：`pytest -q` → 852 passed, 6 skipped；`gate.py commit` → 320 passed, 1 skipped；`mypy` 无问题；`vulture` 无输出；逐提交 import 通过（6 个）
- 核对：
  - `src/mcasset/cli/` 下只有 `console.py` 直接调用 `print`；render 85 处与 parser 3 处均按输出流替换，既有测试与 golden 快照全部通过
  - 手工冒烟运行 `python -m mcasset --version` 输出 `mcasset 0.1.1`；参数错误退出码 1，错误与用法输出到 stderr，stdout 为空
  - `check/test_architecture.py` 通过；元测试覆盖裸 `print` 违规、`console.py` 与 `cli/` 外合规、命令模块缺失与补齐、`menu` 例外、非字面量与缺失 parser
  - S-08 已归档到 `docs/note/Archive/2026-12-15-structural-check-gaps.md`，注册表编号与 slug 未变

## 与规格/计划的偏差

- **多出一个文档修正提交**：规格第 8 节列了 6 个提交；实现后 `check/kit.py` 的旧函数名已不存在，规格正文中的引用触发文档检查，因此单独补了 `577f93e` 修正措辞。
- **规格与 S-08 在同一归档提交处理**：第 8 节未单列规格归档提交，按规格生命周期把规格状态、勾选与移入 `docs/spec/archive/` 和第 5 步的 note 归档合入 `f75b9a2`。
- **直接在 `main` 上提交**：未另开短期分支；变更按最小原子提交拆分，已在本地检查并通过推送门禁，未推送远端。
