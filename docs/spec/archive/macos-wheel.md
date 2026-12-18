# macOS wheel 渠道适配 实现规格（NFR-08）

- 轮次：2026-12-18
- 状态：已实现
- 归档说明：2026-12-18 实现并归档；按写作时点理解，现行规则以 [`contract/compatibility.md`](../../contract/compatibility.md) 与 `docs/acceptance.md` 为准，实现以 `src/mcasset/paths.py`、`src/mcasset/settings.py` 与 CI 配置为准。未勾项：T11 与跨平台矩阵验证（Linux / macOS）需推送后由 CI `macos-latest` 矩阵确认，本地只验证了 Windows。
- 上位契约：[`contract/compatibility.md`](../../contract/compatibility.md) 的「兼容性」「路径包含」；[`contract/data-model.md`](../../contract/data-model.md) 的「全局配置」；[`contract/commands/diff.md`](../../contract/commands/diff.md) 的「比较范围与文件集合」；[`contract/commands/export.md`](../../contract/commands/export.md) 的「输出文件判定」；[`contract/commands/menu.md`](../../contract/commands/menu.md) 的「风险目录检查」；[`acceptance.md`](../../acceptance.md) 的 NFR-08、NFR-09 与 AC-11、AC-20
- 定位：把「macOS 只按现有 wheel 渠道支持」细化到可实现的路径大小写规则、配置目录、文档说明、测试与 CI。本轮不做 macOS 独立可执行（可行性分析见 S-16），不改命令参数、输出格式与 wheel 内容。

## 1. 范围

做：

- 平台路径大小写规则扩展到 macOS 默认的大小写不敏感文件系统：统一比较原语，并用于仓库重叠、状态仓库比对、导出输出保护、链接包含、工作区比较与范围推断。
- macOS 的默认配置目录。
- README 与 Release 正文的 macOS 安装、运行说明（wheel、Python 3.10+、不提供独立可执行、`dev.sh` 用法）。
- 契约、决策、验收、架构、AGENTS 的回写。
- 测试：现有大小写不敏感用例按文件系统探测决定运行或跳过；新增导出重合、菜单重叠、仓库比对、链接包含的大小写变体用例；macOS 行为用例。
- CI 矩阵加入 `macos-latest`。

不做：

- 不构建 macOS 独立可执行，不签名、不公证；不改 `check/package.py`、`check/gate.py::package_stage`、`.github/workflows/exe.yml`、`.github/workflows/release.yml` 的附件集合（本轮不做，可行性分析见 [`S-16`](../../note/Active/macos-standalone-exe.md)）。
- 不改 Linux 的大小写行为：Linux 继续按本文的判定为区分大小写。
- 不忽略 exFAT / SMB 卷上的 `._*` 与 `.DS_Store`；不做 Unicode 归一化；不为 macOS 的 `PATH_MAX`（1024）做额外的超长路径处理；这些记入「非目标与遗留」。
- 不引入第三方依赖，不改变 wheel 内容、命令参数、输出文案与退出码；不改 `dev.sh` 行为。

## 2. 数据来源与分层

| 数据 | 来源 | 说明 |
|---|---|---|
| 平台大小写规则 | `src/mcasset/paths.py` 新增公开常量 `CASE_INSENSITIVE` | 只用 `os.name` 与 `sys.platform` 判定，不访问磁盘 |
| 路径匹配键 | `src/mcasset/paths.py::match_key` | 正斜杠归一 + 可选的 `.lower()`；跨路径的「是否同一文件」统一走它 |
| 测试用文件系统探测 | 临时目录写入探针文件后检查大小写变体是否存在 | 只用于测试跳过与 macOS 行为用例，不进生产代码 |
| 配置目录 | 环境变量 `MCASSET_HOME` → 平台默认 | 见「本轮决策」与 4.2 |
| macOS 验证环境 | macOS 主机与 CI `macos-latest` runner | Python 3.10 / 3.13；wheel 是 `py3-none-any` |

