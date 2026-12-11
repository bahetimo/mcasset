# 独立可执行文件构建 实现规格（S-10 的 P8）

- 轮次：2026-12-11
- 状态：已实现
- 归档说明：2026-12-11 实现并归档；按写作时点理解，等待回车的现行规则以 [`contract/README.md`](../../contract/README.md) 的「通用约定」为准，构建与判据以 `check/package.py`、`check/gate.py` 为准。未勾项：T14 的 GitHub 手动触发要等 workflow 推到远端才能跑，STATUS 收口在归档后随任务收尾完成。
- 上位契约：[`contract/README.md`](../../contract/README.md) 的「通用约定」；[`contract/commands/menu.md`](../../contract/commands/menu.md) 的「入口」与「输出与退出码」；[`acceptance.md`](../../acceptance.md) 的 AC-47，以及新增的退出等待验收（编号在回写时分配）；[`note/Active/distribution-form.md`](../../note/Active/distribution-form.md) 的「P8 的实现约束（已验证的坑）」
- 定位：把 S-10 的 P8 细化成可执行、可自检的构建与验证步骤，并冻结三处已拍板的取舍：Windows x64 单平台 onefile、exe 不参与字节复现、独占控制台时退出等回车。不替代契约：等待回车的规则以「通用约定」为准，这里只写落点与判据。

## 1. 范围

做：

- 打包判定模块：唯一构建入口、构建输入文本生成、产物纯判定
- 打包判定自检：每条判定的失败样本，不跑 PyInstaller
- `check/gate.py` 新增 `package` 阶段；不并入 `push`，也不并入 `release`
- 等待模块与冻结入口：独立可执行文件独占控制台时等待回车
- `.github/workflows/exe.yml`：每周、手动、可被 `workflow_call` 三种触发
- 固定构建工具链：`[dependency-groups] build` 与 `[build-system]` 的版本
- 回写契约、验收、决策、note、README、architecture、AGENTS

不做：

- 不签名、不做公证、不做 build provenance、不生成 `SHA256SUMS`（P5）
- 不建 GitHub Release、不上传附件（P5）
- 不做 Linux / macOS 独立可执行、不做 onedir、不做安装包
- 不承诺字节可复现，不把 exe 纳入两次构建比哈希
- 不改 wheel 渠道、不改版本号、不改八条命令与菜单的行为

## 2. 数据来源与分层

| 数据 | 来源 | 说明 |
|---|---|---|
| 版本 | `check/kit.py` 的 `declared_version` 与 `version_mismatch` | 正则读 `pyproject.toml`；3.10 没有 `tomllib`，不引第三方 TOML 解析 |
| 解释器 | `sys.version_info` | CI 固定 3.10.20；门禁只硬性要求次版本 3.10 |
| PyInstaller | `[dependency-groups] build` → `uv.lock` | 6.22.3；bootloader 在 wheel 内，锁 wheel 即锁 bootloader，不需要 MSVC |
| 冒烟用例 | `check/release.py` 的 `CASES` 与 `smoke_problems` | 与 wheel 渠道同一组命令，只换被测文件 |
| 资源版本 | 构建时写出的 VSVersionInfo 文件 | 读回用 `ctypes` 调 `version.dll`，不加依赖 |
| 体积 | `Path.stat().st_size` | 上限 15 MiB |
| 启动 | `subprocess.run` 与 `time.perf_counter` | 预热一次，取样三次取中位数 |

分层：

- 打包判定模块（路径见「6. 实现落点」）只做三件事：生成构建输入文本（`.spec`、版本资源、入口脚本）、调用 PyInstaller、纯判定。判定函数一律「输入 → `list[str]`」，空列表通过。
- `check/gate.py` 只做编排与打印：平台与解释器前置、清理 `dist/`、调构建、把冒烟结果交给 `release.smoke_problems`、汇总。
- 等待模块只依赖标准库与 `console`；冻结入口（`cli` 层新增的函数）是独立可执行文件的唯一包装，`main()` 保持现有契约（参数错误仍抛 `SystemExit`）。
- `check/` 不导入 `src/mcasset`；打包判定模块与 `gate.py` 同级，通过 `kit` 读版本。

## 3. 本轮决策

