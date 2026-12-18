# 架构

> 行为契约以 [`docs/contract/`](contract/README.md) 为准，验收以 [`docs/acceptance.md`](acceptance.md) 为准。
> 本文解释模块划分、数据流与数据落点，不重复定义命令行为。

## 1. 分层

| 层 | 模块 | 职责 | 接触仓库 |
|---|---|---|---|
| 命令层 | `cli/` | 解析参数、渲染结果、决定退出码 | 否 |
| 用例层 | `app/` | 编排与判定顺序：先做什么、再做什么 | 否（经领域层） |
| 领域层 | `repo/`、`manifest/`、`workspace/`、`materialize` | 仓库读取、清单生成与缓存、工作区状态与差异、物化写入 | `repo/` 只读 |
| 基础 | `paths`、`walk`、`pathsafety`、`errors`、`order`、`text`、`clock`、`jsonfile`、`settings`、`progress` | IO 原语、目录遍历、路径安全、展示规则、JSON 读取、全局配置、进度事件 | 否 |

**边界**：`repo/` 是唯一接触仓库的模块，且只允许读操作。任何写入 `.minecraft` 路径的代码都违反 NFR-01。

**依赖方向**：这是硬约束，规则见 [`AGENTS.md`](../AGENTS.md) 的「约束」；本节只解释为什么这样分层。

`materialize` 是唯一同时「读仓库」与「写工作区」的模块：命令层只解析渲染、工作区层不接触仓库、仓库层只读仓库，三者之间没有别的落点。

**为什么有用例层**：检出是一条十一阶的流水线（配置 → 版本 → 实例 → 目录 → 索引 → 清单 → 范围 → 计划 → 空间 → 执行 → 状态），顺序本身是契约。把它放在命令层，`export`、`verify` 想复用「取清单」「解析版本」就只能去 import 一个带下划线的函数；放在 `app/`，命令层退化成「参数 → 请求 → 结果 → 文本」。`export` 落地后，共用部分抽到 `app/source.py` 与 `cli/render/common.py`，两个命令各自只保留自己的编排与渲染。

## 2. 数据落点

| 路径 | 内容 | 生命周期 |
|---|---|---|
| `<MCASSET_HOME>/config.json` | 仓库绝对路径 | 跨目录复用，`cfg` 写入 |
| `<MCASSET_HOME>/repo-scan.json` | 版本、索引、实例与一致性结论 | 每次 `cfg` 覆盖 |
| `<MCASSET_HOME>/manifests/<version>.json` | 清单缓存 | 按 jar 体积与 mtime 失效 |
| `<workspace>/.mcasset/state.json` | 当前快照记录（含最后一次成功检出的规范化范围 `scope`） | 随目录走，删除即放弃增量 |
| `<workspace>/<version>.zip` 或 `--output` 指定路径 | 导出产物 | 由 `export` 写入，覆盖需 `--force` |

`MCASSET_HOME` 可被同名环境变量覆盖；未设置时 Windows 默认 `%APPDATA%/mcasset`（`APPDATA` 缺失退回 `~/mcasset`），macOS 默认 `~/Library/Application Support/mcasset`，其它平台默认 `~/mcasset`。前两份是全局文件：`config.json` 由 `settings` 管；`repo-scan.json` 的字段由仓库域定义，读写跟着数据走，放在 `repo/store.py`。

## 3. 数据流

### cfg

`cli` → `app`（校验结构、扫描 `versions/`、解析索引、比对多实例 jar）→ `settings`／`repo`（写两份全局文件）→ `cli` 渲染摘要与警告。

索引解析失败不阻断扫描：记 `index: null`，该版本仍入库并输出警告；只有全部版本都解析失败才以退出码 5 结束，且此时不写任何文件——警告先于错误出现，由用例层随失败一并交出。

索引按 [`contract/resolution.md`](contract/resolution.md) 的「索引定位与回退」三级候选（`assetIndex.id` → `assets` → 版本号主次段）顺序尝试，命中即止；全部失败时 `index_error` 记录已尝试的文件名，按顺序去重。第 3 级只接受严格的 `X.Y.Z`，快照版本与两段版本号不回退。

### list

`cli` → `app`（读 `repo-scan.json`、按「索引 → 版本」自然序排序）→ `cli` 渲染表格或分组，再按聚合结果追加注意行。`--json` 复用同一排序且不截断。不实时扫描仓库。

### checkout