分层：

- 基础层 `paths` 提供唯一的路径大小写折叠与比较原语，上层不再直接写 `os.path.normcase`（`cli/pause.py` 的控制台进程比较只服务 Windows 冻结程序，保持原样）。
- 其余模块继续通过 `settings.home()` 取全局目录，不各自拼默认路径。
- 文档与 CI 只陈述与验证行为，不复制规则。

## 3. 本轮决策

| 编号 | 决策 | 理由 |
|---|---|---|
| 1 | `paths.CASE_INSENSITIVE` 在 `os.name == "nt"` 或 `sys.platform == "darwin"` 时为真；`match_key` 先统一正斜杠与反斜杠，再在常量为真时 `lower()` | 与现有 Windows 行为同构、实现简单；`manifest/build.py::build` 的清单去重已经无条件忽略大小写，manifest 不含仅大小写不同的两条路径，折叠与既有产出保证一致。逐卷探测要为工作区、仓库、输出路径分别探测，且对不存在的路径无从探测，先不做 |
| 2 | 所有路径同一性比较改走 `paths.match_key`；替换 `src/mcasset/workspace/judge.py::same_repo` 与 `src/mcasset/app/export_paths.py` 里的 `os.path.normcase` | macOS 的漏网点正是这些直接调用 `normcase` 的位置；规则集中一处，后续平台变化不改散落分支 |
| 3 | macOS 默认配置目录改为 `~/Library/Application Support/mcasset`；Windows 保持 `%APPDATA%/mcasset`，其它非 Windows 保持 `~/mcasset` | 遵循 macOS 应用数据目录惯例；`MCASSET_HOME` 覆盖优先级与现有配置读写不变 |
| 4 | macOS 只走 wheel：README 与 `.github/release-notes.md` 写明需要 Python 3.10+、给出安装方式（虚拟环境或 `uv`，避开 Homebrew Python 的 PEP 668 限制），并明确不提供 macOS 独立可执行 | 本轮不做独立可执行，见 S-16 的分析；wheel 平台无关，不需要新的发布附件 |
| 5 | CI 矩阵加 `macos-latest`，形成三平台 × 3.10/3.13；发布 workflow 保持 Windows-only | macOS 的大小写不敏感、符号链接与系统卷路径映射无法由 Windows 或 Linux 覆盖；发布编排改动属于 S-16 的将来工作项，不在本轮引入 |
| 6 | 文件系统相关用例用探针判定而不是 `sys.platform` 硬编码；纯判定函数用替身覆盖 | macOS 可挂载大小写敏感卷，平台名不等于卷行为；纯函数用替身测试可在所有平台稳定执行 |

其中 1、3、4、5 影响契约、决策与文档，回写清单见第 5 节；2、6 是实现取舍，只留本文件。

## 4. 行为规格

### 4.1 平台路径大小写规则

- `paths.CASE_INSENSITIVE` 为真当且仅当 Windows 或 macOS；Linux 为假。
- `paths.match_key(path)`：统一为正斜杠；常量为真时折叠为小写（与 `manifest` 去重的 `lower()` 口径一致）；常量为假时保留原大小写。比较键只用于判定同一文件，调用方输出原串。
- 受影响行为（macOS 默认卷上全部按大小写不敏感匹配）：

| 位置 | 行为 |
|---|---|
| `src/mcasset/workspace/compare.py::compare` | 磁盘路径与目标 / 状态按匹配键对齐；输出使用目标 / 状态中的原串 |
| `src/mcasset/workspace/ranges.py::infer_subpackages` 与 `scan_disk` | 子包、顶层文件推断与磁盘扫描去重按匹配键处理，保留原串输出 |
| `src/mcasset/workspace/judge.py::same_repo` | 状态记录 `repo` 与当前配置仅大小写不同 → `INCREMENTAL`，不误报换仓库 |
| `src/mcasset/pathsafety.py::Guard` | 工作区内目标仅大小写变化仍判界内；链接实际指向外部仍按逃逸拒绝 |
| `src/mcasset/app/export_paths.py::check_output`、`check_output_overlap`、`check_output_not_in_state` 与仓库内判定 | 输出路径与目标条目、状态记录、清单缓存、仓库目录仅大小写不同时按重合 / 仓库内处理 |
| `src/mcasset/cli/menu_spec.py::overlap_text` 与 `inside` | 工作区与仓库仅大小写不同时提示重叠 / 拒绝继续 |

