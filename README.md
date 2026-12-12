# mcasset

从本地已安装的 Minecraft 版本中提取资源（纹理、模型、音效、语言文件）的命令行工具。仓库只读引用，资源检出到工作目录，同一目录内可增量切换版本。

## 快速开始

### 安装

从 [Releases](https://github.com/bahetimo/mcasset/releases) 下载对应附件，两种装法任选其一：

- **有 Python 3.10+**：`pip install mcasset-<版本>-py3-none-any.whl`，装完执行 `mcasset --version` 确认版本与文件名一致。
- **没有 Python**：取 `mcasset-<版本>-windows-x64.exe`，放进任意目录，双击即用；在终端里也可以直接调用。

资源全部来自本机已安装的游戏版本。工具不联网、不下载，也不写入游戏目录。

### 开发环境

需要 Python 3.10+ 与 [uv](https://docs.astral.sh/uv/)。

```bash
uv sync                                # 创建开发环境
git config core.hooksPath .githooks     # 启用提交前门禁（每个克隆一次）
cp .env.example .env                   # 首次：把配置目录指到仓库内的 .var/
```

提交与推送各有一道门禁，判据都在 `check/gate.py`：提交前跑 lint、格式与语义检查（约 5 秒），推送前再加上类型、死代码、全量测试与逐提交 import（约 20 秒）。发布前再跑 `uv run --no-sync python check/gate.py release`：先跑完推送前的全部检查，再构建两次比对哈希、检查 wheel 与 sdist 的内容、装进干净环境跑四条冒烟（约一分钟），产物落在 `dist/`。这里用 `--no-sync`：普通的 `uv run` 会把 `uv.lock` 改写成镜像源，工作树就不干净了。CI 调同一个脚本，本地与远程不会漂移。

开发期的配置与冒烟工作区都在 `.var/` 下：配置在 `.var/mcasset`，工作区在 `.var/workspace/<名字>`，不带 `-at` 时用 `default`。`-at` 只接受已存在的目录——冒烟工作区通常保留着上次检出的内容，自动新建会掩盖路径写错。

`dev.sh` / `dev.cmd` 只是给 `mcasset` 套上 `--env-file .env`，让开发期的配置落在 `.var/mcasset`，不碰 `%APPDATA%`。直接 `uv run mcasset` 不会加载 `.env`，会退回全局目录；分发产物里没有这两个脚本，也没有 `.env`，始终使用全局目录。

构建独立可执行（Windows x64 单文件，需要 Python 3.10）：

```bash
uv sync --group build --locked                       # 装上 PyInstaller 6.22.3
uv run --no-sync python check/gate.py package        # 构建并判定，约一分钟
```

产物是 `dist/mcasset-<版本>-windows-x64.exe`。这个阶段只回答「这个提交能不能打包、包对不对」：四条冒烟、资源版本读回、体积上限 15 MiB、启动中位数上限 3 秒、缺失模块警告；不判 tag、不查工作树，也不进提交与推送门禁。

### 发布

发布由 tag 触发，两条命令：

```bash
uv run --no-sync python check/gate.py release          # 全绿之后再打 tag
git tag -a v<版本> -m "这个版本改了什么" && git push origin v<版本>
```

推上去之后 `release.yml` 会重跑同一套门禁、汇合独立可执行、生成 `SHA256SUMS` 并建 Release。门禁失败就既没有 Release 也留不下半个 draft；转正之后不允许重跑，要重发得先手动删掉 Release。tag 必须打在 STATUS 已收口的提交上，否则流水线第一步就失败。

### 运行

`mcasset --version` 显示版本号。当前提供八条命令，另有引导菜单：

```
mcasset                     在终端中进入引导菜单；加 menu 等价
mcasset cfg [路径]          配置仓库，扫描版本与索引
mcasset list                列出可检出的版本
mcasset checkout <版本>     检出资源到当前目录；已检出时只处理差异
mcasset export [版本]       导出为 ZIP；省略版本时以当前工作区为源
mcasset diff <版本A> [版本B] 比较两个版本，或当前工作区与目标版本
mcasset verify [版本]       校验清单引用；省略版本时取当前工作区
mcasset status              报告当前工作区快照状态
mcasset clean               清理当前工作区快照；改动文件默认保留
```

菜单先检查配置与仓库，缺配置就地引导 `cfg`；然后确认工作区（默认启动目录，`e` 可重设），按编号执行上面八条命令。版本、实例、范围与仓库路径在交给命令前先校验，不通过就重问；命令以参数、版本、目录冲突、实例或输出已存在的退出码失败时问「参数可调整后重试？(Y/n)」，默认沿用上次输入重来。输入来自管道时 `mcasset` 仍打印帮助，不进入菜单。

直接运行 `mcasset checkout` 时资源写到执行时所在的目录；`dev.sh` / `dev.cmd` 只是把工作目录固定到 `.var/workspace/` 下。开发期通过 `./dev.sh` 调用，例如：

```bash
./dev.sh cfg "D:/Games/.minecraft"
./dev.sh checkout 1.20.1
./dev.sh -at smoke2 checkout 1.20.1    # smoke2 目录需先存在
```

Windows 的 cmd 与 PowerShell 用 `dev.cmd` 代替 `./dev.sh`，参数相同。

`cfg` 只读取游戏目录，不写入任何文件；配置写在 `MCASSET_HOME`（默认 `%APPDATA%\mcasset`）。

`cfg` 的输出示例：

```
配置已保存：D:/Games/.minecraft
扫描完成：15 个游戏版本，12 个资源索引
实例一致性检查：
  1.20.1    15 个实例，全部一致
```

`list` 按「索引 → 版本」的自然序列出，同一索引的版本相邻；`--by-index` 分组显示，`--json` 输出机器可读结构，默认超过 20 行时截断、用 `--all` 显示全部。

```
VERSION  INDEX  INSTANCES
1.20.1   5      15
1.21     17     2
1.21.1   17     6
注意：索引 17 被 2 个版本共用，索引资源相同；jar 内资源可能不同。
```

`checkout` 把资源写到当前目录，默认全量；已有快照时只处理差异，被改动过的文件默认跳过。`--only` / `--exclude` 是声明式的：工作区最终只保留该范围内的文件，范围外的未改动文件会被移除。多个范围用英文逗号分隔，也可以重复给出（`--only textures --only lang`）——cmd 与 PowerShell 会把逗号当参数分隔符，重复给出最稳。`--dry-run` 只报告不写盘。

```
$ mcasset checkout 1.20.1
正在生成清单：1.20.1（索引 5，来源 modpack-A）
已检出 11154 个文件，共 616.3 MB，耗时 48.4 秒

$ mcasset checkout 1.21.8
复用清单：1.21.8（索引 26，来源 modpack-B，13959 条）
当前版本：1.20.1 → 1.21.8
新增 3937 个，更新 5901 个，移除 1132 个，跳过 0 个
共 403.5 MB，耗时 48.2 秒
注意：1.21.7 与 1.21.8 使用同一资源索引（26），索引资源相同；jar 内资源可能不同。
```

`export` 有两种源：给出版本时从仓库导出；省略版本时要求当前目录是已检出的工作区，以状态记录的文件为源——工作区里被改动或缺失的文件会如实反映，并在 stderr 给出警告。产物默认写到 `<版本>.zip`，输出已存在默认拒绝（退出码 12），`--force` 覆盖。默认 `ZIP_STORED`，`--compress` 启用 DEFLATE。`--dry-run` 只报告不写盘。

```
$ mcasset export 1.20.1
正在生成清单：1.20.1（索引 5，来源 modpack-A）
已导出 11154 个文件，耗时 1.2 秒
输出：D:/work/1.20.1.zip（616.3 MB）

$ mcasset export
以当前工作区为源：1.20.1（11154 条，索引 5）
已导出 11154 个文件，耗时 1.1 秒
输出：D:/work/1.20.1.zip（616.3 MB）
```

`diff` 比较两个版本的清单；只给一个版本时，比较当前工作区与目标版本。工作区未显式给 `--only` / `--exclude` 时，按状态记录推断到 `assets/minecraft/` 下的单层子包（如 `textures`、`sounds`）与顶层文件，而不是拆到 `textures/block`；需要更精确时显式给 `--only textures/block`。差异不是错误，命令退出码为 0。

```
$ mcasset diff 1.18.1 1.18.2
比较：1.18.1（索引 1.18）→ 1.18.2（索引 1.18）
仅 1.18.1 有：0 个
仅 1.18.2 有：1 个
两侧同名但内容不同：73 个
两侧相同：9341 个
耗时 2.8 秒
注意：两个版本使用同一资源索引（1.18），索引资源相同；jar 内资源可能不同。
```

`verify` 只校验已缓存的清单，不重建。给出版本时检查该版本，省略版本时取当前工作区快照；`--total` 扫描全部清单缓存。它核对 objects 与 jar 条目的存在性和体积，不重算 SHA-1；引用缺失或无法校验时退出码 13，jar 无法打开仍是 8。清单缓存不记录仓库路径，`--total` 按当前配置的仓库校验，切换过仓库时可能把其他仓库的缓存报为缺失。

`status` 只读当前工作区的 `.mcasset/state.json`，报告快照版本、文件数、已修改与缺失；不读配置、扫描结果或清单缓存，也不访问仓库。有改动仍退出 0，默认每类列表显示 20 行，`--all` 显示全部。

`clean` 按状态记录逐条判定，删除未改动的文件与因删除而变空的目录，最后删除 `state.json` 与空的 `.mcasset/`。被改动过的文件默认保留并计入跳过，`--force` 才删除；用户自建文件与目录完全不碰。`--dry-run` 只报告不删任何东西。`.mcasset/` 删掉后该目录不再能增量检出，需要重新检出。

```
$ mcasset clean
清理快照：1.20.1（索引 5）
已删除 7835 个，强制删除 0 个，跳过 2 个，缺失 6 个
释放 628.9 MB，耗时 12.1 秒
注意：已删除 .mcasset/，该目录不再受本工具管理。
警告：2 个文件已被修改，未删除：
  assets/minecraft/textures/block/stone.png
  assets/minecraft/lang/zh_cn.json
如需删除，加 --force 重新执行。
```

## 文档

完整文档地图与权威层级见 [docs/README.md](docs/README.md)。常用的几份：

| 文件 | 内容 |
|---|---|
| [docs/acceptance.md](docs/acceptance.md) | 非功能判据与验收标准 |
| [docs/contract/](docs/contract/README.md) | 行为契约：术语、解析、数据模型、检出模型、命令规格、错误码 |
| [docs/decisions.md](docs/decisions.md) | 产品边界、设计决策、待决策与风险 |
| [docs/architecture.md](docs/architecture.md) | 模块分层、数据流、数据落点 |
| [docs/STATUS.md](docs/STATUS.md) | 最新一次任务的状态快照 |

## 技术约束

| 项 | 约束 |
|---|---|
| 语言 | Python 3.10+ |
| 项目管理 | `uv`；`src/` 布局；`pyproject.toml` 提供 `mcasset` 命令 |
| 依赖 | 运行时零第三方依赖（`zipfile` / `hashlib` / `json` / `argparse` 足够）；开发期用 `pytest`、`ruff`、`mypy`、`vulture` |
| 检查 | 提交与推送由 `.githooks/` 调用 `check/gate.py`；CI 跑同一脚本（矩阵：py3.10/3.13 × ubuntu/windows） |
| 平台 | Windows 优先，路径处理不硬编码分隔符；长路径不依赖系统设置（见 `docs/contract/compatibility.md`） |
| 仓库 | **只读**。任何写入 `.minecraft` 路径的实现都违反 NFR-01 |
| 退出码 | 见 `docs/contract/errors.md`。参数错误用 1，**不得**沿用 argparse 默认的 2（2 表示未配置/路径无效） |
| 输出 | 正常走 stdout，错误与警告走 stderr；错误为两段式（发生了什么 + 下一步做什么），不输出堆栈；非控制台（管道、重定向）统一 UTF-8 |