`cli`（参数 → `Request`）→ `app` → `settings`（配置）→ `repo`（扫描结果、版本 json、索引）→ `workspace`（读状态、校验状态路径、判目录）→ `manifest`（命中缓存则复用，否则经 `repo` 读 jar 与索引生成）→ `workspace`（范围与目标路径校验、按 `stat` 短路判定改动，算出八类动作）→ `materialize`（链接包含 → 空间检查 → 写 → 删 → 沿父链删空目录）→ `app`（必要时经 `workspace.prune` 做一次遗留空目录扫描）→ `workspace`（最后原子写状态，`empty_dirs_pruned` 置为 `true`）→ `cli` 渲染结果。

判定顺序固定为「配置 → 版本 → 实例 → 状态校验 → 目录 → 索引 → 清单 → 范围 → 目标校验 → 计划 → 链接包含 → 空间 → 执行」。目录冲突排在清单生成之前：清单要读整份 jar，先判目录可以避免白算几秒后才报错。范围参数的报错反而排在清单之后——先算出「能检出什么」，再判断参数。路径校验与链接包含排在空间检查与 `.mcasset/` 标记之前，失败时不写文件、不建标记。

写入顺序固定为「文件 → 确认删除文件 → 删除空目录 → 状态」，状态最后写，保证中断后不出现「状态说 A、磁盘是半 B」。`.mcasset/` 目录在写第一个文件之前创建，作为「本工具占用此目录」的凭据，让被终止的首次检出可以续跑。空目录候选来自 `Plan.removes ∪ Plan.drops` 的祖先，不递归扫描；遗留空目录扫描只在升级后的第一次检出或用 `--adopt` 接管非空目录时执行，不跟随链接。

`--dry-run` 走完判定、路径校验与链接包含后停止，不写清单缓存与状态、不建 `.mcasset/`。

**输出顺序由数据保证**：进度与警告在流水线中间产生，用例层把它们记成有序事件，命令层按序重放。「清单提示在摘要之前」「范围参数报错在清单提示之后」这类顺序因此不依赖语句位置，改写渲染不会悄悄挪动它们。

### export

两种源共用同一条「判定 → 路径安全 → 空间 → 写入」的后半段，前半段按版本是否存在分派：

- **仓库源**：`cli` → `app` → `settings`（配置）→ `repo`（扫描、版本、实例、索引）→ `export_paths`（输出路径、已存在拒绝、仓库内与清单缓存重合）→ `manifest`（命中缓存则复用，否则经 `repo` 生成）→ `manifest.Scope` → `export_paths`（条目路径字面校验、与目标重合、空间）→ `materialize.export_zip` → `cli`。
- **工作区源**：`cli` → `app` → `workspace.load_state`（无状态即拒绝）→ `export_paths`（输出路径、已存在拒绝、与状态记录重合）→ `manifest.Scope` → `workspace.physical` 逐条判改动与缺失 → `export_paths`（路径安全、空间）→ `materialize.export_zip`（源是工作区文件）→ `cli`。

判定顺序固定为「配置 → 版本 → 实例 → 索引 → 输出 → 清单 → 范围 → 路径安全 → 空间 → 写入」。输出已存在排在清单之前：打包一份大 jar 前先拒绝，避免白算。工作区源拒绝 `--instance` 与 `--rebuild`，它们只对仓库源有意义。

`materialize.export_zip` 先写 `<output>.part`，成功后 `os.replace`，失败清理临时文件；条目按路径排序、时间戳固定为 1980-01-01，保证同一份输入产出字节一致的 ZIP。压缩方式默认 `ZIP_STORED`，`--compress` 切 `ZIP_DEFLATED`。

### diff

两种模式共用「配置 → 版本 → 实例 → 索引 → 清单」的前半段，后半段按输入形态分派：

- **两版本模式**：`cli` → `app.diff` → `settings`（配置）→ `repo`（扫描、版本、实例、索引）→ `source.obtain_manifest` A、B → `manifest.Scope` → `manifest.compare` → `app.diff_hints` → `cli`。不读、不写 `.mcasset/`。
- **工作区模式**：`cli` → `app.diff` → `settings`（配置）→ `workspace.load_state`（无状态即拒绝）→ `workspace.classify` / `steps.guard_dir`（仓库一致性）→ `repo`（扫描、目标版本、实例、索引）→ `source.obtain_manifest` 目标 → 显式范围时 `manifest.Scope`，否则 `workspace.ranges.infer_subpackages` / `clip_target` → `workspace.ranges.scan_disk` → `workspace.compare` → `app.diff_hints` → `cli`。

