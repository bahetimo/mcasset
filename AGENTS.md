# Repository Guide

mcasset 是一个命令行工具：从本地已安装的 Minecraft 版本中提取资源（纹理、模型、音效、语言文件），检出到工作目录，并支持在同一目录内增量切换版本；全程只读游戏仓库。

## 命令

| 命令 | 用途 |
|---|---|
| `uv sync` | 同步开发环境（Python 3.10，含 pytest、ruff、mypy、vulture） |
| `git config core.hooksPath .githooks` | 启用仓库自带的 git 钩子；每个克隆执行一次 |
| `./dev.sh [-at <名字>] <命令>` / `dev.cmd ...` | 运行 CLI；配置落在 `.var/mcasset`，工作目录切到 `.var/workspace/<名字>`（默认 `default`） |
| `uv run pytest -q` | 运行全部用例：`tests/` 是被测行为，`check/` 是代码检查 |
| `uv run python check/gate.py commit` | 提交前门禁：lint、格式、语义检查（钩子会自动调用） |
| `uv run python check/gate.py push` | 推送前门禁：再加类型、死代码、全量测试与逐提交 import |

`dev.sh` / `dev.cmd` 做三件事：解析 `-at`、切到 `.var/workspace/<名字>`、带 `--env-file .env` 运行 CLI；缺 `.env` 时直接报错。工作区一律是 `.var/workspace/` 下的同级目录，父目录本身不作工作区——否则 `-at` 建出的子目录会让默认工作区变成「非空且有陌生内容」，检出会被目录冲突挡下。`-at` 指定的目录必须已存在，`default` 由脚本创建。直接 `uv run mcasset` 不会加载 `.env`，会退回 `%APPDATA%/mcasset`。分发产物（wheel）只打包 `src/mcasset`，不含 `.env` 与这两个脚本。

CLI 自身的命令（`cfg` / `list` / `checkout`）及其参数、输出、退出码契约见 `docs/contract/commands/`。

## 文档记录规范

| 文件 | 内容 | 地位 |
|---|---|---|
| `docs/requirement.md` | 需求、非功能要求、约束、假设与风险、验收标准（AC-01～AC-25） | 验收的唯一来源（第 11 章） |
| `docs/contract/` | 行为契约：术语、解析规则、数据模型、检出模型、命令规格、错误码、兼容性 | 实现的唯一来源，清单见 `contract/README.md` |
| `docs/architecture.md` | 模块分层、数据流、数据落点、扩展点 | 架构说明 |

其余文档（`docs/decisions.md`、`docs/spec/`、`docs/note/`、`docs/STATUS.md`）的定位与阅读顺序见 [`docs/README.md`](docs/README.md)，不在这里重复。`ignore/` 是本地草稿，不进 git，也不得被契约文件引用。

- **改行为先改文档**：验收标准变化写进 `requirement.md` 第 11 章，行为契约变化写进 `docs/contract/` 的对应文件；代码里不出现契约未定义的行为。
- **任务规格不替代契约**：`docs/spec/` 只细化实现与记录决策；涉及契约变化时，先把改动回写 `docs/contract/` 或 `requirement.md`，再按规格实现；两者冲突以契约为准。
- **编号不复用**：FR / NFR / AC / D / NG / X / Q / R / A / S 的编号只增不重排，删除的编号留空；S 编号的分配与登记见 `docs/note/README.md` 的注册表。
- **引用写法**：跨文档引用小节用「文件名 + 小节标题」——标题必须是目标文件里真实存在的 `##`/`###` 标题，不写章节号；`docs/contract/` 内禁止用章节号互引；代码符号用 `路径::名字`；note 用 `S-xx` 引用。
- **注释不引用编号**：代码注释与 docstring 只说明这段代码做什么、为什么这样做，不写「见规格 x.y」「AC-xx」「NFR-xx」这类引用——契约一改它们就过期，代码本身不会；编号只出现在 `docs/` 与 `AGENTS.md`。
- **同步更新**：修改代码时一并更新受影响的 `README.md`、`AGENTS.md` 与对应 `docs/` 文档，不留下与实现矛盾的描述。
- **分层存放**：产品层面的待拍板项进 `requirement.md` 第 9 章；开发过程中的疑惑与猜想进 `docs/note/Active/`，两者不混。
- **STATUS.md 只留最新一次任务**：**任务以「当前任务的改动全部提交」为结束标志**；结束时整体重写并与任务改动一并提交，覆盖旧内容。固定五节「任务 / 开始前 / 变更说明 / 结束后 / 与规格/计划的偏差」，历史交给 `git log` 与 `docs/note/`。

