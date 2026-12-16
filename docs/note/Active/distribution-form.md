# 构建分发形态与发布前置尚未定

- 编号：S-10
- 状态：Active
- 提出：2026-12-09
- 关联：NFR-02、NFR-05、A-04、FR-11、S-13；`pyproject.toml`、`check/gate.py`、`check/release.py`、`src/mcasset/cli/parser.py`、`src/mcasset/cli/console.py`、`src/mcasset/cli/menu.py`、`docs/contract/compatibility.md`、`docs/contract/commands/menu.md`、`docs/spec/archive/release-gate.md`

## 已知事实

以下均为本轮实测或读码确认，不是推测。

- 运行期零第三方依赖：`dependencies = []`，`requires-python = ">=3.10"`，产物是 `py3-none-any`。
- `uv build` 产出 wheel 98.6 KiB、sdist 310 KB；同一源码连续两次构建的 wheel SHA-256 完全相同（hatchling 固定了 zip 时间戳）。
- wheel 共 79 个条目，只含 `mcasset/` 包，没有 `__pycache__`、`tests/`、`docs/` 混入；sdist 有 190 个条目，含 `check/`、`.githooks/`、`AGENTS.md`、`dev.cmd`、`dev.sh`。
- 把 wheel 装进独立的工具目录后，`mcasset --help` 正常，中文输出正常；空目录执行 `status` 退出 1 并给出两段式消息。
- `mcasset --version` 原先不存在（报「无法识别的参数」退出 1），与 `check/test_version.py` 模块说明的假设不一致；P1 已补上，现在输出 `mcasset <版本>`。
- `mcasset --help` 冷启动 575 ms（用 PowerShell 包裹进程测得，含进程创建开销，不是纯 import 时间）。
- 仓库没有 tag，也没有发布 workflow；`.github/workflows/ci.yml` 只有 `check`（3.10/3.13 × ubuntu/windows，push 到 main 与 PR 触发）与 `messages` 两个 job，没有 tag 触发。
- README 只有「开发环境」一节，没有「安装」；`pyproject.toml` 已有 `[project.scripts]` 入口，`__main__.py` 支持 `python -m mcasset`。
- `src/` 下没有 `__file__`、`importlib.resources` 或包内数据文件依赖，打包时不会漏数据文件。
- 编码实测：本机的 `PYTHONUTF8=1` 只存在于 Process 级（运行时注入），User 与 Machine 级为空——普通用户机器默认 `utf8_mode=0`。强制 `-X utf8=0` 后 `sys.stdout.encoding` 变成 `gbk`、`locale.getpreferredencoding(False)` 变成 `cp936`，同一句中文经 PowerShell 管道输出立刻乱码；重定向到文件的首字节是 `D6 D0`（GBK 的「中」）。
- 同一环境下向 stdout 写 emoji 直接抛 `UnicodeEncodeError: 'gbk' codec can't encode character`，不是乱码而是中断。P2 之前 `src/mcasset/cli/console.py` 直接 `print`，没有编码兜底。
- `uv pip install --no-index` 能把本地 wheel 装进干净环境（166 ms），`uv venv` 0.3 s、安装 1.7 s。「零运行期依赖」因此可以直接断言，不需要联网。
- 装好的 wheel 上四条冒烟都符合契约：`--version` 输出 `mcasset 0.1.0` 退出 0；裸调用且 stdin 是管道时打印 usage 退出 0；空目录 `status` 退出 1 且两段式消息完整；`--help` 重定向到文件后按 UTF-8 可解码并含中文。
- PowerShell 把原生命令接进管道（`& mcasset status 2>&1 | Select-Object`）之后读到的 `$LASTEXITCODE` 是 0 而不是 1：退出码会被管道吃掉。发布冒烟不能写在 workflow 的 shell 里，必须在 Python 的 `subprocess` 里收 `returncode`。
- Windows 上把 `subprocess.DEVNULL` 当 stdin 时，子进程的 `sys.stdin.isatty()` 返回真（NUL 是字符设备）。冒烟要模拟「管道」必须给空管道 `input=b""`，否则裸调用会进菜单，退出码变成 2。
- `gate.py release` 在本机一次全绿约 160 秒：push 全量约 100 秒，两次构建、装环境与四条冒烟约 20 秒，其余是逐提交 import 与 git 检查。
- PyInstaller 6.22.3 + Python 3.10.20 实测（探针在临时目录，未进仓库；装的是 `dist/` 里的 wheel）：onedir 14.0 MB / 51 个文件 / 构建 15.6 s / 启动中位 0.217 s；onefile 6.1 MB / 构建 12.1 s / 启动中位 0.884 s。对照 wheel 的控制台脚本 98.6 KiB / 0.58 s。
- 两种形态的四条冒烟全过（含 `--help` 重定向后按 UTF-8 严格解码），说明 P2 的流重配置在 PyInstaller 下仍然生效；`中文 目录` 这类带中文与空格的路径下运行正常；`warn-mcasset.txt` 里没有 mcasset 相关的缺模块记录。
- frozen 菜单的风险检查端到端成立：造假仓库后在 exe 所在目录跑 `menu`，输出「工作区位于 mcasset 所在目录……仍要使用？(y/N)」，拒绝后回到提示、退出 1。`src/mcasset/cli/menu.py` 用 `getattr(sys, "frozen", False)` 与 `os.path.dirname(sys.executable)` 判定程序目录，onefile 下该判据成立。
- `pyproject.toml` 原来没有 build 依赖组，PyInstaller 也不在 `uv.lock` 里；本轮补上并钉住版本（见下）。
- 三次 onefile 构建（同机、同工具链、同源码，从 `src/` 直接打包）：6,429,616 / 6,430,528 / 6,430,003 字节，三个 SHA-256 全不同；PE 头 TimeDateStamp 就是构建时刻。加不加 `--clean` 都一样，说明变的不只时间戳字段。exe 因此不参与「两次构建同哈希」。
- 未传 `EXE(version=...)` 时 `(Get-Item exe).VersionInfo.FileVersion` 为空；传入版本资源后读回 `0.1.0`，构建时写、运行时读两条路径都对得上。
- onefile 的控制台归属实测：在终端里运行时控制台有 3 个进程（两个 probe.exe 与 pwsh.exe）；用 `CREATE_NEW_CONSOLE` 模拟双击时只有 2 个，且都是 probe.exe，进程停在等回车。判据只能是「每个进程都是本程序」，`isatty` 与进程数都不成立。
- 图标定在 `res/icon.ico`：16 / 32 / 48 / 64 / 128 / 256 六档，像素风「草方块 → 箭头 → 文件夹」，透明底；16 档由 32 档最近邻降采样，避免缩成一团。
- 工具链已锁：`[dependency-groups] build = ["pyinstaller==6.22.3"]`、`[build-system] requires = ["hatchling==1.33.0"]`，都进了 `uv.lock`。
- `gate.py package` 实测通过：产物 6.2 MiB（上限 15 MiB）、启动中位数 1.112 秒（预热后采样三次，上限 3 秒）、资源版本读回 `0.1.0`、无涉及本程序的缺失模块警告。
- `uv build` 不改写工作树：本轮实测（2026-12-12）构建 sdist 与 wheel 之后 `git status --porcelain` 为空，`uv.lock` 的包源没有被改写。发布门禁因此在构建后再查一次工作树——今天它是恒真的回归防线，不是修缺陷。
- `actions/checkout` 会把触发用的 tag ref 覆盖成轻量 ref：它先按 `refs/tags/*` 取一次，再为「检出确切的 SHA」用 `+<sha>:refs/tags/<tag>` 补取一次，后者的 `+` 强制把同名 ref 改成直接指向提交，annotated 对象被甩掉。因此 CI 里 `git cat-file -t <tag>` 返回 `commit`、`%(contents)` 退化成提交信息。本地复现与修复均已验证：补一条 `git fetch --tags --force origin` 即恢复；真正的轻量 tag 在远端就是提交，补取后仍然判得出。首次推 `v0.1.0` 正是倒在这里（`tag v0.1.0 是轻量 tag`），release workflow 已补该步骤。
- 发布流水线端到端跑通（2026-12-12，`v0.1.1`）：`exe` job 经 `workflow_call` 产出并上传 artifact；`publish` 的取回步骤打印 `t [tag update] v0.1.1 -> v0.1.1`，门禁通过后建 draft、上传三项、回查名字与体积、转正为 published。同一份源码在 CI 与本机构建出的 wheel，SHA-256 都是 `797de5a9…`，跨机器复现成立；exe 在 CI 上是 6,649,863 字节、本地 6,453,145 字节，差异来自构建环境，符合 D-42。
- 原生命令的输出在 PowerShell 里是「每行一个元素」的数组：`$m = git for-each-ref …` 拿到的是 `System.Object[]`，把它直接传给 `String.Replace` 会被按空格拼成一行，段内换行全丢。`v0.1.1` 的 Release 正文因此把「变更」整段压成一行，渲染成了一大段；显式按 LF 拼回去（`-join` 加换行符）才还原。另有一层麻烦：本机 PowerShell 5.1 把 UTF-8 的原生输出按 GBK 解码，双字节还会吃掉换行字节，pwsh 7 上没有——同一段脚本在两种宿主上的表现不一致，本地复现只能验结构、不能验中文。
- AC-42 实测（2026-12-13）：合成仓库三组 junction 场景全过——fresh 工作区预建 textures junction 后检出退出 8、外部新增 0、未创建 `.mcasset`；block 目录换成外部 junction 后 `clean` 与 `--dry-run` 均退出 11、外部文件内容与 mtime 不变；`.mcasset` 换成外部 junction 后检出退出 8、两次清理退出 11、外部 state 未改写。
- AC-51 实测（2026-12-13）：独立可执行文件在新建控制台显示「错误：当前目录不是已检出的工作区。」与「按回车退出……」，回车后退出码 1；cmd 窗口内同一命令 0.99 秒返回、退出码 1；空管道 `--version` 0.72 秒输出 `mcasset 0.1.1`、退出 0。真控制台的中文显示正常，PEP 528 的推断在 PyInstaller 下成立。

