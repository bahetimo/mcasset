# 构建分发形态与发布前置尚未定

- 编号：S-10
- 状态：Active
- 提出：2026-12-09
- 关联：NFR-02、NFR-05、A-04、FR-11；`pyproject.toml`、`check/gate.py`、`check/test_version.py`、`src/mcasset/cli/parser.py`、`src/mcasset/cli/console.py`、`docs/contract/compatibility.md`、`docs/contract/commands/menu.md`、`docs/spec/archive/release-gate.md`

## 已知事实

以下均为本轮实测或读码确认，不是推测。

- 运行期零第三方依赖：`dependencies = []`，`requires-python = ">=3.10"`，产物是 `py3-none-any`。
- `uv build` 产出 wheel 98.6 KiB、sdist 310 KB；同一源码连续两次构建的 wheel SHA-256 完全相同（hatchling 固定了 zip 时间戳）。
- wheel 共 79 个条目，只含 `mcasset/` 包，没有 `__pycache__`、`tests/`、`docs/` 混入；sdist 有 190 个条目，含 `check/`、`.githooks/`、`AGENTS.md`、`dev.cmd`、`dev.sh`。
- 把 wheel 装进独立的工具目录后，`mcasset --help` 正常，中文输出正常；空目录执行 `status` 退出 1 并给出两段式消息。
- `mcasset --version` 原先不存在（报「无法识别的参数」退出 1），与 `check/test_version.py` 模块说明的假设不一致；P1 已补上，现在输出 `mcasset <版本>`。
- `mcasset --help` 冷启动 575 ms（用 PowerShell 包裹进程测得，含进程创建开销，不是纯 import 时间）。
- 仓库没有 tag，也没有发布 workflow；`.github/workflows/ci.yml` 只有 `check`（3.10/3.13 × ubuntu/windows）与 `messages` 两个 job。
- README 只有「开发环境」一节，没有「安装」；`pyproject.toml` 已有 `[project.scripts]` 入口，`__main__.py` 支持 `python -m mcasset`。
- `src/` 下没有 `__file__`、`importlib.resources` 或包内数据文件依赖，打包时不会漏数据文件。
- 编码实测：本机的 `PYTHONUTF8=1` 只存在于 Process 级（运行时注入），User 与 Machine 级为空——普通用户机器默认 `utf8_mode=0`。强制 `-X utf8=0` 后 `sys.stdout.encoding` 变成 `gbk`、`locale.getpreferredencoding(False)` 变成 `cp936`，同一句中文经 PowerShell 管道输出立刻乱码；重定向到文件的首字节是 `D6 D0`（GBK 的「中」）。
- 同一环境下向 stdout 写 emoji 直接抛 `UnicodeEncodeError: 'gbk' codec can't encode character`，不是乱码而是中断。`src/mcasset/cli/console.py` 直接 `print`，没有任何编码兜底。
- `uv pip install --no-index` 能把本地 wheel 装进干净环境（166 ms），`uv venv` 0.3 s、安装 1.7 s。「零运行期依赖」因此可以直接断言，不需要联网。
- 装好的 wheel 上四条冒烟都符合契约：`--version` 输出 `mcasset 0.1.0` 退出 0；裸调用且 stdin 是管道时打印 usage 退出 0；空目录 `status` 退出 1 且两段式消息完整；`--help` 重定向到文件后按 UTF-8 可解码并含中文。
- PowerShell 把原生命令接进管道（`& mcasset status 2>&1 | Select-Object`）之后读到的 `$LASTEXITCODE` 是 0 而不是 1：退出码会被管道吃掉。发布冒烟不能写在 workflow 的 shell 里，必须在 Python 的 `subprocess` 里收 `returncode`。
- Windows 上把 `subprocess.DEVNULL` 当 stdin 时，子进程的 `sys.stdin.isatty()` 返回真（NUL 是字符设备）。冒烟要模拟「管道」必须给空管道 `input=b""`，否则裸调用会进菜单，退出码变成 2。
- `gate.py release` 在本机一次全绿约 160 秒：push 全量约 100 秒，两次构建、装环境与四条冒烟约 20 秒，其余是逐提交 import 与 git 检查。

## 当前猜想

### 本轮已定的部分

- **制品两轨并行**：wheel 给有 Python 的用户，独立可执行给没有 Python 的用户，文档按有无 Python 分流说明。体积大小不作为取舍依据——即使打包体积很大，也是两份都发、让用户各取所需。
- **渠道只做 GitHub Release**：不评估 PyPI、TestPyPI、conda、Homebrew、Scoop/WinGet。wheel 作为 Release 附件与独立可执行并列下载。
- **发布时点后移**：先完成下面的前置事项，再讨论版本号与首发形态；不先发 pre-release 试水。
- **已排除的形态**：容器（要读宿主 `.minecraft`，挂载与 Windows 路径成本高）、zipapp（仍要 Python，且没有版本记录）、Nuitka（需要 MSVC 工具链，构建数分钟，收益只有启动快一点）。

### 发布前置草案