- 路径大小写规则不改变 `--only` / `--exclude` 的匹配口径（仍按契约做前缀字符串匹配）。

### 4.2 配置目录

`src/mcasset/settings.py::home` 的解析顺序：

1. `MCASSET_HOME` 非空 → 规范化后返回（所有平台相同）。
2. Windows → `%APPDATA%/mcasset`；`APPDATA` 缺失时退回 `~/mcasset`。
3. macOS → `~/Library/Application Support/mcasset`。
4. 其它平台 → `~/mcasset`。

`config.json`、`repo-scan.json` 与清单缓存继续落在 `settings.home()` 下，文件名与格式不变。

### 4.3 文档说明

- **README「快速开始」的安装**： macOS 归入「有 Python 3.10+」分支，给出可复制的命令，说明系统自带的 `python3` 可能不存在或低于 3.10，建议用 `python3 -m venv` 或 `uv` 安装，避免 Homebrew Python 的 externally-managed-environment 报错；明确 macOS 没有可直接下载的独立可执行，需先装 Python。
- **README 的运行与技术约束**：配置目录默认值按平台说明；平台行写明支持 Windows 与 macOS（wheel）；CI 矩阵说明改为三平台。
- **README 的「开发环境」**：macOS 使用 `./dev.sh`，`.githooks` 与 `dev.sh` 已有执行位。
- **`.github/release-notes.md`**：安装段与「已知限制」写明 macOS 用 wheel、需要 Python 3.10+、独立可执行只提供 Windows x64。
- **`AGENTS.md`**：CI 矩阵与「平台/环境敏感行为」补 macOS 大小写不敏感。

### 4.4 CI

- `.github/workflows/ci.yml` 的矩阵变为 `os: [ubuntu-latest, windows-latest, macos-latest]` × `python: ["3.10", "3.13"]`，继续跑同一条 `check/gate.py ci`。
- `.github/workflows/exe.yml` 与 `.github/workflows/release.yml` 不增加 macOS 构建或附件；发布编排保持 Windows-only（D-44）。
- macOS runner 上 `check/gate.py` 的 lint、格式、测试、类型、死代码与逐提交 import 必须全绿；发布门禁不在 CI 里跑。

## 5. 需要回写的权威文档

| 文档 | 回写内容 |
|---|---|
| `docs/contract/compatibility.md` 的「兼容性」 | 操作系统支持 Windows 与 macOS（wheel 渠道，需 Python 3.10+）；大小写规则扩到 Windows 与 macOS 默认大小写不敏感文件系统；长路径仅承诺 Windows 260 字符，macOS 不额外承诺 |
| `docs/contract/data-model.md` 的「全局配置」 | `MCASSET_HOME` 默认值分平台说明（Windows `%APPDATA%/mcasset`、macOS `~/Library/Application Support/mcasset`、其它 `~/mcasset`） |
| `docs/acceptance.md` 的「非功能判据」「验收标准」「追溯矩阵」 | NFR-08 的可移植表述纳入 macOS；新增一条大小写不敏感文件系统匹配的验收项（编号登记时分配），判据在 macOS 默认卷上执行；追溯矩阵同步 |
| `docs/acceptance-ledger.md` | 实现完成后登记新验收项与受影响条目的证据、环境 |
| `docs/decisions.md` | 新增决策：macOS 以 wheel 渠道支持、按不区分大小写处理路径；本轮不做独立可执行的说明引用 S-16 的分析 |
| `docs/architecture.md` | 配置文件落点的默认目录说明 |
| `README.md`、`.github/release-notes.md`、`AGENTS.md` | 见 4.3 |

