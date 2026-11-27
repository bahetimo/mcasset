# Repository Guide

mcasset 是一个命令行工具：从本地已安装的 Minecraft 版本中提取资源（纹理、模型、音效、语言文件），检出到工作目录，并支持在同一目录内增量切换版本；全程只读游戏仓库。

## 命令

| 命令 | 用途 |
|---|---|
| `uv sync` | 同步开发环境（Python 3.10，含 pytest） |
| `./dev.sh <命令>` / `dev.cmd <命令>` | 运行 CLI；内部带 `--env-file .env`，配置落在 `.var/mcasset` |
| `uv run pytest -q` | 运行测试（夹具自带 `MCASSET_HOME` 隔离，不依赖 `.env`） |

`dev.sh` / `dev.cmd` 只做两件事：`cd` 到仓库根、`uv run --env-file .env mcasset "$@"`；缺 `.env` 时直接报错。直接 `uv run mcasset` 不会加载 `.env`，会退回 `%APPDATA%/mcasset`。分发产物（wheel）只打包 `src/mcasset`，不含 `.env` 与这两个脚本。

CLI 自身的命令（`cfg` / `list` / `checkout`）及其参数、输出、退出码契约见 `docs/specification.md`。

## 文档记录规范

| 文件 | 内容 | 地位 |
|---|---|---|
| `docs/requirement.md` | 需求、非功能要求、约束、风险、验收标准（AC-01～AC-16）、决策记录（D-01～D-11） | 验收的唯一来源 |
| `docs/specification.md` | MVP 行为契约：数据模型、解析规则、命令规格、退出码、消息规范 | 实现的唯一来源 |
| `docs/architecture.md` | 模块分层、数据流、数据落点、扩展点 | 架构说明 |
| `docs/STATUS.md` | 最新一次任务的状态快照：开始前/结束后的工作区状态与本任务变更说明 | 临时快照，不累积历史 |
| `docs/spec/` | 任务级实现规格：把权威契约细化到可实现、可测试的程度，记录本轮决策与待回写项 | 任务记录，不替代上位契约 |
| `docs/note/` | 未解决的问题、疑惑、架构猜想、待验证想法 | 过程记录，规则见 `docs/note/README.md` |
| `ignore/` | 本地草稿与研究笔记 | 不进 git，不得被两份权威文档引用 |

- **改行为先改文档**：验收标准变化写进 `requirement.md`，行为契约变化写进 `specification.md`；代码里不出现文档未定义的行为。
- **任务规格不替代权威契约**：`docs/spec/` 只细化实现与记录决策；涉及契约变化时，先把改动回写 `requirement.md` / `specification.md`，再按规格实现；两者冲突以权威文档为准。
- **编号不复用**：FR / NFR / AC / D / NG / X / Q / R / A 的编号只增不重排，删除的编号留空。
- **注释不引用编号**：代码注释与 docstring 只说明这段代码做什么、为什么这样做，不写「见规格 x.y」「AC-xx」「NFR-xx」这类引用——契约一改它们就过期，代码本身不会；编号只出现在 `docs/` 与 `AGENTS.md`。
- **同步更新**：修改代码时一并更新受影响的 `README.md`、`AGENTS.md` 与对应 `docs/` 文档，不留下与实现矛盾的描述。
- **分层存放**：产品层面的待拍板项进 `requirement.md` 第 10 章；开发过程中的疑惑与猜想进 `docs/note/Active/`，两者不混。
- **STATUS.md 只留最新一次任务**：**任务以「当前任务的改动全部提交」为结束标志**；结束时整体重写并与任务改动一并提交，覆盖旧内容。固定四节「任务 / 开始前 / 变更说明 / 结束后」，历史交给 `git log` 与 `docs/note/`。

## 版本管理

### 执行方式

- 规模或影响面较小的改动 / 修复（文案、局部缺陷、单文件小改等）不需要分析规划，直接实施并验证。
- 较大改动、跨文件重构、新功能或存在多种实现方向时，先进入分析规划、对齐方案，再实施。
- 对方向把握不定时，直接向用户提出具体问题，等待用户手动回复即可，不要自行假设。
- 无论是否分析规划，仍需遵守下文的验证、提交与版本管理约束。

### 约束

- 提交前必须本地通过 `uv run pytest -q`，并对受影响的命令做一次手工冒烟。
- **提交按最小改动原子拆分**：一个提交只完成一件可独立验证的事；功能、重构、文档、格式化不混在同一提交，跨模块的改动能独立成立就分别提交。已经提交的历史不追溯拆分。
- 不提交半成品、被注释掉的代码或临时调试输出。
- 不改写已推送的历史；仅在提交尚未推送时允许 `amend` / `squash`。
- 不提交 `ignore/`、`.venv/`、缓存与构建产物；暂存区内容必须与提交信息相符。
- 行为、契约与文档不一致时视为未完成，不得以「后续再补」为由提交。