| 编号 | 前置 | 类型 | 为什么必须 | 状态 |
|---|---|---|---|---|
| P1 | `mcasset --version` | 功能 + 契约 | 分发后用户无法自证版本；且既有 docstring 已预设该命令 | 已完成，7ea3b93 |
| P2 | 输出编码、离线边界与 Python 前提 | 契约 + 入口一行 | 管道与重定向目前按 cp936 输出，中文乱码、非 GBK 字符直接崩；NFR-02 只约束运行期，获取与升级要联网；A-04 应标注「仅 wheel 渠道」 | 已完成，58a494e |
| P3 | cwd 语义 | 设计 + 契约 | `checkout` 写 cwd、`status` / `clean` 读 cwd；双击 exe 时 cwd 落在安装目录。menu 已按 D-35 固定工作区、按 D-38 对独立可执行文件的安装目录给出提示；双击路径本身仍待 P8 落地后确认 | 已完成，`commands/menu.md`，880eb55 起 |
| P4 | 发布门禁 | 工具 | 现有 `check/gate.py` 只覆盖提交/推送/CI，没有「产物是否正确」的判据 | 已完成，64b85ba、016c63c；规格已归档 |
| P5 | 发布 workflow | CI | 没有 tag 触发、没有产物上传、没有校验和清单 | 未开始，依赖 P4 |
| P6 | 安装文档 | 文档 | README 目前只讲开发环境，用户拿到 Release 不知道下一步 | 未开始 |
| P7 | 验收台账 | 证据 | 42 条 AC 是定义不是记录；1.0.0 的门槛是「全部通过」，需要可查的凭据 | 未开始 |
| P8 | 独立可执行构建 | 工程 | 需要 spec、每平台构建与冒烟；依赖 P3 先定语义 | 未开始 |

### P4 发布门禁的取舍（已定）

- `check/gate.py` 新增第五个阶段 `release`，**不进 `push`**：要真构建、真装环境，与日常提交无关，由打 tag 时调用。
- release 阶段自己先跑 `push()`。发布 workflow 只调一条命令，判断落在一处，不让 YAML 拼第二套「发布需要什么」。
- 判据分四层：纯判定（版本、tag、wheel 白名单、sdist 黑名单、两次构建哈希）、构建验证（干净 venv + `--no-index` 安装）、冒烟（四条命令）、环境前提（工作树干净）。纯判定写成「输入 → 违规列表」的函数并配自检，否则等于没检查。
- 产物固定输出到 `dist/`（已在 `.gitignore`），P5 的 workflow 有确定路径可取；不引 `--out` 参数。
- tag 检查取严：`v<version>` 必须指向 HEAD，且 HEAD 上不得已经挂着别的 tag——防止在旧提交上补打新 tag、或同版本重打。
- 「可复现」只承诺同机、同工具链、同源码得到同字节，用来抓时间戳与条目顺序泄漏；不承诺 Windows 与 Linux 产出同哈希。
- sdist 黑名单优先于 wheel 白名单：wheel 只打 `src/mcasset`，sdist 打整个源码树，是唯一会把 `.env`、`.var/` 这类本地数据漏进包里的渠道。
- exe 冒烟留到 P8：冒烟矩阵独立成一组，将来复用同一组命令、只换被测可执行文件。

### 顺序与依赖

- P1、P2 已完成；P3 由 menu 落地。三者都不再阻塞后续。
- P4 依赖 P1（发布门禁要用 `--version` 做冒烟），已完成；P5 依赖 P4。
- P6 与 P8 可以并行：前者是文档，后者是打包工程。
- P7 贯穿始终，不阻塞开发，但阻塞「宣布 1.0.0」。

## 待验证

- PyInstaller 与 Nuitka 的真实体积、onedir / onefile 的体积差与启动开销。本轮尝试安装 PyInstaller 实测，命令在等待确认时超时，**没有跑成**，现有数字只能按同类纯标准库 CLI 的经验值估（onefile 约 8–12 MB、onedir 约 10–15 MB，启动额外 0.05–1.5 s）。
- 双击独立可执行文件时的实际 cwd 与 PyInstaller 启动链（onedir / onefile 的进程关系不同）：menu 的风险检查按 `sys.executable` 与 cwd 判定，P8 打包后要复核这条判据在两种模式下都成立。
- 真控制台（双击 exe 或 cmd 窗口，stdout 是 console handle）的中文显示未实测：本工具环境的 stdout 始终是管道，只能依据 PEP 528 推断为 UTF-8 + WriteConsoleW 正常；PyInstaller console 模式下是否完全继承该行为，待打包后实测。
- `uv lock` / `uv run` 会把 `uv.lock` 的包源改写成阿里云镜像；每次跑门禁后都要 `git restore uv.lock`，发布 workflow 若在 CI 里跑 `uv` 是否出现同类改写尚未验证。

## 结论

（未解决）

本轮已收敛：制品两轨（wheel + 独立可执行）、渠道只 GitHub Release、发布时点后移到前置完成之后、P4 的四层判据与五条取舍。P1–P4 已落地，P5–P8 未开始。未决：独立可执行的实际体积、仓库可见性与下载可达性、双击 exe 的 cwd。正式的产品决议待前置完成后再落 `decisions.md`。