注：[`diff.md`](../../contract/commands/diff.md) 与 [`export.md`](../../contract/commands/export.md)、[`menu.md`](../../contract/commands/menu.md) 已写「按平台大小写规则」，本轮不需要改条文，只补实现与测试。

## 6. 实现落点

| 文件 | 改动 |
|---|---|
| `src/mcasset/paths.py` | 新增公开常量 `CASE_INSENSITIVE`；`match_key` 按其折叠；`paths_real_key` 随 `match_key` 生效 |
| `src/mcasset/workspace/judge.py` | `same_repo` 改用 `paths.match_key` |
| `src/mcasset/app/export_paths.py` | 四处 `os.path.normcase` 比较改用 `paths.match_key`；仓库内判定保持正斜杠路径与分隔符一致 |
| `src/mcasset/settings.py` | `home()` 按平台返回默认目录 |
| `tests/conftest.py` | 提供文件系统大小写探针夹具（仅供测试使用） |
| `tests/test_paths.py` | 覆盖 `match_key` 折叠开关、分隔符归一与真实文件系统探测 |
| `tests/test_workspace.py`、`tests/test_workspace_compare.py` | 现有大小写不敏感用例改按探针运行；补工作区目录改名大小写后的 compare / ranges 行为 |
| `tests/test_export.py` | 补 `check_output` / `check_output_overlap` / `check_output_not_in_state` / 仓库内判定的大小写变体用例 |
| `tests/test_cli_menu.py` | 补 `overlap_text` 与 `inside` 的大小写变体用例 |
| `tests/test_pathsafety.py` | 补 `Guard` 对工作区内大小写变体与外部链接的判定用例 |
| `tests/test_settings.py` | 补 macOS 默认目录、`MCASSET_HOME` 覆盖与 Windows 回退分支 |
| `tests/acceptance/test_diff_acceptance.py` 或相邻验收用例 | 大小写不敏感卷上的端到端用例：检出后改目录大小写，`diff` 与复查检出无差异 |
| `.github/workflows/ci.yml` | 矩阵加入 `macos-latest` |
| 文档 | 第 5 节列出的文件 |

不在实现中修改：`check/package.py`、`check/gate.py`、`.github/workflows/exe.yml`、`.github/workflows/release.yml`、`src/mcasset/cli/pause.py`、`dev.sh`。

## 7. 测试清单

| 编号 | 用例 | 对应 |
|---|---|---|
| T1 | `paths.match_key` 在 `CASE_INSENSITIVE` 为真时把仅大小写不同的两条路径归为同一键，为假时区分；反斜杠与正斜杠归一不变 | 4.1、NFR-08 |
| T2 | `same_repo` 对仅大小写不同的仓库路径返回真（替身与真实不敏感卷各一条） | 4.1、`tests/test_workspace.py` 既有大小写用例 |
| T3 | 工作区比较：目标 / 状态 / 磁盘仅大小写不同时归为同名，输出使用目标或状态原串 | 4.1、[`diff.md`](../../contract/commands/diff.md) 的「比较范围与文件集合」 |
| T4 | 范围推断与磁盘扫描在大小写不敏感卷上把仅大小写不同的子包 / 顶层文件去重并保留原串 | 4.1 |
| T5 | 导出保护：输出路径用大小写变体命中目标条目、状态记录、清单缓存或仓库内目录时全部拒绝，退出 1，源文件与仓库不变 | 4.1、[`export.md`](../../contract/commands/export.md) 的「输出文件判定」 |
| T6 | 菜单风险检查：工作区与仓库相等 / 工作区在仓库内 / 仓库在工作区内三种仅大小写不同的情形都被识别 | 4.1、`tests/acceptance/test_menu_acceptance.py` 现有重叠用例的扩展 |
| T7 | `Guard`：工作区内目标仅大小写变化判界内；指向外部的目录 / 文件链接仍判逃逸 | 4.1、[`compatibility.md`](../../contract/compatibility.md) 的「路径包含」 |
| T8 | `settings.home()` 在 macOS 默认返回 `~/Library/Application Support/mcasset`，`MCASSET_HOME` 覆盖优先，Windows `APPDATA` 缺失退回 `~/mcasset` | 4.2、[`data-model.md`](../../contract/data-model.md) 的「全局配置」 |
| T9 | 端到端：在不区分大小写的卷上检出后把 `assets/minecraft/textures` 改为 `Textures`，`diff` 报零差异，再次 `checkout` 报新增 / 更新 / 移除全 0 且不重写文件；区分大小写的卷跳过 | 4.1、新增验收项 |
| T10 | 新验收项用例落到 `tests/acceptance/` 并登记台账；现有文档、架构与验收门禁全绿 | 4.3、5 |
| T11 | CI 三平台 × 两版本矩阵全绿，macOS 上 `gate.py ci` 包含 lint、格式、全量测试与逐提交 import | 4.4 |

