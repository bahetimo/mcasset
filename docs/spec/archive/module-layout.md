# module-layout 实现规格（重构）

- 轮次：2026-11-28
- 状态：已实现
- 上位契约：**无变更**。`docs/contract/` 与 `docs/requirement.md` 第 11 章保持原样；本轮的判据是「重构前后外部行为逐字相同」，见第 7 节 T1。
- 定位：把 9 个扁平模块按「命令层 / 用例层 / 领域层 / 基础层」重新划分。只搬不改——不新增命令、不换框架、不引入依赖、不为 FR-06～10 预留空壳。

本文件被确认的那一刻即冻结点（见 [`README.md`](../README.md) 的「生命周期」），之后只允许改 bug，不再改方案。

- 归档说明：2026-11-30 起本文件归入 `archive/`，正文保留原样；文中的章节号、路径与 STATUS 小节按写作时点理解。结构与依赖的现行检查见 `check/test_architecture.py`，摘要见 `AGENTS.md` 的「结构约束」。

## 1. 范围

| 阶段 | 内容 | 行为变化 |
|---|---|---|
| P0 | 建观测网：12 份命令输出快照 + 归一化；补三条缺失的断言 | 无 |
| P1 | 拆命令层：`cli.py` → `cli/{__init__,parser,dispatch}.py` + `cli/render/{cfg,list,checkout}.py` | 无 |
| P2 | 职责归位：新增 `jsonfile.py`、`text.py`、`settings.py`；`resolve` / `scope` 迁出清单层；扫描模型迁入仓库域；`repo/`、`manifest/`、`workspace/` 三个包成立 | 无 |
| P3 | 用例层：`app/{cfg,list,checkout}.py`；编排收 `Request`、吐 `Result`；`cli` 只解析与渲染 | 无（由 P0 快照证明） |
| P4 | 文档收口：`architecture.md` 重画分层、`AGENTS.md` 目录树、`STATUS.md` | 无 |

**不做**：

- 改任何命令的参数、输出、退出码。
- 新增命令；为 `export` / `diff` / `verify` / `status` / `clean` 建空壳（`contract/README.md` 的「命令与需求」明确禁止）。
- 更换 argparse、引入第三方依赖。
- 删除 `Plan.refreshed`（理由见第 9 节）。

## 2. 目标结构与依赖方向

```
src/mcasset/
  __init__.py            版本号镜像
  __main__.py            python -m mcasset
  errors.py              退出码与 McassetError
  paths.py               路径与 IO 原语
  order.py               自然序键（纯函数）
  text.py                截断、字节数、并列连接（展示规则的唯一实现）
  jsonfile.py            读对象、schema 拒绝、字段断言
  settings.py            全局文件位置与读写（原 config.py）
  cli/
    __init__.py          main 入口与异常边界
    parser.py            build_parser / Parser / 报错翻译
    dispatch.py          命令名 → 用例 → 渲染
    render/
      cfg.py  list.py  checkout.py
  app/
    cfg.py  list.py  checkout.py      编排：不 print、不认 argparse
  repo/
    model.py             VersionRecord、RepoScan、ScanResult
    layout.py            VERSIONS_DIR 等常量、instance_jar_rel、object_path、member_name
    scan.py              validate、scan、实例一致性
    read.py              索引回退、iter_index_entries、open_jar、load_version_json
    resolve.py           版本解析 Match / resolve
  manifest/
    model.py             Entry、Manifest
    build.py             build、条目过滤、大小写去重
    store.py             cache_path、load、save、is_stale
    scope.py             parse_scope、Scope
  workspace/
    model.py             Record、State、Plan、Write、DirStatus、TargetEntry
    store.py             state_path、load_state、save_state、differs
    judge.py             classify、content_count、same_repo、物理现状判定
    plan.py              plan、next_state
  materialize.py         空间检查、写入、删除、占用标记（原 sync.py）
```

依赖规则（依赖方向约束的可检查形式）：

| 模块 | 允许导入 | 禁止导入 |
|---|---|---|
| `cli/` | `app/`、`cli/`、基础 | `repo/`、`manifest/`、`workspace/`、`materialize` |
| `app/` | 领域包、`materialize`、基础 | `argparse`、`cli/` |
| `manifest/` | `repo/`、基础 | `workspace/`、`app/`、`cli/` |
| `repo/` | 基础 | `manifest/`、`workspace/`、`app/`、`cli/` |
| `workspace/` | 基础 | `repo/`、`manifest/`、`app/`、`cli/` |
| `materialize` | `repo/`、`workspace/`、基础 | `manifest/`、`app/`、`cli/` |
| 基础 | `paths` ← `errors` ← `jsonfile` ← `settings`；`order`、`text` 无依赖 | 任何层 |

