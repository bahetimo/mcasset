# 架构

> 行为契约以 [`docs/contract/`](contract/README.md) 为准，验收以 [`docs/requirement.md`](requirement.md) 为准。
> 本文解释模块划分、数据流与数据落点，不重复定义命令行为。

## 1. 分层

| 层 | 模块 | 职责 | 接触仓库 |
|---|---|---|---|
| 命令层 | `cli/` | 解析参数、渲染结果、决定退出码 | 否 |
| 用例层 | `app/` | 编排与判定顺序：先做什么、再做什么 | 否（经领域层） |
| 领域层 | `repo/`、`manifest/`、`workspace/`、`materialize` | 仓库读取、清单生成与缓存、工作区状态与差异、物化写入 | `repo/` 只读 |
| 基础 | `paths`、`errors`、`order`、`text`、`clock`、`jsonfile`、`settings` | IO 原语、展示规则、JSON 读取、全局配置 | 否 |

**边界**：`repo/` 是唯一接触仓库的模块，且只允许读操作。任何写入 `.minecraft` 路径的代码都违反 NFR-01。

**依赖方向**（由 `tests/test_architecture.py` 检查）：

- `cli/` 只依赖 `app/` 与基础层，不导入 `repo`、`manifest`、`workspace`、`materialize`。
- `app/` 不导入 `argparse`，也不导入 `cli/`。
- `manifest/` 可导入 `repo/`；`workspace/` 与 `repo/`、`manifest/` 互不依赖；`materialize` 只导入 `repo/` 与 `workspace/`。
- 基础层不导入任何上层。

`materialize` 是唯一同时「读仓库」与「写工作区」的模块：命令层只解析渲染、工作区层不接触仓库、仓库层只读仓库，三者之间没有别的落点。

**为什么有用例层**：检出是一条十一阶的流水线（配置 → 版本 → 实例 → 目录 → 索引 → 清单 → 范围 → 计划 → 空间 → 执行 → 状态），顺序本身是契约。把它放在命令层，`export`、`verify` 想复用「取清单」「解析版本」就只能去 import 一个带下划线的函数；放在 `app/`，命令层退化成「参数 → 请求 → 结果 → 文本」。

## 2. 数据落点

| 路径 | 内容 | 生命周期 |
|---|---|---|
| `<MCASSET_HOME>/config.json` | 仓库绝对路径 | 跨目录复用，`cfg` 写入 |
| `<MCASSET_HOME>/repo-scan.json` | 版本、索引、实例与一致性结论 | 每次 `cfg` 覆盖 |
| `<MCASSET_HOME>/manifests/<version>.json` | 清单缓存 | 按 jar 体积与 mtime 失效 |
| `<workspace>/.mcasset/state.json` | 当前快照记录 | 随目录走，删除即放弃增量 |

`MCASSET_HOME` 默认 `%APPDATA%/mcasset`，可被同名环境变量覆盖。前两份是全局文件：`config.json` 由 `settings` 管；`repo-scan.json` 的字段由仓库域定义，读写跟着数据走，放在 `repo/store.py`。

## 3. 数据流

### cfg

`cli` → `app`（校验结构、扫描 `versions/`、解析索引、比对多实例 jar）→ `settings`／`repo`（写两份全局文件）→ `cli` 渲染摘要与警告。

索引解析失败不阻断扫描：记 `index: null`，该版本仍入库并输出警告；只有全部版本都解析失败才以退出码 5 结束，且此时不写任何文件——警告先于错误出现，由用例层随失败一并交出。

索引按 [`contract/resolution.md`](contract/resolution.md) 的「索引定位与回退」三级候选（`assetIndex.id` → `assets` → 版本号主次段）顺序尝试，命中即止；全部失败时 `index_error` 记录已尝试的文件名，按顺序去重。第 3 级只接受严格的 `X.Y.Z`，快照版本与两段版本号不回退。

### list

`cli` → `app`（读 `repo-scan.json`、按「索引 → 版本」自然序排序）→ `cli` 渲染表格或分组，再按聚合结果追加注意行。`--json` 复用同一排序且不截断。不实时扫描仓库。

### checkout

`cli`（参数 → `Request`）→ `app` → `settings`（配置）→ `repo`（扫描结果、版本 json、索引）→ `workspace`（读状态、判目录）→ `manifest`（命中缓存则复用，否则经 `repo` 读 jar 与索引生成）→ `workspace`（按 `stat` 短路判定改动，算出八类动作）→ `materialize`（空间检查 → 写 → 删）→ `workspace`（最后原子写状态）→ `cli` 渲染结果。

