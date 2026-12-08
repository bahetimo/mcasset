# 任务状态

> 只保留**最新一次任务**的快照；每次任务结束时整体重写，不累积历史。
> **任务以「当前任务的改动全部提交」为结束标志**，因此「结束后」描述的是提交之后的状态。
> 历史变更看 `git log`，产品待决策进 `docs/decisions.md`，开发疑惑进 `docs/note/`。

## 任务

- 目标：把 `docs/requirement.md` 按内容归位并拆为 `docs/acceptance.md` 验收基线——术语、动作词、产品边界并入契约概念，非目标、外部约束、前提、待决策与风险并入 `decisions.md`，删除 `requirement.md`
- 判据：`acceptance.md` 是 AC / NFR / FR 的唯一定义源；全仓现行文档无 `requirement.md` 引用；`check/docs.py` 与元测试改指 acceptance；commit / push 门禁通过
- 方式：从 `main` 开 `docs/acceptance-split`，先迁契约概念与决策背景，再把 requirement 改名并重写为验收基线，最后同步检查器、引用与状态
- 分支：`docs/acceptance-split`
- 时间：2026-12-08

## 开始前

- HEAD：`28b2ce6`（`main`）
- 工作区：干净；八条命令可用；S-09 已由上一任务归档，AC-42 与 NFR-09 已落地
- 现状：`requirement.md` 同时承载验收判据、契约摘要与背景说明；§5 的 10 张 FR 表与 `contract/commands/` 重复，Q-01 实际已由 D-03 与 NG-06 关闭
- 测试：以 `main` 的 207 条 gate 用例、614 passed / 5 skipped 全量用例为基线

## 变更说明

| 提交 | 变更 |
|---|---|
| `632225e` | 把对象术语、动作词、产品边界迁入 `contract/concepts.md`，契约内的「产品边界」引用改指 concepts，NG-05 同步 |
| `269c5b0` | `decisions.md` 扩为背景文档：新增非目标、外部约束、已验证的前提、待决策与风险；删掉 requirement 中重复的 §3.2、§4、§7–§10 |
| `d01e64c` | `requirement.md` 改名为 `acceptance.md` 并重写为「非功能判据 / 验收标准 / 追溯矩阵」；`check/docs.py` 的定义源切到 acceptance，补元测试；全部现行引用同步 |
| 本文件 | 收口任务状态与「结束后」HEAD |

## 结束后

- HEAD：`d01e64c`（本文件提交的父提交）
- 工作区：干净，任务改动全部提交；`uv.lock` 已恢复，未进入版本
- 测试：`pytest -q` → 615 passed, 5 skipped；`pytest -m gate -q` → 208 passed
- 核对：
  - `check/gate.py commit` 通过：lint、格式、语义检查
  - `check/gate.py push` 通过：再加 mypy、vulture、全量测试与逐提交 import
  - 全仓现行文档检索 `requirement` 无命中；`acceptance.md` 收录 42 条 AC、9 条 NFR、10 条 FR
  - 未改版本号；仓库仍只读
- 说明：任务在 `docs/acceptance-split` 完成，合并回 `main` 后删除分支

## 与规格/计划的偏差

- 扩展验收按实际归属收纳 AC-15、AC-16、AC-25–AC-42；AC-17–AC-24 属于 MVP，未按编号区间误切。
- 非功能判据表增加「规则所在」列，把每条的契约落点写在验收基线里，避免再回查已删除的 FR 明细表。
- 计划中的「删 §1」实际保留了两行产品说明作为 `acceptance.md` 的引子，避免验收文档失去对象。
- `check/docs.py` 除改定义源外，补了一条「acceptance 定义可被识别」的正向元测试；`test_docformat_self.py` 的文档地图样本同步改名。
- `pre-commit` 钩子经 `uv run` 执行会改写 `uv.lock` 的包源；每次门禁后恢复，不属于本任务改动。
