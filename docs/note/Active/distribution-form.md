# 构建分发形态与发布前置尚未定

- 编号：S-10
- 状态：Active
- 提出：2026-12-09
- 关联：NFR-02、NFR-05、A-04；`pyproject.toml`、`check/test_version.py`、`src/mcasset/cli/parser.py`、`src/mcasset/cli/console.py`、`docs/contract/compatibility.md`

## 已知事实

以下均为本轮实测或读码确认，不是推测。

- 运行期零第三方依赖：`dependencies = []`，`requires-python = ">=3.10"`，产物是 `py3-none-any`。
- `uv build` 产出 wheel 98.6 KiB、sdist 310 KB；同一源码连续两次构建的 wheel SHA-256 完全相同（hatchling 固定了 zip 时间戳）。
- wheel 共 79 个条目，只含 `mcasset/` 包，没有 `__pycache__`、`tests/`、`docs/` 混入；sdist 有 190 个条目，含 `check/`、`.githooks/`、`AGENTS.md`、`dev.cmd`、`dev.sh`。
- 把 wheel 装进独立的工具目录后，`mcasset --help` 正常，中文输出正常；空目录执行 `status` 退出 1 并给出两段式消息。
- `mcasset --version` 不存在：实测报「无法识别的参数」并退出 1。而 `check/test_version.py` 开头的模块说明已经假设这个命令存在，属于文档与实现不一致。
- `mcasset --help` 冷启动 575 ms（用 PowerShell 包裹进程测得，含进程创建开销，不是纯 import 时间）。
- 仓库没有 tag，也没有发布 workflow；`.github/workflows/ci.yml` 只有 `check`（3.10/3.13 × ubuntu/windows）与 `messages` 两个 job。
- README 只有「开发环境」一节，没有「安装」；`pyproject.toml` 已有 `[project.scripts]` 入口，`__main__.py` 支持 `python -m mcasset`。
- `src/` 下没有 `__file__`、`importlib.resources` 或包内数据文件依赖，打包时不会漏数据文件。
- 编码实测：本机的 `PYTHONUTF8=1` 只存在于 Process 级（运行时注入），User 与 Machine 级为空——普通用户机器默认 `utf8_mode=0`。强制 `-X utf8=0` 后 `sys.stdout.encoding` 变成 `gbk`、`locale.getpreferredencoding(False)` 变成 `cp936`，同一句中文经 PowerShell 管道输出立刻乱码；重定向到文件的首字节是 `D6 D0`（GBK 的「中」）。
- 同一环境下向 stdout 写 emoji 直接抛 `UnicodeEncodeError: 'gbk' codec can't encode character`，不是乱码而是中断。`src/mcasset/cli/console.py` 直接 `print`，没有任何编码兜底。

## 当前猜想

### 本轮已定的部分

- **制品两轨并行**：wheel 给有 Python 的用户，独立可执行给没有 Python 的用户，文档按有无 Python 分流说明。体积大小不作为取舍依据——即使打包体积很大，也是两份都发、让用户各取所需。
- **渠道只做 GitHub Release**：不评估 PyPI、TestPyPI、conda、Homebrew、Scoop/WinGet。wheel 作为 Release 附件与独立可执行并列下载。
- **发布时点后移**：先完成下面的前置事项，再讨论版本号与首发形态；不先发 pre-release 试水。
- **已排除的形态**：容器（要读宿主 `.minecraft`，挂载与 Windows 路径成本高）、zipapp（仍要 Python，且没有版本记录）、Nuitka（需要 MSVC 工具链，构建数分钟，收益只有启动快一点）。

### 发布前置草案

| 编号 | 前置 | 类型 | 为什么必须 |
|---|---|---|---|
| P1 | `mcasset --version` | 功能 + 契约 | 分发后用户无法自证版本；且既有 docstring 已预设该命令 |
| P2 | 输出编码、离线边界与 Python 前提 | 契约 + 入口一行 | 管道与重定向目前按 cp936 输出，中文乱码、非 GBK 字符直接崩；NFR-02 只约束运行期，获取与升级要联网；A-04 应标注「仅 wheel 渠道」 |
| P3 | cwd 语义 | 设计 + 契约 | `checkout` 写 cwd、`status` / `clean` 读 cwd；双击 exe 时 cwd 落在安装目录。menu 已按 D-35 固定工作区、按 D-38 对独立可执行文件的安装目录给出提示；双击路径本身仍待 P8 落地后确认 |
| P4 | 发布门禁 | 工具 | 现有 `check/gate.py` 只覆盖提交/推送/CI，没有「产物是否正确」的判据 |
| P5 | 发布 workflow | CI | 没有 tag 触发、没有产物上传、没有校验和清单 |
| P6 | 安装文档 | 文档 | README 目前只讲开发环境，用户拿到 Release 不知道下一步 |
| P7 | 验收台账 | 证据 | 42 条 AC 是定义不是记录；1.0.0 的门槛是「全部通过」，需要可查的凭据 |
| P8 | 独立可执行构建 | 工程 | 需要 spec、每平台构建与冒烟；依赖 P3 先定语义 |

### 顺序与依赖

- P1、P2、P6 相互独立，都是文档/小功能，先做。
- P4 依赖 P1（发布门禁要用 `--version` 做冒烟）；P5 依赖 P4。
- P3 是 P8 的前置：语义没定就打包，等于把「在安装目录检出 600 MB」做成默认行为。
- P7 贯穿始终，不阻塞开发，但阻塞「宣布 1.0.0」。

## 待验证

- PyInstaller 与 Nuitka 的真实体积、onedir / onefile 的体积差与启动开销。本轮尝试安装 PyInstaller 实测，命令在等待确认时超时，**没有跑成**，现有数字只能按同类纯标准库 CLI 的经验值估（onefile 约 8–12 MB、onedir 约 10–15 MB，启动额外 0.05–1.5 s）。
- cwd 语义的三个方案（拒绝双击 / 加 `--workspace` 参数 / 固定 cwd 的启动器）：menu 已按第三种落一版（D-35 固定工作区、D-38 安装目录提示），全局 `--workspace` 与双击行为仍**留待后续讨论**。
- 真控制台（双击 exe 或 cmd 窗口，stdout 是 console handle）的中文显示未实测：本工具环境的 stdout 始终是管道，只能依据 PEP 528 推断为 UTF-8 + WriteConsoleW 正常；PyInstaller console 模式下是否完全继承该行为，待打包后实测。

## 结论

（未解决）

本轮已收敛：制品两轨（wheel + 独立可执行）、渠道只 GitHub Release、发布时点后移到前置完成之后。未决：独立可执行的实际体积、仓库可见性与下载可达性、cwd 语义方案。前置清单见「当前猜想」的 P1–P8，正式的产品决议待前置完成后再落 `decisions.md`。
