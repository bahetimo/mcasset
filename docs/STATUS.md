# 任务状态

> 只保留**最新一次任务**的快照；每次任务结束时整体重写，不累积历史。
> **任务以「当前任务的改动全部提交」为结束标志**，因此「结束后」描述的是提交之后的状态。
> 历史变更看 `git log`，产品待决策进 `docs/decisions.md`，开发疑惑进 `docs/note/`。

## 任务

- 目标：修首次推 `v0.1.0` 暴露的 tag 判定失败，并把 0.1.0 的 Release 手工补发出去；流水线的端到端验证推迟到 0.1.1
- 判据：修复可复现且不放宽判据；0.1.0 的三个附件可下载、`sha256sum -c` 通过；`gate.py commit` 全绿
- 方式：先取产物、手工走完 draft → 上传 → 回查 → 转正，再改 workflow 并回写规格与 S-10；不再推 tag
- 分支：`main`
- 时间：2026-12-12

## 开始前

- HEAD：`9d04f45`（`main`，与 `origin/main` 同步），`v0.1.0` tag 已推到远端，没有 Release
- 现状：`v0.1.0` 那次 `release` 运行的 `exe` job 绿色（`workflow_call` 与 artifact 成立），`publish` 倒在 `gate.py release` 的 tag 判定：`tag v0.1.0 是轻量 tag`
- 实况：`v0.1.0` 在远端与本地都是 annotated tag，指向提交 `9d04f45`；问题出在 CI 侧的 ref 状态，不在 tag 本身
- 测试：291 条 gate 用例、740 条全量用例为基线

## 变更说明

| 提交 | 变更 |
|---|---|
| `a6927be` | `release.yml` 在 `checkout` 之后补 `git fetch --tags --force`；规格 §4.2 的第 2 步与 S-10 的已知事实同步记录这个坑 |
| 本文件 | 只改 STATUS：五节整体重写，「结束后」填本次任务的终点提交 |

外部动作（不是提交）：`v0.1.0` 的 Release 已 published，三个附件为 wheel 117,088 字节、exe 6,453,145 字节、`SHA256SUMS` 193 字节；带 token 下载后 `sha256sum -c` 两项 OK。

## 结束后

- HEAD：`a6927be`（本文件提交的父提交）
- 工作区：干净；`dist/` 是构建产物与清单，不进 git
- 测试：`pytest -q` → 740 passed, 6 skipped；`pytest -m gate -q` → 291 passed, 1 skipped
- 核对：
  - 本地复现：把 `refs/tags/v0.1.0` 指到提交后 `git cat-file -t` 返回 `commit`、`%(contents)` 退化成提交信息；执行 `git fetch --tags --force` 后恢复为 `tag`
  - 0.1.0 的 wheel 在 `9d04f45` 上重建，SHA-256 与发布门禁当时打印的 `a88634ef…` 一致
  - 0.1.0 的 exe 由 `gate.py package` 在本机构建并判定：6.2 MiB、启动中位数 0.907 秒、资源版本 `0.1.0`
  - `gate.py commit` 通过
- 未做：
  - `a6927be` 与本次 STATUS 提交**未推送**——本会话读不到 `~/.ssh/`，推送由用户手动完成
  - 0.1.1 的流水线验证按用户要求暂缓；规格停在「部分实现」，不归档

## 与规格/计划的偏差

- 规格 §10 的「私有仓库上 v0.1.0 跑通」改成手工补发：流水线验证由 0.1.1 接替，0.1.0 的附件取自同一提交（wheel 本地构建、哈希与门禁一致；exe 本地由 `gate.py package` 构建并判定），Release 正文末尾注明了这一点。
- CI artifact 下载连续两次被网络重置，于是改为本地构建 exe；exe 本就不参与字节复现，换机器换构建都不影响判据。
- 手工建 draft 时命令被执行了两次，产生两个重复 draft，删掉其中一个（`479259415`）后继续，最终只有一个 published Release。
- 本任务的改动排在 `9d04f45` 之后，`v0.1.0` tag 仍指向 `9d04f45`；这符合「tag 指向已收口提交」的约束，修复本身不需要移动 tag。
