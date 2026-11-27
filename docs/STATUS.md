# 任务状态

> 只保留**最新一次任务**的快照；每次任务结束时整体重写，不累积历史。
> **任务以「当前任务的改动全部提交」为结束标志**，因此「结束后」描述的是提交之后的状态。
> 历史变更看 `git log`，未解决的问题进 `docs/note/`。

## 任务

- 目标：T2——补齐规格 5.2 的索引四级回退
- 分支：`main`
- 时间：2026-11-27 21:28 → 22:55

## 开始前

- HEAD：`573fe7e docs: 用 dev 脚本统一本地运行命令`
- 工作区：干净，无未提交改动
- 测试：`uv run pytest -q` → 43 passed

## 变更说明

| 提交 / 文件 | 变更 |
|---|---|
| `feat: cfg 支持索引四级回退` | `repo.py`：`_resolve_index` 改为按 `assetIndex.id` → `assets` → 版本号主次段顺序尝试，命中即止；全部失败时 `index_error` 记录去重后的尝试列表。第 3 级用严格正则 `^\d+\.\d+\.\d+$`，两段版本与快照版本不回退 |
| 同上 | `tests/helpers/repo_factory.py` 支持写 `assets` 字段；新增 10 条用例（含 2 条 CLI 端到端） |
| `docs: 记录索引回退行为与待观察问题` | `AGENTS.md`、`docs/architecture.md` 同步现状；新增 `docs/note/Active/index-field-when-instances-disagree.md`；本文件 |

## 结束后

- HEAD：本文件所在提交，短哈希用 `git log -1 --format=%h -- docs/STATUS.md` 取得
- 工作区：干净，任务改动全部提交
- 测试：`uv run pytest -q` → 53 passed
- 真实仓库回归（`D:/BHTM/game/SCC/.minecraft`）：除 `scanned_at` 外 `repo-scan.json` 与 T1 逐字段一致（15 个版本、12 个索引、6 个多实例全部一致）——该仓库的版本都在第 1 级命中，回退未触发
- 遗留：无