工作区模式的分类由 `workspace.compare` 合并「目标清单、状态记录、磁盘现状」三个集合；磁盘路径按 `match_key` 与目标 / 状态对齐，输出保留目标或状态中的原串。判定只看路径与清单 SHA-1，已改动 / 无记录文件不读内容。清单缓存是唯一写入，工作区状态与资源文件保持只读。

`app.diff` 只编排与组装 `DiffResult`；`manifest.compare` 是纯清单比较，`workspace.ranges` 只碰工作区路径，`workspace.compare` 只碰工作区状态与磁盘，`cli.render.diff` 只做文本排版。1.13 提示由 `app.diff_hints` 从两侧差异集合生成，不在渲染层推断。

### verify

三种形态共用「读清单 → 核对引用 → 渲染」的后半段，前半段按输入分派：

- **给出版本**：`cli` → `app.verify` → `settings`（配置）→ `repo`（扫描、版本）→ `manifest.load(cache_path)` → `manifest.verify.verify` → `cli`。
- **省略版本**：`cli` → `app.verify` → `workspace.load_state`（取快照版本与仓库）→ `manifest.load(state.version)` → `manifest.verify.verify` → `cli`；不读配置、不扫描仓库。
- **`--total`**：`cli` → `app.verify` → `settings`（配置）→ 遍历 `manifest.manifest_dir()` 的 JSON 缓存 → 逐份 `manifest.load` / `manifest.verify.verify` → 按版本自然序汇总 → `cli`。

`manifest.verify` 只做单份清单的引用核对：objects 用 `repo.object_path` 检查存在与体积，jar 条目用 `repo.open_jar` 的成员表检查存在与未压缩体积；jar 不存在时该份的 jar 条目全部计「无法校验」，objects 仍核对。清单过期与索引漂移由 `app.verify` 在核对后追加为警告，不影响退出码。单份读取失败按退出码 8、10、11 中止；`--total` 把失败记进该份结果、继续其余，最后按退出码 10、11、8、13、0 的优先级汇总。

### status

`cli` → `app.status` → `workspace.load_state(root)` → `workspace.audit.audit(state, root)` → `cli`。`audit` 对状态记录逐条调用 `workspace.physical`，只收集「已修改」与「缺失」，忽略元数据刷新返回的记录；不扫描目录、不读仓库、不写状态。`app.status` 只负责无状态时的两种退出码 1 消息（无 `.mcasset/` 与有目录无 `state.json`），统计本身留在 `workspace.audit`。检出范围行直接取 `state.scope`（旧状态缺失显示「未记录」），不推断、不访问磁盘。

### clean

`cli` → `app.clean` → `workspace.load_state(root)`（无 `.mcasset/` 即退出 1，有目录无 `state.json` 走残留分支）→ `workspace.invalid_paths`（任一非法即退出 11，一个文件都不删）→ `workspace.clean.classify`（逐条「存在 → 是目录 → 改动判定」，四类互斥）→ `workspace.clean.check_containment`（标记路径与要删路径的链接包含，失败退出 11）→ `workspace.clean.execute`（删文件 → 沿父链删空目录）→ `workspace.clean.remove_marker`（先 `state.json`、再空的 `.mcasset/`）→ `cli`。

路径校验排在任何删除之前：`clean` 不可逆，不能删到一半才发现某条记录指向工作区之外。状态最后删：它是「哪些文件是工具写的」唯一凭据，中途失败后凭据还在，重跑时已删条目按「缺失」跳过、接着清。判定不读配置、扫描结果或清单缓存，也不访问仓库——仓库被移走或配置被改之后仍应能清理手上的工作区。`--dry-run` 走完整条判定与标记预测，不执行任何删除。

### menu

`cli.dispatch`（无参数且标准输入是终端，或显式 `menu`）→ `cli.menu.start` → `app.cfg.current()` 检查配置与仓库（缺配置就经 `menu_item.run_once` 调一次 `cfg`）→ `menu_workspace.select`（默认启动目录，`e` 用当前工作区作默认值；先查与仓库重叠、再查是否等于可执行文件所在目录，命中即确认）→ `os.chdir` 到工作区（退出时恢复启动目录）→ `_loop` 打印菜单并读编号。

