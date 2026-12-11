# 任务状态

> 只保留**最新一次任务**的快照；每次任务结束时整体重写，不累积历史。
> **任务以「当前任务的改动全部提交」为结束标志**，因此「结束后」描述的是提交之后的状态。
> 历史变更看 `git log`，产品待决策进 `docs/decisions.md`，开发疑惑进 `docs/note/`。

## 任务

- 目标：落地 S-10 的 P8——独立可执行文件构建：Windows x64 单文件、Python 3.10 构建、exe 不参与字节复现、独占控制台时退出前等回车，配套 `gate.py package` 门禁、`exe.yml` 每周构建、版本资源与图标
- 判据：规格 `docs/spec/archive/standalone-exe.md` 的「完成判据」；commit / push 门禁通过
- 方式：先把方案冻结成规格，再落等待回车与打包门禁，最后接构建流程、图标与文档回写；规格随收口归档
- 分支：`main`
- 时间：2026-12-11

## 开始前

- HEAD：`e278390`（`main`），note S-10 已记录 P8 的三次构建实测、控制台归属实测与三条已定取舍
- 工作区：干净；`dist/` 已在 `.gitignore`；`res/` 里有一组未跟踪的候选图标
- 现状：`check/gate.py` 只有 commit / push / ci / release / commit-msg，没有任何「这个提交能不能打包」的判据；`pyproject.toml` 没有 build 依赖组，PyInstaller 不在 `uv.lock`
- 测试：以 `main` 的 699 passed / 5 skipped、259 条 gate 用例为基线
- 实测前提：同机同工具链连续三次 onefile 构建字节都不同；`CREATE_NEW_CONSOLE` 下控制台只有两个本程序进程

## 变更说明

| 提交 | 变更 |
|---|---|
| `dce8094` | 新增 `cli/pause.py` 与 `cli.entry()`：控制台里每个进程都是本程序才等回车，`SystemExit` 由入口取成返回码；11 条等待用例；契约「通用约定」、AC-51、D-39 |
| `ebbd9bd` | `[dependency-groups] build` 加 `pyinstaller==6.22.3`，`[build-system]` 的 hatchling 钉到 1.33.0，`uv.lock` 以 pypi 源同步（新增 6 个包，无源改写）；D-40 |
| `30ad96a` | 新增 `check/package.py`（构建输入、调用 PyInstaller、四项判据）与 15 条元测试，`gate.py` 加 `package` 阶段；README、AGENTS、architecture、note、D-41 至 D-43 与 Q-02、R-06，规格图标落点改 `res/` |
| `216b300` | 新增 `.github/workflows/exe.yml`：手动、`workflow_call` 与每周一触发，3.10.20 上跑 `gate.py package` 并上传产物 |
| `fbdf21b` | 新增 `res/icon.ico`（16–256 六档，像素风）；`.gitattributes` 标记 `*.ico` 为二进制，architecture 补 `res/` |
| `fe0b89c` | 规格归档并标「已实现」、note 的 P8 写提交哈希、STATUS 整体重写 |
| 本文件 | 只改 STATUS：「开始前」与「结束后」的哈希对齐到当前提交，变更说明补上 `fe0b89c` 与本次修正两行 |

## 结束后

- HEAD：`fe0b89c`（本文件提交的父提交）
- 工作区：干净，任务改动全部提交；`dist/` 是构建产物、不进 git；`uv.lock` 保持 pypi 源
- 测试：`pytest -q` → 725 passed, 5 skipped；`pytest -m gate -q` → 276 passed
- 核对：
  - `check/gate.py commit` 每次提交前通过：lint、格式、语义检查
  - `check/gate.py package` 通过：产物 6.2 MiB、启动中位数 1.112 秒、`FileVersion` 与 `ProductVersion` 读回 `0.1.0`、无涉及本程序的缺失模块警告，并打印 SHA-256
  - 新控制台（`CREATE_NEW_CONSOLE`，等效双击）里 `status` 四秒后仍在运行，说明停在等回车；管道 `--version` 一点零秒返回 `mcasset 0.1.0`
  - `check/gate.py push` 通过：类型、死代码、全量测试、STATUS 收口与逐提交 import
  - 未升版本号：不是发布节点
- 说明：`package` 一次约四十秒，其中构建约二十秒，其余是四条冒烟与三次预热后计时

## 与规格/计划的偏差

- 规格 §8 计划七笔提交，实际八笔：多出的一笔是任务开始前补记 S-10 实测的 `beba5b0`，不属于本任务的实现；其余与计划一致——规格先行（`e278390`），等待回车、依赖、门禁、流程、图标各一笔，STATUS 最后收口。
- 产物名不在 `.spec` 里靠 `name=` 拼：PyInstaller 的 `name=` 只给无后缀主名，改为构建后把 `mcasset.exe` 改名成 `mcasset-<版本>-windows-x64.exe`，`package.rename` 承担这一步。
- 规格 §5 原写图标放 `packaging/`，按用户要求改到 `res/`；图标提交同时把归档规格的落点改齐。
- 图标 16 档由 32 档最近邻降采样：按 512 稿缩放会在这一档糊成一团，最近邻保住轮廓；其余五档沿用原始帧。
- `--log-level WARN` 没压住 PyInstaller 启动时那几行 `INFO`，属于上游行为，不影响判据，未处理。
- 归档时未勾两项：`exe.yml` 的 GitHub 手动触发要等推送到远端才能跑，STATUS 收口在归档后随任务收尾完成。