| 编号 | 决策 | 理由 |
|---|---|---|
| 1 | exe 用 CPython 3.10，CI 固定 3.10.20；门禁只硬性要求 `(3, 10)`，汇总打印补丁号 | 3.10 的官方维护按发布计划在 2026-10 收尾，补丁不再变，等于天然锁死；换 3.13 要重测体积与启动，收益只有支持期 |
| 2 | exe 不参与「两次构建同哈希」，只打印 SHA-256 | 实测同机同工具链连续三次构建：6,429,616 / 6,430,528 / 6,430,003 字节，三个哈希都不同；PE 头带构建时刻，归档内容也在变 |
| 3 | 版本资源读回校验：`FileVersion` 与 `ProductVersion` 都等于版本，读不到算违规 | `--version` 与文件属性是两条独立来源；生成侧正确不代表真的写进了 exe |
| 4 | 打包入口只有 `gate.py package`；`release` 不新增 `--with-exe` | 两条构建路径就是两次机会不一致；P5 用 `workflow_call` 取产物，不重建 |
| 5 | 独占控制台时退出前等回车；终端、管道、重定向不等 | 双击时窗口随进程消失，错误信息来不及看；`isatty` 区分不了终端与双击 |
| 6 | 控制台归属按「进程列表里全是本程序」判定，不按进程数 | onefile 实测有 bootloader 与应用两个进程，双击场景就是 2 个；按 `== 1` 判定永远不会触发 |
| 7 | 等待只加在冻结入口，不动 `main()` | `--version`、`--help` 与参数错误走 `SystemExit`，绕不过 `main()` 的返回值；入口包装是唯一覆盖全部退出路径的位置 |
| 8 | 图标不参与判据：`res/icon.ico` 存在就传 `icon=`，缺失照常构建 | 图标是外观不是行为，不该让一个资源缺失阻塞构建 |
| 9 | exe 从 `src/` 直接构建，不先装 wheel | `package` 不依赖 `release` 的产物；exe 不需要 dist-info |
| 10 | `exe.yml` 只做每周、手动与 `workflow_call`，不进 push / PR | 同一提交的构建输入不变，每次 push 重建没有新信号；代码层失败已被 `ci.yml` 的 Windows 矩阵覆盖 |

其中形态（单平台 onefile）、不复现、单一入口、工具链固定与等待回车属产品取舍，回写 `docs/decisions.md`；其余是实现取舍，只留在本文件。

## 4. 行为规格

### 4.1 阶段入口

```text
uv sync --group build --locked
uv run --no-sync python check/gate.py package
```

- `uv sync` 用 `--locked`：锁文件与 `pyproject.toml` 不一致时直接失败，不静默改写。
- 索引指向镜像时（`UV_DEFAULT_INDEX` 或配置里的默认索引），锁文件的 `source` 与之不符，`--locked` 会判定过期；用同一个变量覆盖成 `https://pypi.org/simple` 再同步，锁文件本身不改写。
- `uv run` 用 `--no-sync`：普通 `uv run` 会把 `uv.lock` 的包源改写成镜像，工作树当场变脏。
- 非 Windows 执行时报「独立可执行只构建 Windows x64」并退出 1，不静默跳过。
- 解释器不是 3.10 时报告实际版本与期望值，退出 1。
- 当前环境找不到 `PyInstaller` 时报「先运行 uv sync --group build」，退出 1。

### 4.2 执行顺序

| 序 | 步骤 | 失败时 |
|---|---|---|
| 1 | 平台、解释器、`PyInstaller` 前置 | 退出 1 |
| 2 | 版本读取与镜像校验（`kit.declared_version` + `kit.version_mismatch`） | 汇总违规项，退出 1 |
| 3 | 清理 `dist/mcasset-*-windows-x64.exe` | 删除失败退出 1 |
| 4 | 生成构建输入并调用 PyInstaller | 透传退出码 |
| 5 | 四条冒烟，被测文件换成 exe | 汇总违规项，退出 1 |
| 6 | 读回资源版本 | 汇总违规项 |
| 7 | 体积上限 | 汇总违规项 |
| 8 | 启动中位数上限 | 汇总违规项 |
| 9 | 缺失模块警告 | 汇总违规项 |
| 10 | 汇总：文件名、解释器与 PyInstaller 版本、体积、启动中位数、SHA-256 | 退出 0 |

- 第 3 步只清 exe；`release` 的清理模式（`mcasset-*.whl`、`mcasset-*.tar.gz`）保持不变——同一次发布里 `package` 先产 exe，`release` 再清一次就会把它删掉。
- `package` 不检查工作树，不跑 `push()`：它只回答「这个提交能不能打包、包对不对」；代码正确性由 `ci.yml` 与 `release` 负责。
- `.spec`、版本资源、入口脚本、`build/` 全部落在 `tempfile.TemporaryDirectory()`；`dist/` 只留 exe。
- 失败项逐条写 stderr，前缀 `打包门禁未通过：`。

### 4.3 构建输入

**入口脚本**（写进临时目录）：