每条命令由 `menu_item.run_item` 收束：`menu_check.refresh()` 重读扫描结果 → 逐字段 `console.ask` + `menu_check.check`（版本走 `app.steps.resolve_version`、实例走 `app.steps.pick_instance`、范围走 `app.source.parse_scope_arg`、仓库路径走 `paths.is_dir`）→ 一行附加选项经 `menu_spec.split_options` 切分 → `menu_spec.build_argv` 组装 → 危险操作先 `将执行：…` 再确认 → `boundary.guard` 执行并把退出码记入 `session.last`。落在 `RETRY_CODES` 的失败问 `参数可调整后重试？(Y/n)：`，默认按上次输入重来。菜单自身不判断业务规则：索引、空间、目录冲突、引用缺失都由命令报告。

### 实时进度

`checkout` / `export` / `clean` / `verify` 的命令入口按参数与 stderr 状态创建渲染器（`cli/progress.py`），把可调用对象作为可选回调交给用例层；用例层透传到 `materialize.apply`、`materialize.export_zip`、`workspace.clean.execute` 与 `manifest.verify.verify` 的实际执行循环。基础模块 `progress` 定义事件与阶段累计器，领域层只上报计数、字节与路径，不写屏；回调为空或阶段无项目时一律是空操作。纯计算阶段（清单生成、计划、归类等）与 `--dry-run` 不回调，命令返回前由 `try/finally` 关闭渲染器并清除进度条。

## 4. 目录布局

```
src/mcasset/
  __init__.py    版本号镜像
  __main__.py    命令行入口 python -m mcasset
  errors.py      退出码与 McassetError
  paths.py       路径与基础 IO（长路径、原子写、流式哈希、链接判定）
  walk.py        目录遍历：跟随链接的文件枚举与不跟随链接的目录枚举
  pathsafety.py  路径字面规则与链接包含
  order.py       展示排序（自然序）
  text.py        截断、体积、并列连接
  clock.py       时间戳
  jsonfile.py    读取 JSON、拒绝 schema、断言字段
  settings.py    全局配置：位置与 config.json
  progress.py    进度事件与阶段累计，供各层上报、命令层渲染
  cli/
    __init__.py  异常边界、退出码与冻结入口
    boundary.py  异常边界：guard 与 report 把异常折算成退出码
    parser.py    子命令定义与中文报错
    dispatch.py  命令名 → 用例
    console.py   两条输出出口与事件重放；cli/ 唯一直接 print 的模块
    progress.py  实时进度渲染：默认进度条与 --progress 明细
    pause.py     独立可执行文件的退出等待：控制台归属与停留
    menu.py      引导菜单：启动检查、工作区与编号循环
    menu_spec.py 菜单表、argv 组装与附加选项切分
    menu_model.py 会话状态、MenuExit 与可重试退出码
    menu_check.py 字段就地校验（版本、实例、范围、目录）
    menu_workspace.py 工作区选择、风险目录确认与恢复
    menu_item.py 字段收集、执行、危险确认与失败重试
    commands/     参数 → 请求
      cfg.py list.py checkout.py export.py diff.py verify.py status.py clean.py
    render/       结果 → 文本
      cfg.py list.py checkout.py export.py diff.py verify.py status.py clean.py
      common.py   共用索引提示
  app/
    __init__.py  事件类型 Event 与 Aborted
    cfg.py       list.py       checkout.py
    steps.py     版本、实例、目录、索引漂移四步判定
    source.py    清单获取与范围参数解析（检出、导出与差异共用）
    export.py    导出编排：仓库源与工作区源
    export_model.py 导出请求与结果
    export_paths.py 输出路径、路径安全、空间检查
    diff.py      差异比较：两版本与工作区
    diff_model.py 差异请求与结果
    diff_hints.py 跨 1.13 的目录改名提示
    verify.py    引用校验：三种仓库来源
    verify_model.py 校验请求、报告与结果
    status.py    工作区快照统计：版本、已修改与缺失
    clean.py     工作区快照清理：判定、执行与标记处置
  repo/
    model.py     版本记录与扫描结果
    layout.py    目录约定与路径推导
    index.py     索引回退、版本 json、输入解析
    scan.py      结构校验与实例一致性
    read.py      索引条目、objects、jar
    resolve.py   用户输入 → 版本号
    store.py     扫描结果 repo-scan.json
  manifest/
    model.py     条目 Entry 与清单 Manifest
    build.py     生成
    compare.py   两份清单的路径与哈希差异
    verify.py    引用核对：objects 与 jar 条目
    store.py     缓存与失效判定
    scope.py     范围：--only / --exclude
  workspace/
    model.py     记录 Record、范围 ScopeSpec、状态 State、计划 Plan 与状态路径校验
    store.py     状态文件 state.json
    judge.py     目录状态与改动判定
    audit.py     状态记录统计：已修改与缺失
    clean.py     四类判定、链接包含与执行
    plan.py      八类计划与下一份状态
    prune.py     父链空目录清理、遗留扫描与删除错误分类
    ranges.py    子包推断、磁盘扫描与目标裁剪
    compare.py   目标 / 状态 / 磁盘的三集合分类
  materialize.py 空间检查、链接包含、写入、删除、占用标记、导出 ZIP
tests/
  conftest.py    公共夹具（MCASSET_HOME 隔离）
  helpers/       合成仓库工厂、快照工具
  golden/        命令输出快照 14 份
  test_cli_menu.py 引导菜单：入口、工作区、校验、重试与退出码
  test_*.py      按模块划分的行为用例
check/
  gate.py        门禁入口：commit / push / ci / release / package / commit-msg
  release.py     发布产物判定：内容白名单、tag、两次构建与冒烟断言
  package.py     独立可执行：构建输入、调用 PyInstaller 与产物判定
  sums.py        发布附件校验和清单：条目选择与 sha256sum 兼容的文本
  kit.py         检查共用：收集源文件、解析 AST
  docs.py        文档引用检查：路径、符号、链接、标题、编号
  docformat.py   文档格式检查：note/spec/STATUS 骨架与状态、清单一致性
  docfacts.py    文档事实检查：目录树与退出码
  acceptance.py  验收台账：扫描编号集合、校验形状、转发执行 auto 行
  test_*.py      结构、注释、常量、文档与版本检查，以及验证检查本身的元测试
res/
  icon.ico       独立可执行文件的图标（16 / 32 / 48 / 64 / 128 / 256 六档）
docs/
  README.md      文档地图与权威层级
```