## 8. 提交拆分

1. `docs`: 回写契约（compatibility、data-model）、decisions、acceptance 与架构。
2. `docs`: 单独提交本规格（状态「待实现」）。
3. `fix(paths)`: 路径大小写折叠与调用点统一，含 T1–T4、T7 单元测试。
4. `fix(cli)`: 导出路径保护与菜单重叠的大小写变体，含 T5、T6 测试。
5. `feat(config)`: macOS 默认配置目录，含 T8 测试。
6. `ci`: CI 矩阵加入 macOS。
7. `test`: 新增验收用例与台账登记，含 T9、T10。
8. `docs`: README、release-notes、AGENTS 的 macOS 说明。
9. `docs`: 收口 STATUS（整文件重写）。

## 9. 非目标与遗留

- macOS 独立可执行（arm64 / x64 或 universal2、签名、公证、Gatekeeper 提示）不在本轮，S-16 继续记录其分析与将来工作项。
- exFAT / SMB 等非 APFS 卷上的 `._*`、`.DS_Store` 被 `diff` 视为仅工作区文件、使空目录检查变非空的行为不处理。
- APFS 归一化不敏感与 HFS+ NFD 归一化不做额外处理；资源路径为 ASCII，通常无害。
- macOS 单条路径上限 1024 字符未像 Windows 260 那样做专门处理。
- 发布 workflow 保持 Windows-only；macOS 上的 wheel 冒烟由 CI 的 macOS 矩阵覆盖，不加入 `release.yml` 的发布门禁。
- Homebrew Python 的 PEP 668 限制通过文档中的虚拟环境 / `uv` 指引规避，不提供 Homebrew formula 或安装器。

## 10. 完成判据

- [x] `paths.CASE_INSENSITIVE` 与 `match_key` 生效；除 `src/mcasset/cli/pause.py` 的 Windows 控制台比较外，`src/` 下不再有直接的 `os.path.normcase` 路径比较。
- [x] macOS 默认配置目录为 `~/Library/Application Support/mcasset`，`MCASSET_HOME` 优先级不变，Windows / 其它平台行为不变。
- [x] 契约、决策、验收、架构、README、release-notes、AGENTS 已回写，文档与格式门禁通过。
- [ ] T1–T10 用例落地；在不区分大小写卷（Windows / macOS）与区分大小写卷（Linux）上全部通过。
- [ ] `.github/workflows/ci.yml` 含 `macos-latest`，macOS 上 Python 3.10 与 3.13 两条矩阵通过并留有记录。
- [x] 命令参数、输出文本、退出码、wheel 内容与 `dev.sh` 行为无变化。
- [x] 打包与发布 workflow 未被改动，S-16 仍为 Active。