```python
from mcasset.cli import entry

raise SystemExit(entry())
```

**`.spec`**（写进临时目录，不提交）：

- `Analysis([<入口脚本>], pathex=[<仓库>/src])`，`hiddenimports` 为空。
- `EXE(..., name="mcasset", console=True, version=<版本资源文件>, icon=<图标，或省略该参数>)`。
- 不产 `COLLECT`：只做 onefile。
- 调用参数：`python -m PyInstaller <spec> --distpath dist --workpath <临时目录>/build --noconfirm --log-level WARN`。

**版本资源**：

- `FileVersion` 与 `ProductVersion` 两个字符串字段都写 `<版本>`。
- `filevers` / `prodvers` 按 `.` 切成四段、不足补 0（`0.1.0` → `(0, 1, 0, 0)`）。
- 版本不是 `X.Y.Z` 或含非数字段时记一条违规，不静默生成 `0.0.0.0`。

**产物命名**：`mcasset-<版本>-windows-x64.exe`。

### 4.4 冒烟

- 复用 `release.CASES` 的四条：`--version`、`--help`、无参数非终端、空目录 `status`。
- 运行参数与 wheel 渠道完全一致：`input=b""`、`capture_output=True`、`MCASSET_HOME` 指向临时目录、剔除 `PYTHONUTF8`。
- stdout 是管道，等待逻辑不触发；哪天真触发了，四条用例会挂住，这是有意的信号。
- 断言沿用 `release.smoke_problems`：退出码、关键子串、UTF-8 严格解码、无堆栈泄漏。

### 4.5 产物判据

| 判据 | 规则 | 当前基线 |
|---|---|---|
| 资源版本 | `FileVersion` 与 `ProductVersion` 都等于版本；读不到或不等即违规 | 未设资源时读回为空 |
| 体积 | `<= 15 * 1024 * 1024` 字节 | 6.1 MB |
| 启动 | 预热一次后取样三次，中位数 `<= 3.0` 秒 | 本机 0.884 秒 |
| 缺失模块 | `<work>/mcasset/warn-mcasset.txt` 中任何一行含 `mcasset` 即违规，逐行打印 | 无 |

- 启动计时包含进程创建，被测命令是 `--version`，stdout 与 stderr 丢弃。
- 体积阈值只作兜底：项目零运行期依赖，真正会变的是 PyInstaller 的收集范围（`tkinter`、证书之类），`warn-mcasset.txt` 比体积更早给信号。
- 本机与 CI 的启动数值不可比（runner 通常关实时防护，本机不一定）；阈值只做量级判据，不跨机比较。

### 4.6 退出等待

**触发条件**（全部满足）：

1. `getattr(sys, "frozen", False)` 为真；
2. `os.name == "nt"`；
3. 控制台进程列表里的每个进程，其可执行文件路径都等于 `sys.executable`；
4. `sys.stdin` 与 `sys.stdout` 都是终端。

**动作**：向 stdout 输出一行 `按回车退出……`，读取一行；`EOFError`、`KeyboardInterrupt`、`OSError` 一律吞掉，不改变退出码。

**不触发**：终端里运行（控制台里还有 shell）、`python -m mcasset`、wheel 的 `mcasset` 入口、管道与重定向、非 Windows、没有控制台。

**落点**：`cli.entry()`——先 `try: main()` / `except SystemExit` 取码，再调用等待函数，最后返回码。

- 实测依据：同一 onefile 在终端里运行时控制台有 3 个进程（两个 probe.exe 与 pwsh.exe）；用 `CREATE_NEW_CONSOLE` 模拟双击时只有 2 个进程，且都是 probe.exe。判定前必须先解析进程路径，不能按数量判定。
- 任一进程取不到路径（权限不足等）按「不是本程序独占」处理，不等待；宁可少等一次，也不在脚本里阻塞。
- 提示走 stdout（经 `console.info`），无前缀，与菜单提示的写法一致；文案只用中文与全角省略号。
- 菜单正常退出也经过这里：双击场景退出菜单后仍需回车，规则统一，不做例外。
- `GetConsoleProcessList` 返回 0 或调用失败按「没有控制台」处理。

### 4.7 与 wheel 渠道的一致性

- 两者共用 `--version` 文案、四条冒烟与 `PROG` 常量；`--version` 不读 `importlib.metadata`（frozen 下没有 dist-info）。
- 已知差异只有三处：`sys.argv[0]`、`__file__`、程序所在目录判定。前两者当前无代码依赖（`src/` 下零处 `__file__`），第三者由 D-38 与 AC-47 规定。
- 本规格生效后，`src/mcasset` 内不得新增按 `__file__` 定位资源或数据文件的写法；需要资源时走 `importlib.resources`，或改为构建期注入。