## 当前猜想

### 本轮已定的部分

- **制品两轨并行**：wheel 给有 Python 的用户，独立可执行给没有 Python 的用户，文档按有无 Python 分流说明。体积大小不作为取舍依据——即使打包体积很大，也是两份都发、让用户各取所需。
- **渠道只做 GitHub Release**：不评估 PyPI、TestPyPI、conda、Homebrew、Scoop/WinGet。wheel 作为 Release 附件与独立可执行并列下载。
- **发布时点后移**：先完成下面的前置事项，再讨论版本号与首发形态；不先发 pre-release 试水。
- **独立可执行只做 Windows x64、只发 onefile**：Linux/macOS 用户按有 Python 处理，走 wheel；Windows 用户拿单文件即可用。onedir 不产——要发就得打压缩包，而 onefile 的启动代价（0.884 s vs 0.217 s）对一次性 CLI 调用可接受。
- **版本资源与图标一起做**：spec 是 Python 脚本，构建时读 `pyproject.toml` 的版本生成 VSVersionInfo 传给 `EXE(version=...)`，FileVersion / ProductVersion 跟版本号走。
- **护栏数值按本轮实测确定**，不用经验值拍脑袋。
- **CI 漂移策略参照同类项目**：不进每次 push，走「发布 + 定时」。
- **已排除的形态**：容器（要读宿主 `.minecraft`，挂载与 Windows 路径成本高）、zipapp（仍要 Python，且没有版本记录）、Nuitka（需要 MSVC 工具链，构建数分钟，收益只有启动快一点）。

