# 任务状态

> 只保留**最新一次任务**的快照；每次任务结束时整体重写，不累积历史。
> **任务以「当前任务的改动全部提交」为结束标志**，因此「结束后」描述的是提交之后的状态。
> 历史变更看 `git log`，未解决的问题进 `docs/note/`。

## 任务

- 目标：按 Repository Guide 结构重组 `AGENTS.md`，补建架构、笔记与任务状态规范
- 分支：`main`
- 时间：2026-11-27 12:28 → 12:58

## 开始前

- HEAD：`e23c44a chore: 初始化项目骨架`
- 工作区：干净，无未提交改动
- 测试：`uv run pytest -q` → 3 passed

## 变更说明

| 文件 | 变更 |
|---|---|
| `AGENTS.md` | 重组为 Repository Guide：命令、文档记录规范、版本管理（执行方式 / 约束 / 流程 / 版本号）、架构（目录结构 / 简短说明）、约束。原「技术约束」表移出，「测试」并入「约束」；新增「纯文档改动省略 scope」与「任务以改动全部提交为结束」两条规则 |
| `README.md` | 接收「技术约束」表；文档索引补 `architecture.md`、`STATUS.md`、`note/` |
| `docs/architecture.md` | 新增：分层与依赖方向、数据落点、三条命令的数据流、目录布局、扩展点、现状 |
| `docs/note/README.md` | 新增：Active / Archive / Rejected 三态约定，以及「已知事实」与「当前猜想」必须分节 |
| `docs/STATUS.md` | 新增：本文件 |

行为与契约未变：`src/`、`tests/`、`docs/requirement.md`、`docs/specification.md` 均未改动。

## 结束后

- HEAD：本文件所在提交，短哈希用 `git log -1 --format=%h -- docs/STATUS.md` 取得
- 工作区：干净，任务改动全部提交
- 测试：`uv run pytest -q` → 3 passed
- 遗留：无