## 5. 需要回写的权威文档

| 文档 | 回写内容 |
|---|---|
| `docs/contract/README.md` | 「通用约定」加一行：独立可执行文件独占控制台时，退出前输出 `按回车退出……` 并等待一行输入；终端、管道与重定向不等待 |
| `docs/acceptance.md` | 新增一条验收（接在现有 AC 末尾，编号回写时分配）：双击式运行（独占控制台）出错后窗口停留并等回车；cmd 中运行同一 exe 不出现提示、不阻塞 |
| `docs/decisions.md` | 新增五条决策（单平台 onefile、不复现、单一入口、工具链固定、等待回车）、一条待决策（图标来源）、一条风险（未签名 exe 被拦截），编号回写时分配 |
| `docs/note/Active/distribution-form.md` | P8 标为已完成并写提交哈希；把实测结论（三次构建三哈希、3.10、等回车、单一入口）写回；删掉 `release --with-exe` 的建议 |
| `AGENTS.md` | 「命令」表加 `uv sync --group build --locked` 与 `uv run --no-sync python check/gate.py package` 两行 |
| `README.md` | 「开发环境」补构建 exe 的两条命令与耗时量级 |
| `docs/architecture.md` | `check/` 说明加 `package` 阶段；目录结构补 `res/`；`cli` 层补等待模块与冻结入口 |
| `docs/STATUS.md` | 任务收口时整体重写 |

## 6. 实现落点

```text
src/mcasset/cli/pause.py（新）        — 控制台归属判定与等待；判定函数可注入
src/mcasset/cli/__init__.py（改）     — 新增 entry()：捕获 SystemExit、调用 pause.hold()
tests/test_cli_pause.py（新）         — 注入式用例：条件组合、EOF 与 Ctrl+C
check/package.py（新）                — 唯一构建入口、构建输入文本、file_version()、体积与启动判定
check/test_package_self.py（新）      — 每条判定的失败样本与通过样本，不跑 PyInstaller
check/gate.py（改）                   — 阶段表加 package；package() 编排与汇总
.github/workflows/exe.yml（新）       — 三种触发、固定 3.10.20、上传产物
pyproject.toml（改）                  — [dependency-groups] build = ["pyinstaller==6.22.3"]；[build-system] requires = ["hatchling==1.33.0"]
res/icon.ico（可选，单独提交）  — 图标；缺失时构建照常
```

- 打包判定模块不导入 `src/mcasset`；版本读取复用 `kit`。
- 打包判定自检与既有自检一致，文件级 `pytestmark = pytest.mark.gate`，进提交门禁而不是只在推送时跑。
- 等待模块只依赖 `os`、`sys`、`ctypes` 与 `console`；受 250 行限制。
- `check/test_architecture.py` 的分层表不用改：等待模块属于 `cli` 层。
- 打包判定模块里没有 `git` 调用；平台、版本、构建、打印都在 `gate.py`。

## 7. 测试清单

| 编号 | 用例 | 对应 |
|---|---|---|
| T1 | 产物命名与版本资源文本：`0.1.0` → `mcasset-0.1.0-windows-x64.exe`、`filevers=(0,1,0,0)`、两个字符串字段为 `0.1.0`；`0.2` 与 `0.2.0.1` 的处理符合 4.3；非数字段报违规 | 4.3 |
| T2 | 体积判据：恰好等于上限通过，上限 +1 字节违规 | 4.5 |
| T3 | 启动判据：三次采样的中位数计算正确；中位数超限违规 | 4.5 |
| T4 | 缺失模块：空警告通过；含 `mcasset` 的行违规并打印该行 | 4.5 |
| T5 | 控制台归属：全是本程序为真；混入 `pwsh.exe` 为假；空列表为假；取不到路径的 PID 为假 | 4.6 |
| T6 | 等待判定：非 frozen、非 Windows、stdin 非终端、stdout 非终端各自为假；四项都满足为真 | 4.6 |
| T7 | 等待动作：提示只输出一次；输入结束与 Ctrl+C 不抛异常 | 4.6 |
| T8 | 冻结入口：`SystemExit(0)` 与 `SystemExit(1)` 都转成返回码；非冻结时不等待（注入） | 4.6 |
| T9 | 手测：双击 exe 后执行 `status`（空目录），窗口停留并显示 `按回车退出……`，回车后关闭 | 退出等待验收 |
| T10 | 手测：cmd 中运行同一 exe，不出现提示、不等回车；`--version` 立即返回 | 退出等待验收 |
| T11 | 手测：`gate.py package` 全绿，输出含文件名、解释器与 PyInstaller 版本、体积、启动中位数、SHA-256；`(Get-Item exe).VersionInfo.FileVersion` 等于版本 | 4.2、4.5 |
| T12 | 手测：删掉 `dist/` 里的 exe 后重跑，产物重新生成且只有一份 | 4.2 |
| T13 | 结构门禁：等待模块不导入 `app` / `repo` / `manifest`；`src/mcasset/cli/__init__.py` 仍在 250 行内；打包判定模块无 `git` 调用 | `AGENTS.md` 的「约束」 |
| T14 | CI：`workflow_dispatch` 触发 `exe.yml`，产物可在 workflow artifact 下载；该 job 不是 required check | 4.1、决策 10 |

