# 任务状态

> 只保留**最新一次任务**的快照；每次任务结束时整体重写，不累积历史。
> **任务以「当前任务的改动全部提交」为结束标志**，因此「结束后」描述的是提交之后的状态。
> 历史变更看 `git log`，未解决的问题进 `docs/note/`。

## 任务

- 目标：修复 CI 中 STATUS 提交哈希核对因浅克隆误报的问题，并加固 push 门禁的收口核对
- 判据：四个 CI 矩阵 job 与 commit messages job 通过；本地 `gate.py ci` 通过；父提交取不到时显式报错且有回归测试
- 方式：检查 job 的 checkout 取完整历史；收口核对改用 `rev-parse --verify -q` 取父提交，取不到就报错；不改产品代码、不改版本号
- 分支：`main`（直接提交）
- 时间：2026-12-02

## 开始前

- HEAD：`cc99c1b`
- 工作区：干净
- 测试：`uv run pytest -q` → 356 passed；`pytest -m gate -q` → 141 passed
- 现状：CI 上四个矩阵 job 全部失败于「docs/STATUS.md 引用了不存在的提交」；本地历史完整，同一检查通过。根因是 check job 默认浅克隆，只有 tip 一个提交

## 变更说明

| 提交 | 变更 |
|---|---|
| `a260c43` | check job 的 checkout 补 `fetch-depth: 0`，与 commit messages job 一致；祖先提交在 CI 的 git 历史里可见 |
| `0f11465` | `status_closure` 用 `rev-parse --verify -q` 取父提交，取不到时显式报「没有父提交」；新增孤儿根提交的回归测试，防止空串前缀比较放行 |
| 本文件 | 收口任务状态 |

## 结束后

- HEAD：`b9f84b5`
- 工作区：干净，任务改动全部提交
- 测试：`uv run pytest -q` → 357 passed；`pytest -m gate -q` → 142 passed
- 核对：
  - 本地 `uv run python check/gate.py ci` 通过：lint、格式、gate 测试、mypy、vulture、全量测试、收口核对与逐提交 import
  - CI 用同一套判据复核；推送后确认四个矩阵 job 与 commit messages job
  - 未改产品代码、未改版本号

## 与规格/计划的偏差

- 只修克隆深度与父提交取值；`status_commits_exist` 在真正的浅克隆里仍会报错，这是诚实的结果，没有做浅克隆特判
- 上一轮「浅克隆里空父提交会静默放行」的判断有误：`rev-parse` 失败时会把 `<hash>^` 原样写进 stdout，形成伪父提交，且哈希探测会先失败。本次改动把这条退化路径变成显式报错，并没有修掉一个实际发生过的静默放行