判定顺序固定为「配置 → 版本 → 实例 → 目录 → 索引 → 清单 → 范围 → 计划 → 空间 → 执行」。目录冲突排在清单生成之前：清单要读整份 jar，先判目录可以避免白算几秒后才报错。范围参数的报错反而排在清单之后——先算出「能检出什么」，再判断参数。

写入顺序固定为「文件 → 删除 → 状态」，状态最后写，保证中断后不出现「状态说 A、磁盘是半 B」。`.mcasset/` 目录在写第一个文件之前创建，作为「本工具占用此目录」的凭据，让被终止的首次检出可以续跑。

`--dry-run` 走完前九步后停止，不写清单缓存与状态、不建 `.mcasset/`。

**输出顺序由数据保证**：进度与警告在流水线中间产生，用例层把它们记成有序事件，命令层按序重放。「清单提示在摘要之前」「范围参数报错在清单提示之后」这类顺序因此不依赖语句位置，改写渲染不会悄悄挪动它们。

## 4. 目录布局

```
src/mcasset/
  __init__.py    版本号镜像
  __main__.py    python -m mcasset
  errors.py      退出码与 McassetError
  paths.py       路径与基础 IO（长路径、原子写、流式哈希）
  order.py       展示排序（自然序）
  text.py        截断、体积、并列连接
  clock.py       时间戳
  jsonfile.py    JSON 读取、schema 拒绝、字段断言
  settings.py    全局配置：位置与 config.json
  cli/
    __init__.py  异常边界与退出码
    parser.py    子命令定义与中文报错
    dispatch.py  命令名 → 用例
    console.py   两条输出出口与事件重放
    commands/    cfg.py list.py checkout.py（参数 → 请求）
    render/      cfg.py list.py checkout.py（结果 → 文本）
  app/
    __init__.py  Event、Aborted
    cfg.py       list.py       checkout.py
    steps.py     版本、实例、目录、索引漂移四步判定
  repo/
    model.py     版本记录与扫描结果
    layout.py    目录约定与路径推导
    index.py     索引回退、版本 json、输入解析
    scan.py      结构校验与实例一致性
    read.py      索引条目、objects、jar
    resolve.py   用户输入 → 版本号
    store.py     repo-scan.json
  manifest/
    model.py     Entry、Manifest
    build.py     生成
    store.py     缓存与失效判定
    scope.py     --only / --exclude
  workspace/
    model.py     Record、State、Plan
    store.py     state.json
    judge.py     目录状态与改动判定
    plan.py      八类计划与下一份状态
  materialize.py 空间检查、写入、删除、占用标记
tests/
  conftest.py    公共夹具（MCASSET_HOME 隔离）
  helpers/       合成仓库工厂、快照工具
  golden/        12 份命令输出快照
  test_*.py      按模块划分的行为用例
check/
  gate.py        门禁入口：commit / push / ci / commit-msg
  kit.py         检查共用：收集源文件、解析 AST、抽文档引用
  test_*.py      结构、注释、常量、文档与版本检查，以及验证检查本身的元测试
docs/
  requirement.md  decisions.md  architecture.md  STATUS.md
  contract/  spec/  note/
```

## 5. 扩展点

MVP 不实现，但数据模型已留位，避免后续改格式：

| 预留 | 用途 |
|---|---|
| 四处 `schema` 字段 | 格式升级；高版本必须拒绝而非降级（见 [`contract/data-model.md`](contract/data-model.md) 的「schema 兼容规则」） |
| 清单条目的 `from` | 后续可扩 `mod`（从 mod jar 取） |
| 状态记录的 `repo` | 校验快照与仓库的绑定 |
| 状态记录的 `mtime_ns` | 后续 `status` 可直接统计被修改文件数 |

不预留命令级空壳：`export` / `diff` / `verify` / `status` / `clean` 在实现时才注册入口。届时的挂点是 `app/`——`export`、`verify` 复用 `app.checkout` 的清单获取与 `app.steps` 的版本解析，不需要改既有命令。

## 6. 现状

| 部分 | 状态 |
|---|---|
| 入口、退出码常量、错误渲染 | 已实现 |
| `paths` 长路径、原子写、流式读写与哈希、卷剩余空间 | 已实现 |
| `order` 自然序、`text` 截断与体积 | 已实现 |
| `jsonfile` 四份文件的统一校验 | 已实现 |
| `settings` 读写、schema 10、损坏 11 | 已实现 |
| `cfg`：结构校验、版本号来源、索引回退、实例排序与一致性 | 已实现 |
| `list`：自然序、表格、分组、JSON、截断与注意行 | 已实现 |
| `checkout`：解析、清单、范围、八类计划、空间检查、三阶段落盘、状态 | 已实现 |
| 测试与检查 | `tests/` 的行为用例 + `check/` 的代码检查与元测试；总数由 `pytest --collect-only -q` 统计，不写死 |
