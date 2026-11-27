# 任务状态

> 只保留**最新一次任务**的快照；每次任务结束时整体重写，不累积历史。
> **任务以「当前任务的改动全部提交」为结束标志**，因此「结束后」描述的是提交之后的状态。
> 历史变更看 `git log`，未解决的问题进 `docs/note/`。

## 任务

- 目标：给本地运行加 `dev` 包装脚本，省掉手写 `--env-file`
- 分支：`main`
- 时间：2026-11-27 20:36 → 20:46

## 开始前

- HEAD：`6794f5e docs: 说明开发期配置目录`
- 工作区：干净，无未提交改动
- 测试：`uv run pytest -q` → 43 passed

## 变更说明

| 提交 / 文件 | 变更 |
|---|---|
| `b95c5f0 chore: 新增 dev 包装脚本` | `dev.sh`（100755）/ `dev.cmd`：`cd` 到仓库根后执行 `uv run --env-file .env mcasset "$@"`；缺 `.env` 时两段式报错并以 1 退出 |
| `docs: 用 dev 脚本统一本地运行命令` | `README.md` 快速开始改用 `./dev.sh`（`dev.cmd` 同）；`AGENTS.md` 命令表同步，并说明脚本不进 wheel |
| 同上 | `docs/STATUS.md`：本文件 |

行为契约未变：`mcasset` 本体没有改动，包装脚本只负责注入 `--env-file`。

## 结束后

- HEAD：本文件所在提交，短哈希用 `git log -1 --format=%h -- docs/STATUS.md` 取得
- 工作区：干净，任务改动全部提交
- 测试：`uv run pytest -q` → 43 passed
- 验证：
  - 从 `E:/` 调用 `E:/CSP/mcasset/dev.sh cfg`，仍定位到 `.var/mcasset` 的配置（脚本自行 `cd`）
  - 临时移走 `.env` 后 `./dev.sh cfg` 退出 1，stderr 为两段式提示
  - `cmd //c "dev.cmd cfg"` 正常输出，退出 0
- 遗留：无