### 发布前置草案

| 编号 | 前置 | 类型 | 为什么必须 | 状态 |
|---|---|---|---|---|
| P1 | `mcasset --version` | 功能 + 契约 | 分发后用户无法自证版本；且既有 docstring 已预设该命令 | 已完成，7ea3b93 |
| P2 | 输出编码、离线边界与 Python 前提 | 契约 + 入口一行 | 管道与重定向目前按 cp936 输出，中文乱码、非 GBK 字符直接崩；NFR-02 只约束运行期，获取与升级要联网；A-04 应标注「仅 wheel 渠道」 | 已完成，58a494e |
| P3 | cwd 语义 | 设计 + 契约 | `checkout` 写 cwd、`status` / `clean` 读 cwd；双击 exe 时 cwd 落在安装目录。menu 已按 D-35 固定工作区、按 D-38 对独立可执行文件的安装目录给出提示；双击路径本身仍待 P8 落地后确认 | 已完成，`commands/menu.md`，880eb55 起 |
| P4 | 发布门禁 | 工具 | 现有 `check/gate.py` 只覆盖提交/推送/CI，没有「产物是否正确」的判据 | 已完成，64b85ba、016c63c；规格已归档 |
| P5 | 发布 workflow | CI | 没有 tag 触发、没有产物上传、没有校验和清单 | 已完成：611faa7、c00c007、7baca59、6f87b89、a6927be；规格归档 [`spec/archive/release-workflow.md`](../../spec/archive/release-workflow.md)，`v0.1.1` 由流水线发布 |
| P6 | 安装文档 | 文档 | README 目前只讲开发环境，用户拿到 Release 不知道下一步 | 已完成，随 P5 落地：7043fb7 加安装与发布两节，b2577b5 把运行提前、输出示例独立成节 |
| P7 | 验收台账 | 证据 | 58 条 AC 是定义不是记录；1.0.0 的门槛是「全部通过」，需要可查的凭据 | 已完成，543dcda：`docs/acceptance-ledger.md` 当时 51 行全部通过或近似；进度组新增 AC-55–AC-58 后共 58 行，均为通过或近似 |
| P8 | 独立可执行构建 | 工程 | 需要 spec、Windows 构建与冒烟；依赖 P3 先定语义 | 已完成：dce8094、ebbd9bd、30ad96a、216b300、fbdf21b；规格归档 [`spec/archive/standalone-exe.md`](../../spec/archive/standalone-exe.md)，`gate.py package` 全绿 |