### 流程

- 小改动直接在 `main` 上完成。
- 较大或需要试错的改动从 `main` 开短期分支（`feat/<主题>`、`fix/<主题>`），完成后合并回 `main`，合并即删除分支。
- 修改代码的同时同步更新受影响的文档（`README.md`、`AGENTS.md` 及对应的 `docs/` 文档）。
- 提交信息使用 Conventional Commits，类型前缀用英文、描述用中文：

```
<type>(<scope>): <中文描述>
```

| type | 含义 |
|---|---|
| `feat` | 新功能 |
| `fix` | 缺陷修复 |
| `docs` | 文档 |
| `refactor` | 重构 |
| `style` | 样式与文案 |
| `chore` | 仓库维护 |

| scope | 覆盖范围 |
|---|---|
| `cli` | 命令层：参数、输出、退出码 |
| `repo` | 仓库访问层：扫描、索引、jar 与 objects |
| `manifest` | 清单层：清单生成与缓存 |
| `workspace` | 工作区层：状态读写、差异比对 |
| `config` | 全局配置与扫描结果 |
| `errors` | 退出码与错误消息 |
| `docs` | 文档与规范 |
| `deps` | 依赖与工程配置 |
| `release` | 版本号与发布 |

纯文档改动省略 scope，直接写 `docs: <中文描述>`，避免 `docs(docs)` 这类重复；其余情况尽量带上能缩小范围的 scope。

示例：`fix(cli): 修复命令带参数执行错误`

### 版本号

- 唯一来源是 `pyproject.toml` 的 `version`；`src/mcasset/__init__.py` 的 `__version__` 是它的镜像，发布时同步，不一致视为缺陷。
- 0.x 阶段（MVP 未通过全部验收）：功能与行为变化升次版本（`0.1.0` → `0.2.0`），缺陷修复升修订号（`0.1.0` → `0.1.1`）。
- MVP 的 AC 全部通过后升 `1.0.0`；此后遵循语义化版本：破坏性变更升主版本，兼容新增升次版本，修复升修订号。
- 版本号只在发布节点变更，不随每次提交变化；发布时在 `main` 上打 annotated tag `v<version>`。

## 架构

### 目录结构

```
src/mcasset/
  __init__.py   版本号镜像
  __main__.py   python -m mcasset
  cli.py        命令层：参数解析、输出组织、退出码
  paths.py      路径与基础 IO：长路径前缀、原子写、流式哈希
  order.py      展示排序：自然序键（纯函数）
  config.py     全局文件：config.json、repo-scan.json
  manifest.py   清单层：生成与缓存清单，解析版本与索引
  repo.py       仓库访问层：扫描版本、读索引、读 jar 与 objects
  workspace.py  工作区层：状态读写、差异比对
  errors.py     退出码常量与错误类型
tests/
  conftest.py   公共夹具：把 MCASSET_HOME 指向临时目录
  helpers/      合成仓库工厂
  test_*.py     按模块划分的测试
docs/
  requirement.md  specification.md  architecture.md  STATUS.md
  spec/  note/
```

### 简短说明

分四层：命令层只做解析与渲染；仓库访问层是唯一接触仓库的模块且只读；清单层把版本变成「路径 → 哈希」的映射；工作区层负责状态与差异比对。所有文件访问统一走 `paths.py`，长路径不依赖系统设置。全局数据放 `MCASSET_HOME`，快照状态放工作区 `.mcasset/`。当前进度：`cfg` 与 `list` 可用（索引按三级候选回退），`checkout` 未实现。

完整架构说明见 `docs/architecture.md`。

## 约束

- 测试框架 `pytest`。
- 核心是**合成仓库工厂**：在临时目录造出 `versions/<实例>/<实例>.json`、`versions/<实例>/<实例>.jar`（`zipfile` 写几个小文件）、`assets/indexes/<id>.json`、`assets/objects/<xx>/<hash>`。
- 必须覆盖：版本号优先级、索引四级回退、输入歧义、实例一致性与 `reason`、增量四类计数、范围限定（含「范围外不删」）、目录冲突、`stat` 短路的三种分支、清单失效重建。
- 真实仓库只用于手工验收（需求 12.1 的 AC），不进测试套件、不进仓库。
- 语言、依赖、平台、仓库只读、退出码、输出流等技术约束见 `README.md` 的「技术约束」。
