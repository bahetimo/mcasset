# 任务状态

> 只保留**最新一次任务**的快照；每次任务结束时整体重写，不累积历史。
> **任务以「当前任务的改动全部提交」为结束标志**，因此「结束后」描述的是提交之后的状态。
> 历史变更看 `git log`，产品待决策进 `docs/decisions.md`，开发疑惑进 `docs/note/`。

## 任务

- 目标：按 `docs/spec/release-trust.md` 处理 Q-03（S-11）——转 public 时同时启用构建来源证明与不可变发布，完成私有期可做的全部准备
- 判据：规格完成判据中私有期可做的条目全部勾选；文档、格式、提交门禁通过；转 public 后的实测留在规格 T3 / T4
- 方式：先落规格与决策/归档，再改发布 workflow，最后补发布说明；不转 public、不发布、不推送
- 分支：`main`
- 时间：2026-12-16

## 开始前

- HEAD：`6bb2aa8`；工作区干净；分支 `main`；仓库仍为 private
- 现状：Q-03 未决，S-11 为 Active，`release.yml` 不生成构建来源证明，仓库未启用不可变发布
- 环境：Windows 11 / Python 3.10.20；全量测试基线 891 passed, 6 skipped

## 变更说明

| 提交 | 变更 |
|---|---|
| `a3f59c4` | 新增发布信任加固实现规格；决议 Q-03（D-63～D-68）；归档 S-11 并补结论；同步 README 与分发形态说明 |
| `398253e` | `release.yml` 的 `publish` job 增加来源证明权限与只在 public 执行的定位、生成、自检步骤 |
| `f7df03b` | 发布说明区分完整性与构建来源，给出验证命令与不可变发布说明 |
| 本文件 | 整体重写 |

## 结束后

- HEAD：`f7df03b`（本文件提交的父提交）
- 工作区：干净；分支 `main`（未推送）
- 测试：`uv run pytest -q` → 891 passed, 6 skipped（含 `check` 的 324 passed, 1 skipped）；三次提交的 `commit` 门禁（ruff、格式、gate 用例）通过
- 核对：
  - `release.yml` 在「回查附件」与「转正」之间增加产物定位、wheel 与 exe 各一次 `actions/attest@v4` 与 `gh attestation verify` 自检，仅 `!github.event.repository.private` 时执行
  - `decisions.md` 的 Q-03 已改为已决议，D-47 与 R-06 已补注，新增 D-63～D-68
  - S-11 已归档为 `docs/note/Archive/2026-12-16-build-provenance.md`，结论写明决议与仍需转公后完成的实测项
  - 发布说明「校验」保留哈希核对，补充两份文件的 `gh attestation verify` 命令与不可变发布说明
  - 仓库设置未改动：不可变发布须在转 public 前或公开后按规格读回启用

## 与规格/计划的偏差

- **公开后验证未执行**：T3（draft 期 attestation 生成、自检与转正后复验）与 T4（不可变发布读回、转正后锁定）需要 public 仓库，当前仓库仍为 private，未执行；规格状态标为「部分实现」，不移入 `archive/`。
- **提交拆分与规格一致**：规格列出的三项提交按顺序落地；本文件的收口提交按仓库约定追加。