### P4 发布门禁的取舍（已定）

- `check/gate.py` 新增第五个阶段 `release`，**不进 `push`**：要真构建、真装环境，与日常提交无关，由打 tag 时调用。
- release 阶段自己先跑 `push()`。发布 workflow 只调一条命令，判断落在一处，不让 YAML 拼第二套「发布需要什么」。
- 判据分四层：纯判定（版本、tag、wheel 白名单、sdist 黑名单、两次构建哈希）、构建验证（干净 venv + `--no-index` 安装）、冒烟（四条命令）、环境前提（工作树干净）。纯判定写成「输入 → 违规列表」的函数并配自检，否则等于没检查。
- 产物固定输出到 `dist/`（已在 `.gitignore`），P5 的 workflow 有确定路径可取；不引 `--out` 参数。
- tag 检查取严：`v<version>` 必须指向 HEAD，且 HEAD 上不得已经挂着别的 tag——防止在旧提交上补打新 tag、或同版本重打。
- 「可复现」只承诺同机、同工具链、同源码得到同字节，用来抓时间戳与条目顺序泄漏；不承诺 Windows 与 Linux 产出同哈希。
- sdist 黑名单优先于 wheel 白名单：wheel 只打 `src/mcasset`，sdist 打整个源码树，是唯一会把 `.env`、`.var/` 这类本地数据漏进包里的渠道。
- exe 冒烟留到 P8：冒烟矩阵独立成一组，将来复用同一组命令、只换被测可执行文件。

### P8 的 CI 形态（已定）

- 单一构建入口：`gate.py package`。本地、手动触发与周构建跑同一条命令，`release` 不再新增 `--with-exe`；发布流程将来用 `workflow_call` 取现成产物，不重建。
- 不进每次 push 的理由：`uv.lock` 把 PyInstaller 锁死，同一提交的构建输入不变，每次 push 重建拿不到新信号；真正的漂移来自 runner 镜像更新与上游包被 yank，以周为窗口暴露就够。代码层面的失败已被 `ci.yml` 的 Windows 矩阵覆盖，所以定时红的归因是干净的。
- 周构建红不是噪音：它是「runner 环境变了、发布当天才发现」的唯一提前量。看三次再决定是否把 cron 拉长到每月，或把 `windows-latest` 换成 `windows-2022` 把环境也锁死。
- 阶段已拆好：`package` 负责「能不能打包、包对不对」，`release` 继续只管发布。`release` 的第一组判据是「HEAD 上恰好一个 `v<版本>` tag」，定时跑 main 的最新提交必然失败，所以两者不能合并。判据落在新的 `check/package.py`，`gate.py` 只做编排，不并入 `push`。
- workflow 拆两个文件：`exe.yml` 只管构建（三种触发，产出 `dist/`），**不是 required check**，红了不阻塞 PR；`release.yml` 归 P5，`push: tags v*` 触发，调用 `exe.yml` 拿产物，算 `SHA256SUMS` 并建 Release。本地与 CI 跑同一条 `gate.py` 命令。
- 阈值定 15 MiB / 3 s 硬失败：对实测 6.2 MiB / 1.1 s 约有 2.4 与 2.7 倍余量，够接住「误引一个大依赖」，又不至于因 runner 慢半拍误报。启动时间取三次中位数，先预热一次。
- 产物命名 `mcasset-<版本>-windows-x64.exe`。