`manifest → repo` 是唯一允许的领域间依赖：清单生成要读仓库。其余方向都触碰 NFR-01 的「仓库只读」边界。

## 3. 本轮决策

| 编号 | 决策 | 理由 |
|---|---|---|
| D-01 | 按层分包，而不是只把 `cli.py` 拆成包 | 只拆 cli 解决「加命令没地方放」，不解决另外三个文件各自掺 3–4 种职责；716 行的 cli 是最显眼的症状，不是唯一的病 |
| D-02 | 目录改名：`config` → `settings`，`sync` → `materialize` | `config` 现在同时是「位置 + 两个全局文件 + 仓库域模型 + 时钟」，改名逼着把模型搬走；`sync` 与「同步」无关，它做的是契约 `concepts.md` 里那个「物化」 |
| D-03 | 三份 JSON 校验合并为 `jsonfile.py` | config／manifest／workspace 各有一份「读对象 + schema 拒绝 + 字段断言」，约 109 行同构，且已漂移：`config._read_object` 不捕 `OSError`，同一类权限错误在配置上退出码是 1 而不是 11 |
| D-04 | `resolve` 进 `repo/`，`scope` 进 `manifest/` | 版本解析是「输入 → 版本号」的纯算法，属仓库域；范围限定作用于清单路径，属清单域。二者与「清单生成与缓存」没有共同变更原因，现在却同住一个文件 |
| D-05 | `VersionRecord` / `RepoScan` 从 `config.py` 迁到 `repo/model.py` | 现在方向是反的：仓库域的数据模型住在全局配置文件模块里，`repo` 反过来导入 `config` |
| D-06 | **冻结点定在 P3** | 见下方专段 |
| D-07 | 死代码：通用 IO 工具保留，业务语义的仅测试函数删除 | `paths.read_bytes` 是通用读字节工具，留着不误导；`workspace.dir_status` 与生产路径（`load_state` + `classify`）重复一遍，6 处引用全在测试，属「为测试造的便利函数」 |
| D-08 | `VersionRecord.jar_path` 改实现去用它 | 契约 `contract/resolution.md` 的「索引定位与回退」写明检出从 `jar_path` 指向的版本 json 重新解析，实现却按实例名重拼路径。两个值当前等价，但契约与实现不一致就是未完成 |

### D-06：为什么 P3 不是「移动文件」

现在 `_cmd_checkout(args)` 一个函数把三件事缠在一起：读参数、11 步编排、就地 `print`。把编排搬到 `app/`，必须同时切断两条耦合，否则 `app` 是假的（仍吃 `Namespace`、仍 `print`，依赖方向立刻不过）：

- **入参**：`--all` 只影响渲染（候选列表、跳过列表的截断），不属于业务；`--only` 要先过 `parse_scope` 才进业务。因此 `app` 收的是 `CheckoutRequest`，`--all` 留在 `cli`——签名与函数体都要改。
- **出参**：编排中途要报进度与警告，`app` 不能 `print`，只能记成有序事件交给渲染重放。**输出顺序（清单提示在摘要之前）与 stdout/stderr 的分流，从此由数据结构保证，而不是由语句位置保证。**这是本阶段唯一有行为风险的地方。

所以 P3 = 改函数签名 + 改输出数据流，约 200 行；风险由 P0 的 12 份快照兜底。

**为什么推翻上一轮的「冻结在 P2」**：加了依赖方向约束之后两者互斥。P2 结束时编排还在 `cli/`、`cli` 仍 `import repo`，依赖方向约束通不过。只有两条路——把这条约束降级成只查「领域包互不导入」（放弃挡住「新命令直接 import repo」这条捷径），或把 P3 纳入本轮。选后者：P3 的风险已被快照隔离成「可验证」，而不是「被排除」；降级则等于加一条永远通不过的约束。

## 4. 行为规格