## 5. 扩展点

预留字段（四处 `schema`、清单的 `from`、状态记录的 `repo` 与 `mtime_ns`）属于行为契约，列在 [`contract/compatibility.md`](contract/compatibility.md) 的「接口预留」，本文不重复。

不预留命令级空壳：新命令在实现时才注册入口，`clean` 按这个约定落地——编排在 `app/clean.py`，路径校验、四类判定与执行在 `workspace/clean.py`，渲染在 `cli/render/clean.py`。`verify` 已按这个挂点落地：编排在 `app/verify.py`，结果模型在 `app/verify_model.py`，单份核对在 `manifest/verify.py`，复用 `app.steps` 的版本解析；它不复用 `app.source.obtain_manifest`，因为清单过期时该函数会重建缓存，而校验必须只读已有缓存。`status` 也已落地：编排在 `app/status.py`，统计在 `workspace/audit.py`，只读状态文件与工作区资源。

## 6. 现状

| 部分 | 状态 |
|---|---|
| 入口、退出码常量、错误渲染 | 已实现 |
| `paths` 长路径、原子写、流式读写与哈希、卷剩余空间 | 已实现 |
| `walk` 文件遍历与不跟随链接的目录枚举 | 已实现 |
| `pathsafety` 字面规则、链接包含与标记路径校验 | 已实现 |
| `order` 自然序、`text` 截断与体积 | 已实现 |
| `jsonfile` 四份文件的统一校验 | 已实现 |
| `settings` 读写、schema 10、损坏 11 | 已实现 |
| `cfg`：结构校验、版本号来源、索引回退、实例排序与一致性 | 已实现 |
| `list`：自然序、表格、分组、JSON、截断与注意行 | 已实现 |
| `checkout`：解析、清单、范围、八类计划、空间检查、三阶段落盘、空目录清理与遗留扫描、状态 | 已实现 |
| `export`：两种源、输出判定、路径安全、空间检查、ZIP 写入与预演 | 已实现 |
| `diff`：两版本、工作区、子包推断、1.13 提示与三类列表 | 已实现 |
| `verify`：版本 / 省略版本 / `--total`、引用核对、汇总与只读 | 已实现 |
| `status`：状态统计、两种无状态消息、截断与只读 | 已实现 |
| `clean`：按状态精确删除、保留改动与自建、父链空目录、标记处置与预演 | 已实现 |
| `menu`：启动配置引导、工作区与风险确认、编号执行、字段校验、重试与退出码 | 已实现 |
| 实时进度：`checkout` / `export` / `clean` / `verify` 的默认进度条与 `--progress` 明细 | 已实现 |
| 独立可执行：`gate.py package` 构建 Windows x64 单文件、四条冒烟、版本资源、体积与启动判据 | 已实现 |
| 测试与检查 | `tests/` 的行为用例 + `check/` 的代码检查与元测试；总数由 `pytest --collect-only -q` 统计，不写死 |