## 版本管理

### 执行方式

- 规模或影响面较小的改动 / 修复（文案、局部缺陷、单文件小改等）不需要分析规划，直接实施并验证。
- 较大改动、跨文件重构、新功能或存在多种实现方向时，先进入分析规划、对齐方案，再实施。
- 对方向把握不定时，直接向用户提出具体问题，等待用户手动回复即可，不要自行假设。
- 无论是否分析规划，仍需遵守下文的验证、提交与版本管理约束。

### 约束

- 提交前门禁必须通过：`git config core.hooksPath .githooks` 之后由钩子自动跑 `check/gate.py commit`；推送前钩子再跑全量。门禁挡下时先修问题，不要用 `--no-verify` 绕过。
- 提交信息由 `commit-msg` 钩子校验：Conventional Commits 格式，标题之外必须有正文，标题不超过 72 字符。
- 对受影响的命令做一次手工冒烟（门禁只证明既有断言没坏，不证明新行为对）。
- **提交按最小改动原子拆分**：一个提交只完成一件可独立验证的事；功能、重构、文档、格式化不混在同一提交，跨模块的改动能独立成立就分别提交。已经提交的历史不追溯拆分。
- 不提交半成品、被注释掉的代码或临时调试输出。
- 不改写已推送的历史；仅在提交尚未推送时允许 `amend` / `squash`。
- 不提交 `ignore/`、`.venv/`、缓存与构建产物；暂存区内容必须与提交信息相符。
- 行为、契约与文档不一致时视为未完成，不得以「后续再补」为由提交。

### 流程

- 小改动直接在 `main` 上完成。
- 较大或需要试错的改动从 `main` 开短期分支（`feat/<主题>`、`fix/<主题>`），完成后合并回 `main`，合并即删除分支。
- 修改代码的同时同步更新受影响的文档（`README.md`、`AGENTS.md` 及对应的 `docs/` 文档）。
- 提交信息使用 Conventional Commits，类型前缀用英文、描述用中文。**标题之外必须有正文**：空一行后说明改了什么、为什么改、影响范围；正文不重复标题，纯文档改动也至少写一句：

```
<type>(<scope>): <中文描述>

<正文：改了什么、为什么；可分段或分条>
```

| type | 含义 |
|---|---|
| `feat` | 新功能 |
| `fix` | 缺陷修复 |
| `docs` | 文档 |
| `refactor` | 重构 |
| `style` | 样式与文案 |
| `chore` | 仓库维护 |
| `test` | 测试 |
| `perf` | 性能 |
| `build` | 构建与打包 |
| `ci` | CI 配置 |
| `revert` | 回滚 |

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

示例：

```
fix(cli): 修复命令带参数执行错误

分发子命令时把位置参数误当成开关，带参数执行会提前退出。
改为先解析子命令参数再分发，并补一条回归测试。
```

### 版本号

- 唯一来源是 `pyproject.toml` 的 `version`；`src/mcasset/__init__.py` 的 `__version__` 是它的镜像，发布时同步，不一致视为缺陷。
- 0.x 阶段（MVP 未通过全部验收）：功能与行为变化升次版本（`0.1.0` → `0.2.0`），缺陷修复升修订号（`0.1.0` → `0.1.1`）。
- MVP 的 AC 全部通过后升 `1.0.0`；此后遵循语义化版本：破坏性变更升主版本，兼容新增升次版本，修复升修订号。
- 版本号只在发布节点变更，不随每次提交变化；发布时在 `main` 上打 annotated tag `v<version>`。

## 架构

### 目录结构