| 编号 | 约束 |
|---|---|
| B-01 | 输出逐字不变。快照归一化只替换四类不稳定内容：耗时数字 → `<elapsed>`；ISO 时间戳 → `<time>`（`cfg` 会打印 `scanned_at`）；绝对路径 → `<home>` / `<repo>` / `<ws>`；行尾统一 `\n`。除这四类，逐字符比对 |
| B-02 | 分流不变：正常输出 stdout，警告与错误 stderr |
| B-03 | 退出码不变：11 个常量与其映射不动 |
| B-04 | 写入顺序不变：空间检查 → 创建 `.mcasset/` → 写文件 → 删文件 → 写状态；状态最后写 |
| B-05 | 判定顺序不变：配置 → 版本 → 实例 → 目录 → 索引 → 清单 → 范围 → 计划 → 空间 → 执行。**目录冲突仍排在清单生成之前**（P0 补断言 T4） |
| B-06 | 续跑语义不变：`.mcasset/` 存在而无 `state.json` 视为本工具占用，按全量检出 |
| B-07 | 检出定位改读扫描记录的 `jar_path`（D-08）：默认实例用 `record.jar_path`；`--instance` 指定其他实例时按 `instance_jar_rel()` 拼接。在「目录名 = jar 名」的约定下两者等价，行为不变，由 T5、T6 固定 |
| B-08 | `--help` 文本不纳入快照：它由 argparse 生成，锁死会把框架版式变成契约 |

## 5. 需要回写的权威文档

| 文档 | 改动 |
|---|---|
| `AGENTS.md` | `## 约束` 末尾追加「结构约束」三条（文本见下；不用编号，与 FR / NFR / AC 区分开）；`## 架构` 的目录树在 P4 改写 |
| `README.md` | 「技术约束」两处「见规格 11」「见规格第 9 章」改为 `docs/contract/compatibility.md` 与 `docs/contract/errors.md`——`specification.md` 已删除 |
| `docs/architecture.md` | 删开头「当前仓库只有骨架」；修第 4 节的重复行 `spec/ note/`；「现状」表的测试数改 197；P4 重画分层表、依赖方向与目录树 |
| `docs/STATUS.md` | 任务结束时整体重写 |
| `docs/contract/` | **不改**。契约不管内部结构（`contract/README.md` 的「契约管什么」） |
| `docs/requirement.md` | **不改**。结构约束不参与产品验收；它们不占 NFR 编号——NFR 的唯一位置是第 6 章，写进去就得同时补第 12 章追溯行，而它们没有对应的 AC |

`AGENTS.md` 的追加文本：

```markdown
结构约束（约束仓库结构，不参与产品验收——验收判据仍在 `docs/requirement.md` 第 11 章。判据由 `tests/test_architecture.py` 检查，该文件尚未落地时按本节人工核对）：

- **依赖方向**：`cli/` 不导入 `repo`、`manifest`、`workspace`、`materialize`；`app/` 不导入 `argparse` 与 `cli/`；`manifest/` 可导入 `repo/`，反向与横向均不允许；`workspace/` 不导入 `repo/`、`manifest/`；`materialize` 只导入 `repo/` 与 `workspace/`。逐条见 `docs/spec/module-layout.md` 的「目标结构与依赖方向」。
- **单文件规模**：`src/mcasset/` 下每个 `.py` 不超过 250 行。
- **变更局部性**：新增一条命令只新增文件（`app/<命令>.py`、`cli/render/<命令>.py`，parser 注册一处），不修改既有命令的 `app/` 与 `render/` 文件。
```

## 6. 实现落点

| 原文件 | 去向 |
|---|---|
| `cli.py`（716 行） | `cli/__init__.py`（main 与异常边界）、`cli/parser.py`、`cli/dispatch.py`、`cli/render/{cfg,list,checkout}.py`；`_PAGE_SIZE` 与 7 处截断进 `text.py` |
| `config.py` | `settings.py`（位置、`config.json`、`repo-scan.json`）；模型 `Config` / `VersionRecord` / `RepoScan` 进 `repo/model.py`；`now_iso` 进 `text.py` |
| `manifest.py` | `manifest/{model,build,store,scope}.py`；`resolve` 进 `repo/resolve.py` |
| `workspace.py` | `workspace/{model,store,judge,plan}.py`；删 `dir_status` |
| `repo.py` | `repo/{model,layout,scan,read,resolve}.py`；`instance_paths` 换成 `instance_jar_rel` 与 `resolve_index_of(repo, jar_rel)` |
| `sync.py` | `materialize.py` |
| `paths.py` / `errors.py` / `order.py` | 原样保留；`read_bytes` 保留（D-07） |

## 7. 测试清单