### P8 的实现约束（已验证的坑）

- `actions/checkout` 默认 `fetch-depth: 1`、`fetch-tags: false`，`git tag --points-at HEAD` 会是空的，tag 判定必然误报；workflow 必须显式 `fetch-tags: true`。
- CI 上量启动要先预热一次再计时：onefile 首次运行要把自身解压到临时目录，冷启动显著高于稳定值，不预热会让 3 s 阈值误报。
- `pyinstaller` 要进 `pyproject.toml` 的 build 依赖组并锁进 `uv.lock`，这是「每周构建输入不变」的前提；升级 PyInstaller 是一次需要单独提交与说明的动作。
- 图标已定 `res/icon.ico`，构建时存在就传 `icon=`；图标文件与门禁代码分开提交，换图不需要动代码。

### 顺序与依赖

- P1、P2 已完成；P3 由 menu 落地。三者都不再阻塞后续。
- P4 依赖 P1（发布门禁要用 `--version` 做冒烟），已完成；P5 依赖 P4 与 P8 的构建入口，已完成。
- P6 与 P8 可以并行：前者是文档，后者是打包工程；P6 实际随 P5 一起落地。
- P7 已完成（见「发布前置草案」）；1.0.0 只剩版本号与发布时点。

## 待验证

- 未签名 exe 的 SmartScreen / 杀软误报实际表现：同类项目普遍不签，预期是用户需要点「仍要运行」，但没实测过。
- GitHub Release 附件在国内的可达性（下载链接是否稳定可达）。
- CI runner 上 onefile 的启动时间：本机中位 0.884 s，runner 冷缓存可能更高，3 s 阈值是否够宽要跑几次才知道。
- ~~Release 附件的匿名可下载性：仓库当前是 private，本轮只能用带 token 的 `gh release download` 验证；转 public 之后再验一次匿名链接。~~ 2026-12-16 已在公开仓库的 `v0.2.0` 上以无 token 请求附件 URL 返回 200，已验证。

## 结论

P1–P8 已全部落地：`--version`、输出编码与离线边界、cwd 语义、发布门禁、发布 workflow、安装文档、独立可执行构建与验收台账都已完成。`v0.1.1` 由流水线发布，附件三项、draft 回查与转正都通，wheel 跨机复现成立；相关取舍见 `decisions.md` 的 D-39–D-47、Q-02、Q-03。

P7 已完成（`543dcda`）：当时 51 条 AC 全部为「通过」或「近似」；进度组新增 AC-55–AC-58 后共 58 条，全部为「通过」或「近似」。AC-42 与 AC-51 已实测转通过，AC-17 保留「近似」并写明未真断网。台账层面不再阻塞发布；余下是 1.0.0 的版本号与发布时点，**S-10 在 1.0.0 发布前保持 Active**。

其余观察项按「待验证」小节继续跟踪：未签名 exe 的拦截、CI runner 启动、国内可达性；匿名下载已验证。

Q-03 已决议并在 2026-12-16 通过验证版本 `v0.2.0` 落地（见 `docs/decisions.md` 的 D-63 与归档规格 [`docs/spec/archive/release-trust.md`](../../spec/archive/release-trust.md)）：仓库已转 public 并启用不可变发布（接口读回 `enabled: true`）；公开仓库的发布流程在 draft 转正前为 wheel 与 exe 生成并自检构建来源证明，`v0.2.0` 转正后两份附件均通过 `gh attestation verify`，Release 元数据 `immutable: true`，匿名下载可用。