```
src/mcasset/
  __init__.py    版本号镜像
  __main__.py    python -m mcasset
  errors.py      退出码常量与错误类型
  paths.py       路径与基础 IO：长路径前缀、原子写、流式哈希
  order.py       展示排序：自然序键（纯函数）
  text.py        展示文本规则：截断、体积、并列连接
  clock.py       时间戳
  jsonfile.py    JSON 读取、schema 拒绝、字段断言
  settings.py    全局配置：位置与 config.json
  cli/           命令层：参数解析、渲染、退出码
    __init__.py  main 与异常边界
    parser.py    子命令定义与中文报错
    dispatch.py  命令名 → 用例
    console.py   stdout / stderr 两条出口与事件重放
    commands/    cfg.py list.py checkout.py（参数 → 请求）
    render/      cfg.py list.py checkout.py（结果 → 文本）
  app/           用例层：编排与判定顺序
    __init__.py  Event、Aborted
    cfg.py       list.py       checkout.py
    steps.py     版本、实例、目录、索引漂移四步判定
  repo/          仓库访问层：扫描版本、读索引、读 jar 与 objects
    model.py     layout.py    index.py   scan.py
    read.py      resolve.py   store.py
  manifest/      清单层：生成、缓存与范围裁剪
    model.py     build.py     store.py   scope.py
  workspace/     工作区层：状态读写、目录判定、差异比对
    model.py     store.py     judge.py   plan.py
  materialize.py 执行层：空间检查、写入与删除
tests/
  conftest.py   公共夹具：把 MCASSET_HOME 指向临时目录
  helpers/      合成仓库工厂、快照工具
  golden/       12 份命令输出快照
  test_*.py     按模块划分的行为用例
check/
  gate.py       门禁入口：commit / push / ci / commit-msg
  kit.py        检查共用：收集源文件、解析 AST
  docs.py       文档引用检查：路径、符号、链接、标题、编号
  docformat.py  文档格式检查：note/spec/STATUS 骨架与状态、清单一致性
  test_*.py     结构、注释、常量、文档与版本检查，以及元测试
docs/
  README.md      文档地图与权威层级
  requirement.md  decisions.md  architecture.md  STATUS.md
  contract/      行为契约（清单见 contract/README.md）
  spec/  note/
```

### 简短说明

分四层：命令层只做解析与渲染；用例层承载编排与判定顺序（检出那条十一阶流水线在 `app/checkout.py`）；领域层里仓库访问层是唯一接触仓库的模块且只读，清单层把版本变成「路径 → 哈希」的映射，工作区层负责状态与差异比对，执行层是唯一同时读仓库、写工作区的模块；基础层提供 IO 原语与展示规则，不导入任何上层。

所有文件访问统一走 `paths.py`，长路径不依赖系统设置。全局数据放 `MCASSET_HOME`，快照状态放工作区 `.mcasset/`。

分层是硬约束，不是描述：`check/test_architecture.py` 按导入关系与单文件行数检查，规则见下面的「结构约束」。当前进度：三条命令均已可用。

完整架构说明见 `docs/architecture.md`。


## 约束

- 测试框架 `pytest`；`tests/` 放行为用例，`check/` 放代码检查，两者靠 `gate` 标记区分。
- 检查逻辑写成「输入根目录，返回违规列表」的函数放在 `check/` 下（代码类在 `kit.py`，引用类在 `docs.py`，格式类在 `docformat.py`），`check/test_gate_self.py`、`check/test_docs_self.py` 与 `check/test_docformat_self.py` 用构造样本验证每条检查确实会失败——检查本身没有鉴别力时，全绿等于没检查。
- 核心是**合成仓库工厂**：在临时目录造出 `versions/<实例>/<实例>.json`、`versions/<实例>/<实例>.jar`（`zipfile` 写几个小文件）、`assets/indexes/<id>.json`、`assets/objects/<xx>/<hash>`。
- 必须覆盖：版本号优先级、索引三级回退、输入歧义、实例一致性与 `reason`、增量四类计数、范围限定（声明式：范围外未改动的文件随之移除，被改动文件保留并计入跳过）、目录冲突、`stat` 短路的三种分支、清单失效重建。
- 真实仓库只用于手工验收（需求 11.1 的 AC），不进测试套件、不进仓库。
- 语言、依赖、平台、仓库只读、退出码、输出流等技术约束见 `README.md` 的「技术约束」。

结构约束（约束仓库结构，不参与产品验收——验收判据仍在 `docs/requirement.md` 第 11 章。判据由 `check/test_architecture.py` 检查）：

- **依赖方向**：`cli/` 不导入 `repo`、`manifest`、`workspace`、`materialize`；`app/` 不导入 `argparse` 与 `cli/`；`manifest/` 可导入 `repo/`，反向与横向均不允许；`workspace/` 不导入 `repo/`、`manifest/`；`materialize` 只导入 `repo/` 与 `workspace/`。逐条见 `docs/spec/archive/module-layout.md` 的「目标结构与依赖方向」（归档规格，逐模块表在那里）。
- **单文件规模**：`src/mcasset/` 下每个 `.py` 不超过 250 行。
- **封装边界**：不导入别的模块的下划线名字，同包内也算——名字带下划线就是实现细节，被两个模块共用就该改成公开名字。
- **输出边界**：`cli/commands/` 下不直接 `print`，输出经 `console` 分流，才能保证流与前缀唯一。
- **变更局部性**：新增一条命令只新增文件（`app/<命令>.py`、`cli/render/<命令>.py`，parser 注册一处），不修改既有命令的 `app/` 与 `render/` 文件。
