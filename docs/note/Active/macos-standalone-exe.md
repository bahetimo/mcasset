# macOS 独立可执行构建分析

- 编号：S-16
- 状态：Active
- 提出：2026-12-18
- 关联：D-41、D-44、S-10；`check/package.py`、`check/gate.py`、`check/release.py`、`.github/workflows/exe.yml`、`.github/workflows/release.yml`、`src/mcasset/cli/__init__.py`、`src/mcasset/cli/pause.py`、`src/mcasset/cli/menu.py`、`src/mcasset/cli/console.py`

## 已知事实

- 项目是纯 Python CLI，运行时零第三方依赖，wheel 为 `py3-none-any`；入口 `src/mcasset/cli/__init__.py::entry` 已按冻结程序设计（把 `SystemExit` 折算成退出码）。
- `pyproject.toml` 的 `build` 依赖组已钉住 `pyinstaller==6.22.3`，PyInstaller 支持 macOS，但 Mach-O 产物只能在 macOS 主机或 macOS runner 上构建，Windows 无法交叉产出。
- 冻结相关运行期分支在非 Windows 已有行为：`src/mcasset/cli/pause.py::hold` 在非 Windows 立即返回 false，不等待回车；`src/mcasset/cli/menu.py` 的程序目录检查用 `sys.frozen` 与 `sys.executable`，在 macOS 冻结时同样成立；`src/mcasset/cli/console.py::prepare_streams` 对非终端流固定 UTF-8。
- macOS 有 Apple Silicon（arm64）与 Intel（x64）两种架构，产物可以是分架构两份，也可以是 universal2 单份（后者要求 universal2 的 Python）。
- 现有打包与发布链路写死 Windows：
  - `check/gate.py::package_stage` 在非 Windows 平台直接退出 1。
  - `check/package.py::artifact_name` 固定生成 `mcasset-<版本>-windows-x64.exe`；`check/package.py::version_text` 生成 Windows PE 版本资源；`check/package.py::resource_problems` 用 Win32 API 读取 PE 版本；`check/package.py::rename` 找 `mcasset.exe`；图标只有 `res/icon.ico`。
  - `.github/workflows/exe.yml` 只有 `windows-latest` 构建 job；`.github/workflows/release.yml` 的 `publish` 在 `windows-latest` 用 PowerShell 上传 wheel 与 exe，`SHA256SUMS` 只覆盖这两类附件。
- 从浏览器下载的 macOS 未签名二进制会带隔离标记，Gatekeeper 会拦截；PyInstaller 在没有签名身份时做 ad-hoc 签名，只够本机运行。正式分发通常需要 Apple Developer Program 账号、Developer ID 签名、hardened runtime、notarytool 公证与 stapler 装订；不走公证则需在文档中给出首次运行的放行步骤。
- 现有 CI 矩阵只有 `ubuntu-latest` / `windows-latest`，没有覆盖 macOS；D-41 与 D-44 记录独立可执行只做 Windows x64、发布只在 Windows 编排。
- macOS 走 wheel 的适配（大小写不敏感文件系统、默认配置目录、说明文档）与本 note 分开，另行立项。

## 当前猜想

- 技术可行：应用入口与冻结分支不需要为 macOS 重写，主要工作是平台化打包判定与构建、发布链路，而不是产品代码。
- 产物形态要先定：arm64 / x64 各一份需要对应架构的 runner（或 universal2 Python）；universal2 单份体积更大、构建输入受限。两者对体积与启动时间的影响需在 macOS 上实测后再取舍。
- 门禁判据大部分可复用：`check/release.py` 的四条冒烟与 `smoke_problems`、启动阈值（15 MiB / 3 秒）可沿用；PE 版本资源判定在 macOS 不适用，需要按平台分支（版本号仍由 `--version` 冒烟核对）；图标可省略或用 `.icns`；`check/package.py::launch` 与 `check/gate.py` 的 `install` 冒烟已是跨平台写法。
- 发布链路要扩展：`exe.yml` 增加 macOS runner 构建，`release.yml` 增加 macOS 产物上传、`SHA256SUMS` 条目、附件回查与来源证明；`docs/decisions.md`、`compatibility.md`、README 的安装分流与已知限制随之更新。
- 两条分发路线：不做公证实现成本低，但用户首次运行要右键打开或执行 `xattr -d com.apple.quarantine`；做签名公证体验完整，但需要 Apple Developer 账号与 CI 凭据管理。
- 本轮任务不做 macOS 独立可执行：当前只以 wheel 渠道适配与说明 macOS（spec 另立），不形成「永不构建」的产品决定。出现无 Python 的 macOS 用户需求或具备签名公证能力时，按上述工作项推进。

## 待验证

- PyInstaller onefile 在 macOS arm64 / x64 / universal2 上的体积与启动时间，是否仍沿用 15 MiB / 3 秒阈值。
- GitHub Actions 各 macOS runner 标签对应的架构（Intel / arm64）以及 Python 3.10.20 在 arm64 上的可用性。
- 未公证二进制经浏览器下载后的 Gatekeeper 实际提示与放行步骤；公证流程在 CI 中的证书、密钥与凭据管理方式。
- 以 CLI 可执行文件形态从访达双击时不会打开终端窗口——是否需要 `.app` 包装或终端启动方式，属于尚未决定的产品形态。

## 结论

（未解决。分析结论：技术上可构建，缺口集中在平台化打包判定、macOS 构建与发布链路、以及签名公证；本轮任务不做 macOS 独立可执行，macOS 先行 wheel 渠道适配。将来启动时按「当前猜想」的工作项推进。）
