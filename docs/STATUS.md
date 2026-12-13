# 任务状态

> 只保留**最新一次任务**的快照；每次任务结束时整体重写，不累积历史。
> **任务以「当前任务的改动全部提交」为结束标志**，因此「结束后」描述的是提交之后的状态。
> 历史变更看 `git log`，产品待决策进 `docs/decisions.md`，开发疑惑进 `docs/note/`。

## 任务

- 目标：收尾 S-10 的 P7——实测 AC-42（链接包含）与 AC-51（独立可执行文件退出等待），回填验收台账，并更新 S-10
- 判据：`acceptance.execute()` 全绿；台账 51 行结论全部为「通过」或「近似」；`gate.py commit` / `push` 通过
- 方式：AC-42 用合成仓库与 junction 手工跑三组场景；AC-51 用 `gate.py package` 产出的独立可执行文件在新建控制台、cmd 与管道下手工验证；不改 `src/`
- 分支：`main`
- 时间：2026-12-13

## 开始前

- HEAD：`5e62fb9`；工作区干净
- 台账：auto 34 条全部「通过」；real 17 条中 14 通过、1 近似（AC-17）、2 未验证（AC-42、AC-51）；`acceptance.shape()` 为 0 条违规
- 环境：Windows 11 / Python 3.10.20；junction 用例 `tests/test_cli_path_safety.py` 8 passed，无 skip；PyInstaller 6.22.3 可用
- 产物：`dist/` 里只有旧的 `mcasset-0.1.0-windows-x64.exe`，需要重建 `0.1.1`

## 变更说明

| 提交 | 变更 |
|---|---|
| `543dcda` | 台账 AC-42、AC-51 转「通过」，补方法、实测、仅本地三段与复核提交 |
| `539ddc9` | S-10 的 P7 标记完成；补两条实测事实，移除已解决的真控制台中文显示待验证项，结论改为只剩 1.0.0 决策 |
| 本文件 | 整体重写 |

## 结束后

- HEAD：`539ddc9`（本文件提交的父提交）
- 工作区：干净
- 测试：`pytest -q` → 807 passed, 6 skipped；`pytest -m gate -q` → 309 passed, 1 skipped
- 核对：
  - `gate.py push` 通过；`acceptance.execute()` 的 34 条 auto 全部通过，无「未验证」或「不通过」挡住发布
  - 台账 51 行：real 17 条中 16 通过、1 近似（AC-17 未真断网）；auto 34 条全部通过
  - AC-42：三组 junction 场景均符合判据，检出 8、清理 11，外部文件与外部 state 未被改写
  - AC-51：独立可执行文件在新建控制台显示等待提示、回车后退出码 1；cmd 中不阻塞、退出码 1；管道下 `--version` 立即输出、退出 0
  - `gate.py package` 通过：`mcasset-0.1.1-windows-x64.exe` 6.2 MiB，启动中位数 0.782 秒，SHA-256 `8a2d7358…`
  - `src/` 无改动；版本号未动（`0.1.1`）；未打 tag，未执行 `gate.py release`

## 与规格/计划的偏差

- **AC-42 用合成仓库**：判据只依赖 junction 与外部目录，不依赖真实游戏仓库；与 AC-19 的既有做法一致。台账已把「合成仓库」写进方法。
- **AC-51 的新建控制台用一次性本地探针读屏并注入回车**：探针放在 `ignore/`，不入库；这是本次实测的驱动方式，不是新增的 real 用例脚本，仍符合 D-52「不把 real 条目写成长期脚本」的口径。
- **S-10 保持 Active**：P7 已完成，但 1.0.0 的版本号与发布时点尚未决定；按推荐方案不现在归档。
- **AC-17 保留「近似」**：未做真断网，按 D-51 在 release 放行，台账已写明近似点。
- **未执行 `gate.py release`**：HEAD 上没有 `v<版本>` annotated tag，release 会按判据拒绝；打 tag 与 1.0.0 发布留到下一轮。
