# 架构

> 行为契约以 [`docs/contract/`](contract/README.md) 为准，验收以 [`docs/requirement.md`](requirement.md) 为准。
> 本文解释模块划分、数据流与数据落点，不重复定义命令行为。
> 当前仓库只有骨架：分层与落点已固定，调用链随实现补全。

## 1. 分层

| 模块 | 职责 | 接触仓库 |
|---|---|---|
| `cli.py` 命令层 | 解析参数、组织输出、决定退出码 | 否 |
| `paths.py` 路径与 IO | 路径规范化、长路径前缀、原子写、流式读写与哈希 | 否（IO 原语） |
| `order.py` 展示排序 | 自然序键，只影响输出顺序 | 否（纯函数） |
| `config.py` 全局文件 | 读写 `config.json`、`repo-scan.json` | 否 |
| `manifest.py` 清单层 | 生成与缓存清单，解析版本 | 是（只读） |
| `workspace.py` 工作区层 | 读写 `.mcasset/state.json`，比对差异 | 否 |
| `sync.py` 执行层 | 空间检查、写入与删除 | 是（只读）→ 写工作区 |
| `repo.py` 仓库访问层 | 扫描版本、读索引、读 jar 与 objects | 是（只读） |

**边界**：`repo.py` 是唯一接触仓库的模块，且只允许读操作。任何写入 `.minecraft` 路径的代码都违反 NFR-01。

**依赖方向**：`cli` 调用 `config`、`manifest`、`sync`、`workspace`；`manifest` → `repo`；`sync` → `repo` + `workspace` + `paths`；`repo` 只依赖 `config` 与 `paths`。下层不反向引用上层，`manifest` 与 `workspace` 互不依赖，`order` 是纯函数、只被命令层用于排序。所有模块的文件访问都经过 `paths`。

`sync` 是唯一同时「读仓库」与「写工作区」的模块：另外三个模块的约束（命令层只解析渲染、工作区层不接触仓库、仓库层只读仓库）之间没有别的落点。

## 2. 数据落点

| 路径 | 内容 | 生命周期 |
|---|---|---|
| `<MCASSET_HOME>/config.json` | 仓库绝对路径 | 跨目录复用，`cfg` 写入 |
| `<MCASSET_HOME>/repo-scan.json` | 版本、索引、实例与一致性结论 | 每次 `cfg` 覆盖 |
| `<MCASSET_HOME>/manifests/<version>.json` | 清单缓存 | 按 jar 体积与 mtime 失效 |
| `<workspace>/.mcasset/state.json` | 当前快照记录 | 随目录走，删除即放弃增量 |

`MCASSET_HOME` 默认 `%APPDATA%/mcasset`，可被同名环境变量覆盖。

## 3. 数据流

### cfg

`cli` → `repo`（校验结构、扫描 `versions/`、解析索引、比对多实例 jar）→ `config`（写 `config.json` 与 `repo-scan.json`）→ `cli` 渲染摘要与警告。

索引解析失败不阻断扫描：记 `index: null`，该版本仍入库并输出警告；只有全部版本都解析失败才以退出码 5 结束，且此时不写任何文件。

索引按 [`contract/resolution.md`](contract/resolution.md) 的「索引定位与回退」三级候选（`assetIndex.id` → `assets` → 版本号主次段）顺序尝试，命中即止；全部失败时 `index_error` 记录已尝试的文件名，按顺序去重。第 3 级只接受严格的 `X.Y.Z`，快照版本与两段版本号不回退。

### list

`cli` → `config`（读 `repo-scan.json`）→ `order`（按「索引 → 版本」自然序）→ 渲染表格或分组，再按聚合结果追加注意行。`--json` 复用同一排序且不截断。不实时扫描仓库。

### checkout

`cli` → `config`（读配置与扫描结果）→ `workspace`（读状态、判目录）→ `manifest`（命中缓存则复用，否则经 `repo` 读 jar 与索引生成）→ `workspace`（按 `stat` 短路判定改动，算出八类动作）→ `sync`（空间检查 → 写 → 删）→ `workspace`（最后原子写状态）。

判定顺序固定为「配置 → 版本 → 实例 → 目录 → 索引 → 清单 → 范围 → 计划 → 空间 → 执行」。目录冲突排在清单生成之前：清单要读整份 jar，先判目录可以避免白算几秒后才报错。

写入顺序固定为「文件 → 删除 → 状态」，状态最后写，保证中断后不出现「状态说 A、磁盘是半 B」。`.mcasset/` 目录在写第一个文件之前创建，作为「本工具占用此目录」的凭据，让被终止的首次检出可以续跑。

`--dry-run` 走完前九步后停止，不写清单缓存与状态、不建 `.mcasset/`。

## 4. 目录布局

```
src/mcasset/
  __init__.py    版本号镜像
  __main__.py    python -m mcasset
  cli.py         命令层
  paths.py       路径与基础 IO
  order.py       展示排序
  config.py      全局文件
  manifest.py    清单层
  repo.py        仓库访问层
  workspace.py   工作区层
  sync.py        执行层
  errors.py      退出码与错误类型
tests/
  conftest.py    公共夹具（MCASSET_HOME 隔离）
  helpers/       合成仓库工厂
  test_*.py      按模块划分的测试
docs/
  requirement.md  decisions.md  architecture.md  STATUS.md
  contract/  spec/  note/
  spec/  note/
```

## 5. 扩展点

MVP 不实现，但数据模型已留位，避免后续改格式：

| 预留 | 用途 |
|---|---|
| 四处 `schema` 字段 | 格式升级；高版本必须拒绝而非降级（见 [`contract/data-model.md`](contract/data-model.md) 的「schema 兼容规则」） |
| 清单条目的 `from` | 后续可扩 `mod`（从 mod jar 取） |
| 状态记录的 `repo` | 校验快照与仓库的绑定 |
| 状态记录的 `mtime_ns` | 后续 `status` 可直接统计被修改文件数 |

不预留命令级空壳：`export` / `diff` / `verify` / `status` / `clean` 在实现时才注册入口。

## 6. 现状

| 部分 | 状态 |
|---|---|
| 入口、退出码常量、错误渲染 | 已实现 |
| `paths.py` 长路径、原子写、流式读写与哈希、卷剩余空间 | 已实现 |
| `order.py` 自然序键 | 已实现 |
| `config.py` 读写、schema 10、损坏 11 | 已实现 |
| `cfg`：结构校验、版本号来源、索引回退、实例排序与一致性 | 已实现 |
| `list`：自然序、表格、分组、JSON、截断与注意行 | 已实现 |
| `checkout`：解析、清单、范围、八类计划、空间检查、三阶段落盘、状态 | 已实现 |
| 测试 | 189 项；合成仓库工厂覆盖两种来源 |
