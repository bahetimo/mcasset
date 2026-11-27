# 任务状态

> 只保留**最新一次任务**的快照；每次任务结束时整体重写，不累积历史。
> **任务以「当前任务的改动全部提交」为结束标志**，因此「结束后」描述的是提交之后的状态。
> 历史变更看 `git log`，未解决的问题进 `docs/note/`。

## 任务

- 目标：开发期把配置写到仓库内，分发产物仍用全局目录
- 分支：`main`
- 时间：2026-11-27 19:58 → 20:12

## 开始前

- HEAD：`eb0afcc docs: 增加提交原子拆分约定`
- 工作区：干净，无未提交改动
- 测试：`uv run pytest -q` → 43 passed

## 变更说明

| 提交 / 文件 | 变更 |
|---|---|
| `c67efe1 chore: 约定本地运行期目录与 .env` | `.gitignore` 忽略 `.var/` 与 `.env`；新增 `.env.example`；本地 `.env` 写入 `MCASSET_HOME=E:/CSP/mcasset/.var/mcasset` |
| `docs: 说明开发期配置目录` | `AGENTS.md` 命令表改为 `uv run --env-file .env mcasset ...`，写明 uv 不会自动加载 `.env`；`README.md` 快速开始补同样说明 |
| 同上 | `docs/STATUS.md`：本文件 |

行为契约未变：`config.home()` 仍是 `MCASSET_HOME` 优先、否则 `%APPDATA%/mcasset`，规格 4.1 无需修改。

## 结束后

- HEAD：本文件所在提交，短哈希用 `git log -1 --format=%h -- docs/STATUS.md` 取得
- 工作区：干净，任务改动全部提交
- 测试：`uv run pytest -q` → 43 passed
- 验证：`uv run --env-file .env mcasset cfg "D:/BHTM/game/SCC/.minecraft"` 把 `config.json` / `repo-scan.json` 写进 `.var/mcasset`；`%APPDATA%/mcasset` 未被创建
- 遗留：uv 0.11.12 不支持 `[tool.uv] env-file`，必须显式传 `--env-file`；若嫌麻烦，可后续加 `dev.cmd` / `dev.sh` 包装
