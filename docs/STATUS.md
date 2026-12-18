# 任务状态

> 只保留**最新一次任务**的快照；每次任务结束时整体重写，不累积历史。
> **任务以「当前任务的改动全部提交」为结束标志**，因此「结束后」描述的是提交之后的状态。
> 历史变更看 `git log`，产品待决策进 `docs/decisions.md`，开发疑惑进 `docs/note/`。

## 任务

- 目标：完成 macOS wheel 渠道适配（路径大小写规则、默认配置目录、文档说明、测试与 CI），并登记 S-16 的 macOS 独立可执行构建分析；本轮不构建 macOS 独立可执行
- 判据：按 `docs/spec/archive/macos-wheel.md` 完成实现；AC-61 通过并登记台账；文档与测试门禁通过
- 方式：先登记 S-16 并单独提交实现规格，再回写契约与决策、分层实现与测试、补 CI 与说明，最后归档规格
- 分支：`main`
- 时间：2026-12-18

## 开始前

- HEAD：`3e2a631`（工作区干净；分支 `main`）
- 现状：路径比较在 POSIX 上不折叠大小写；配置目录非 Windows 统一退到 `~/mcasset`；CI 矩阵只有 ubuntu/windows；无 macOS 说明与 macOS 独立可执行分析
- 环境：Windows 11 / Python 3.10.20

## 变更说明

| 提交 | 变更 |
|---|---|
| `24041c1` | 登记 S-16，记录 macOS 独立可执行构建的可行性、缺口与取舍 |
| `97d5162` | 单独提交 `docs/spec/macos-wheel.md` 实现规格（待实现） |
| `343dd40` | 回写兼容性、数据模型、架构与验收 NFR-08，登记 D-70 至 D-72 |
| `486f38c` | `paths` 新增 `CASE_INSENSITIVE` 并折叠大小写，`same_repo` 改用 `match_key`，补探针夹具与单元测试 |
| `ee3bacd` | 导出路径保护与菜单重叠判定按平台折叠大小写，补对应测试 |
| `6828cfd` | macOS 默认配置目录改用 `~/Library/Application Support/mcasset`，补平台测试 |
| `3da5218` | CI 矩阵加入 `macos-latest` |
| `d3d2ae2` | 新增大小写不敏感路径的验收用例 |
| `bb09360` | 新增 AC-61 并在验收台账登记通过 |
| `1e84f48` | 补大小写折叠后输出保留原串的用例 |
| `2a8207d` | README、Release 说明与 AGENTS 补充 macOS wheel 安装与平台说明 |
| `5c6b68c` | 规格改为已实现并移入 `docs/spec/archive/macos-wheel.md` |
| 本文件 | 整体重写 |

## 结束后

- HEAD：`5c6b68c`（本文件提交的父提交）
- 工作区：干净；分支 `main`
- 测试：`ruff`、格式、`pytest -m gate`、`mypy`、`vulture` 通过；`uv run pytest -q` → 948 passed, 6 skipped
- 核对：
  - `paths.CASE_INSENSITIVE` 在 Windows 与 macOS 为真，`match_key` 折叠大小写；`src/` 下除 Windows 控制台的 `cli/pause.py` 外不再直接用 `os.path.normcase`
  - macOS 默认配置目录为 `~/Library/Application Support/mcasset`，`MCASSET_HOME` 覆盖优先，Windows 与其它平台行为不变
  - AC-61 通过并登记台账；`docs/contract/`、`docs/decisions.md`、`docs/architecture.md`、README、Release 说明与 AGENTS 已同步
  - S-16 保持 Active，记录 macOS 独立可执行的分析与将来工作项；打包与发布 workflow 未改动
  - 规格已归档；跨平台（Linux / macOS）执行与 `macos-latest` 矩阵结果待推送后由 CI 确认，列为归档说明中的未勾项

## 与规格/计划的偏差

- 规格第 8 节把「新增验收用例与台账登记」列在同一提交，实际拆成用例提交 `d3d2ae2` 与台账提交 `bb09360`，以便台账的复核提交指向用例提交。
- 规格外额外补了一条 `1e84f48`（路径键折叠后输出保留目标 / 状态原串的用例）。
- 其余按规格执行。
