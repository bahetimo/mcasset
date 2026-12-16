# 任务状态

> 只保留**最新一次任务**的快照；每次任务结束时整体重写，不累积历史。
> **任务以「当前任务的改动全部提交」为结束标志**，因此「结束后」描述的是提交之后的状态。
> 历史变更看 `git log`，产品待决策进 `docs/decisions.md`，开发疑惑进 `docs/note/`。

## 任务

- 目标：在本仓库以 `0.2.0` 发布验证 1.0.0 前的发布信任流程——公开仓库的构建来源证明生成、自检与不可变发布
- 判据：`v0.2.0` 触发的 `release.yml` 全绿并通过转正前自检；转正后附件可通过 `gh attestation verify` 验证；仓库仍为不可变发布启用状态
- 方式：升版本号并收口后打 annotated tag 推送，由发布流水线执行，结果另行记录；不改产品代码
- 分支：`main`
- 时间：2026-12-16

## 开始前

- HEAD：`e739407`（已推送 `origin/main`，CI success）；工作区干净；分支 `main`
- 现状：仓库已转 public，`immutable-releases` 读回 `enabled: true`；版本号 `0.1.1`；发布信任加固提交已推送
- 环境：Windows 11 / Python 3.10.20；推送门禁与全量测试 891 passed, 6 skipped

## 变更说明

| 提交 | 变更 |
|---|---|
| `8b9e676` | 版本号从 `0.1.1` 升到 `0.2.0`：`pyproject.toml`、`src/mcasset/__init__.py`、`uv.lock` |
| 本文件 | 整体重写 |

## 结束后

- HEAD：`8b9e676`（本文件提交的父提交）
- 工作区：干净；分支 `main`（版本提交尚未推送，随后由发布流程推送 `main` 与 `v0.2.0` tag）
- 测试：`ruff`、格式与 `pytest -m gate` 通过；`pytest -q` → 891 passed, 6 skipped
- 核对：
  - 版本号三处同步为 `0.2.0`，`kit.version_mismatch` 通过
  - 发布流水线的 T3 验证待 `v0.2.0` tag 推送后由 GitHub Actions 执行，结果记录在 `docs/spec/release-trust.md` 的 T3 / T4

## 与规格/计划的偏差

- **版本号不能用 `0.2.0-pre`**：`check/package.py` 的版本校验只接受 `X.Y.Z`，wheel 元数据也不接受预发布后缀；经确认改用 `0.2.0`，需要重试时依次升 `0.2.1`、`0.2.2`……
- **流水线不支持 pre-release 类型**：`release.yml` 没有 `--prerelease` 参数，经确认直接按正式 Release 发布。
