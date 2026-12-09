# 任务状态

> 只保留**最新一次任务**的快照；每次任务结束时整体重写，不累积历史。
> **任务以「当前任务的改动全部提交」为结束标志**，因此「结束后」描述的是提交之后的状态。
> 历史变更看 `git log`，产品待决策进 `docs/decisions.md`，开发疑惑进 `docs/note/`。

## 任务

- 目标：落地构建分发的前置 P1（`mcasset --version`）与 P2（非控制台输出编码、离线边界与 Python 前提），并补交上一轮的 S-10 note
- 判据：`--version` 输出与 `pyproject.toml` 一致并退出 0；管道与重定向的输出为 UTF-8 且中文可解码；契约、验收与代码一致；commit / push 门禁通过
- 方式：先提交 S-10，再分别提交 P1 与 P2；契约先行，验收加 AC-43、AC-44 与 NFR-10
- 分支：`main`
- 时间：2026-12-09

## 开始前

- HEAD：`9695eaa`（`main`）
- 工作区：干净；八条命令可用；S-10 note 已写入但未提交
- 现状：`--version` 缺失，而 `check/test_version.py` 的模块说明已预设它存在；`console.py` 直接 `print`，非控制台输出按 locale 编码
- 测试：以 `main` 的 208 条 gate 用例、615 passed / 5 skipped 全量用例为基线

## 变更说明

| 提交 | 变更 |
|---|---|
| `f7394c9` | 新增 S-10 note，记录构建分发的实测事实、已定事项与 P1–P8 前置清单 |
| `7ea3b93` | 顶层 `--version`；契约落 `docs/contract/README.md` 的「通用约定」，验收加 AC-43；包根 `__version__` 列入基础层白名单 |
| `58a494e` | 非控制台 stdout/stderr 固定 UTF-8；编码口径、NFR-10、AC-44、NFR-02 与 A-04 同步 |
| 本文件 | 收口任务状态与「结束后」HEAD |

## 结束后

- HEAD：`58a494e`（本文件提交的父提交）
- 工作区：干净，任务改动全部提交；`uv.lock` 已恢复，未进入版本
- 测试：`pytest -q` → 620 passed, 5 skipped；`pytest -m gate -q` → 208 passed
- 核对：
  - `check/gate.py commit` 通过：lint、格式、语义检查
  - `check/gate.py push` 通过：再加 mypy、vulture、全量测试、STATUS 收口与逐提交 import
  - `uv run python -m mcasset --version` → `mcasset 0.1.0`，退出 0
  - `-X utf8=0` 下 `--help` 重定向后用 UTF-8 解码成功，`status` 的 stderr 同样可解码
  - 未升版本号：不是发布节点
- 说明：P1/P2 对应 S-10 的前置清单；P3–P8 未开始，P3 的 cwd 语义仍待拍板

## 与规格/计划的偏差

- P1 触发了结构检查：`cli/parser.py` 导入包根 `__version__` 被依赖方向判为非法，遂把 `__version__` 列入基础层白名单并在 `AGENTS.md` 说明，未改分层规则本身。
- P2 比 note 草案多出一条 NFR-10：编码是独立的外部可观察行为，只写 AC 不写判据会让「验收的唯一来源」缺一条。
- `--version` 按约定不新增 `contract/commands/version.md`，落在「通用约定」。