| 编号 | 内容 | 对应 |
|---|---|---|
| T1 | 12 份输出快照：`cfg` ×3（首配含多实例不一致/裸 `cfg`/全缺索引退 5）、`list` ×4（表格截断/`--by-index`/`--json`/空扫描）、`checkout` ×4（全量/增量/范围+跳过告警/`--dry-run`）、参数错误 ×1。每份存退出码、stdout、stderr、工作区文件树（路径 → SHA-1） | B-01 |
| T2 | 结构检查：AST 扫导入，按第 2 节的表格判定 | 依赖方向 |
| T3 | 规模检查：每文件 ≤ 250 行 | 单文件规模 |
| T4 | 目录冲突先于清单生成：非空目录检出失败后，`<MCASSET_HOME>/manifests/` 不存在 | B-05 |
| T5 | `--instance` 指定非默认实例：成功检出，`state` 的 `version` 与 `index` 正确 | B-07 |
| T6 | `jar_path` 定位：把 `repo-scan.json` 某版本的 `jar_path` 指向另一实例的 jar，检出读的是**那一个**版本 json 的索引 | B-07 |
| T7 | 归一化函数本身：耗时、时间戳与三类路径的替换，行尾统一 | B-01 |

T2 与 T3 在 P2 的最后一个提交引入，引入时必须为绿；T1、T7 在 P0 引入，T4～T6 也在 P0。快照只锁「没变」，不判「对」，因此与现有语义断言并存，不替代任何一条。

## 8. 提交拆分

| 序 | 提交 | 阶段 |
|---|---|---|
| 1 | `docs: 追加结构约束并修正文档漂移` | 前置 |
| 2 | `chore(test): 新增命令输出快照与归一化` | P0 · T1、T7 |
| 3 | `test(cli): 补目录冲突、实例选择与 jar_path 定位的断言` | P0 · T4～T6 |
| 4 | `refactor(cli): 命令层拆为 parser、dispatch 与渲染` | P1 |
| 5 | `refactor(manifest): 版本解析与范围限定移出清单层` | P2 · D-04 |
| 6 | `refactor(config): 全局文件改称 settings，扫描模型迁入仓库域` | P2 · D-02、D-05 |
| 7 | `refactor: 三份 JSON 校验合并为 jsonfile` | P2 · D-03 |
| 8 | `refactor: 抽出用例层，命令层只解析与渲染` | P3 · D-06，含 T2、T3 |
| 9 | `docs: 重画架构分层并收口任务状态` | P4 |

每个提交前单独通过 `uv run pytest -q` 与受影响的冒烟；第 4～8 个提交另需 12 份快照全等。

`chore(test)` 与 `test(cli)` 两个前缀不在 `AGENTS.md` 的类型表里（表里只有 feat / fix / docs / refactor / style / chore）。按「类型前缀用英文」的规则沿用，若要求严格限定在五个之内，第 2 条改 `chore(cli)`、第 3 条改 `fix(cli)`。

## 9. 非目标与遗留

- **`Plan.refreshed` 保留**：只写不读，但删它要动 `plan()` 与一处测试，与「不改行为」的判据无关；记进 `docs/note/Active/`，等 `status`（FR-09）实现时再定去留。
- **`paths.read_bytes` 保留**（D-07）。
- **清单 JSON 的 `count` 字段保留**：契约 `data-model.md` 定义了它，即使读回时不消费。
- **`docs/spec/checkout.md`、`list.md` 里的 `specification.md` 引用不改写**：那是当时的记录。
- **P3 之后**，`export` / `verify` 直接复用 `app/` 的清单获取与版本解析，不需要动 `cli/`——这是 「变更局部性」的现实检验。

## 10. 完成判据

- [x] `uv run pytest -q` 全绿，用例数 = 原有 197 + T4～T7
- [x] 12 份快照在「归一化后」逐字相等（第 2、4～8 个提交各验一次）
- [x] `tests/test_architecture.py` 对 依赖方向、单文件规模 全绿
- [x] `src/mcasset/` 无文件超过 250 行；最长文件不超过 220 行
- [x] 手工冒烟五项：`cfg`、`list --all`、`checkout` 首次、`checkout` 切版本、`checkout --dry-run`
- [x] `docs/architecture.md` 的分层表与目录树逐项对应实际目录，无「骨架」「189 项」一类过期表述
- [x] `AGENTS.md` 的结构约束三条与 `tests/test_architecture.py` 的检查项一一对应
- [x] `git log` 中第 2～8 个提交各自只做一件事，无行为变更混入

## 11. 落地偏差

实现中确认几处原方案不成立，处理方式与理由记在 [`docs/STATUS.md`](../../STATUS.md) 的「与规格/计划的偏差」：`repo-scan.json` 的读写改放 `repo/store.py`、时间戳独立成 `clock.py`、提交拆得比第 8 节列的更细、用例层增加失败时的事件回传、`manifest` 的缺文件截断未并入 `text.py`。本节只留指针，不复制理由。