## 8. 提交拆分

| 顺序 | 提交 | 内容 |
|---|---|---|
| 1 | `docs: 增加独立可执行文件构建规格` | 本文件；把三处已定取舍与构建判据冻结成可执行条款 |
| 2 | `feat(cli): 独立可执行文件退出前等待回车` | 等待模块、冻结入口、`tests/` 下的等待用例；契约「通用约定」与新增验收；决策「等待回车」 |
| 3 | `build(deps): 固定构建工具链并增加打包依赖组` | `pyproject.toml` 的 build 组与 hatchling 版本；`uv.lock`；决策「工具链固定」 |
| 4 | `feat(release): 增加独立可执行文件打包门禁` | 打包判定模块、自检、`gate.py` 阶段；其余三条决策、待决策与风险；note、README、architecture、AGENTS |
| 5 | `ci: 增加独立可执行文件构建流程` | `exe.yml` |
| 6 | `build(release): 增加独立可执行文件图标` | `res/icon.ico` |
| 7 | `docs: 收口独立可执行文件任务` | `STATUS.md`、本文件状态与归档、note 的 P8 提交哈希 |

- 第 1 个提交只有本文件：方案先落地可追溯，后面每个提交都以冻结后的条款为准，不再边做边改方案。
- 第 2 个提交把契约、验收与实现放在一起，避免中间态出现「契约说有、代码没有」。
- 第 3 个提交只动依赖与锁文件，`uv sync --locked` 可独立验证。
- 图标按 note 的既有约定与门禁代码分开提交。

## 9. 非目标与遗留

- **字节可复现**：不做。若将来要做，先解决 PE 时间戳与内嵌归档顺序，另立任务。
- **签名与信任**：不签。SmartScreen 提示与杀软误报记一条风险；真要补信任，优先考虑 build provenance，而不是自签名。
- **`SHA256SUMS` 与 Release**：P5。本轮只打印 SHA-256 供人核对。
- **图标来源**：已在 `res/icon.ico` 定稿（像素风：草方块 → 箭头 → 文件夹，16–256 六档）；缺失时构建照常，所以换图不需要动代码。
- **CI 启动阈值**：本机 0.884 秒，runner 首跑未知；若周构建因启动超限变红，先看三次采样与镜像，再调阈值，不直接放宽到 5 秒。
- **`windows-latest` 是否换 `windows-2022`**：暂不换。换掉等于关掉最后一个漂移信号源；若连续因镜像变红，再评估，并把触发频率降为每月或只在发版时构建。
- **onedir 备用形态**：实测 14 MB / 51 文件 / 0.217 秒。若 onefile 的杀软误报成为现实问题，它是现成退路，但要重新定义「程序所在目录」与 P6 的用户文档。

## 10. 完成判据

- [x] 本规格通过评审并冻结
- [x] `uv run pytest -q` 全绿，T1–T8 有对应用例（725 passed / 5 skipped；T1–T8 在 `tests/test_cli_pause.py` 与 `check/test_package_self.py`）
- [x] `gate.py package` 在 Windows 上全绿，输出 4.2 第 10 步的汇总（6.2 MiB、启动中位数 1.112 秒、SHA-256）
- [x] 双击 exe 与终端运行两种场景符合 4.6（T9、T10；新控制台里进程停在等待，`CREATE_NEW_CONSOLE` 模拟双击；管道 `--version` 立即返回）
- [x] 资源版本读回等于 `pyproject.toml` 的版本（`FileVersion` 与 `ProductVersion` 都是 `0.1.0`）
- [x] 体积与启动在阈值内，且阈值来自实测而非经验值
- [ ] `exe.yml` 手动触发通过并上传产物
- [x] 契约、验收、决策、note、README、architecture、AGENTS 与实现一致
- [x] 版本号未变（发布节点再升）
- [ ] `docs/STATUS.md` 收口，本任务改动全部提交

