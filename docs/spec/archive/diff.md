# diff 实现规格（FR-07）

- 轮次：2026-12-06
- 状态：已实现
- 上位契约：[`docs/contract/commands/diff.md`](../../contract/commands/diff.md)；[`docs/requirement.md`](../../requirement.md) 的 FR-07、AC-16、AC-30–AC-33
- 定位：把 diff 契约细化到可实现、可测试的粒度，记录本轮拍板的实现取舍。**不替代契约**：契约与需求优先；第 5 节列出需要回写的权威文档。
- 归档说明：2026-12-07 起本文件归入 `archive/`，正文保留原样；文中的章节号、路径与 STATUS 小节按写作时点理解。现行契约见 [`docs/contract/commands/diff.md`](../../contract/commands/diff.md)。

---

## 1. 范围

| 做 | 不做 |
|---|---|
| `diff <a> <b>` 与 `diff <b>` 两种模式 | `verify` / `status` / `clean` |
| 版本、实例、索引、清单的解析与复用 | 同版本不同实例之间的比较 |
| 清单比较；工作区子包推断、磁盘扫描与十类分类 | 工作区已改动文件、无快照记录文件的内容一致性校验（本轮接受降级） |
| `--only` / `--exclude` / `--rebuild` / `--all` | `--json`、差异体积 |
| 范围提示、工作区提示、同索引提示、1.13 提示 | 修改 `checkout` / `export` 的既有行为（只提取共用函数） |
| 测试、文档回写清单 | 版本号变更（只在发布节点升） |

---

## 2. 数据来源与分层

### 2.1 调用顺序

两版本模式：

```
cli → app.diff
    → settings.load_config()（2 / 10 / 11）
    → repo.load_scan()（2 / 10 / 11）
    → steps.resolve_version A、B（4）＋同版本拒绝（1）
    → steps.pick_instance(flag="--instance-a" / "--instance-b")（9）
    → repo.resolve_index_of + steps.note_index_drift(action="比较")（5）
    → source.obtain_manifest A、B（10 / 11 / 8）
    → source.parse_scope_arg + manifest.Scope（1）
    → manifest.compare.compare
    → app.diff_hints.rename_hints
    → cli.render.diff
```

工作区模式：

```
cli → app.diff
    → settings.load_config()（2 / 10 / 11）
    → repo.load_scan()（2 / 10 / 11）
    → workspace.load_state(root)（无状态 1；10 / 11）
    → steps.guard_dir(False, workspace.classify(...), state, root)（7）
    → steps.resolve_version 目标（4）
    → steps.pick_instance(flag="--instance")（9）
    → repo.resolve_index_of + steps.note_index_drift（5）
    → source.obtain_manifest 目标（10 / 11 / 8）
    → source.parse_scope_arg（1）
    → 显式范围：manifest.Scope；否则 workspace.ranges.infer_subpackages
    → workspace.ranges.scan_disk + workspace.compare.compare
    → app.diff_hints.rename_hints
    → cli.render.diff
```

`diff` 没有 `--dry-run`；清单缓存是唯一写入，`obtain_manifest` 的 `dry_run` 固定传 `False`。

### 2.2 分层

| 模块 | 职责 | 允许导入 |
|---|---|---|
| `manifest.compare` | 纯清单比较：路径 → 三类差异与相同数 | `manifest`、`repo`、基础层 |
| `workspace.ranges` | 子包推断、顶层文件、磁盘扫描、目标裁剪 | `workspace`、`paths`、基础层 |
| `workspace.compare` | 目标 / 状态 / 磁盘的三集合分类与统计 | `workspace`、`paths`、基础层 |
| `app.diff_model` | `Request`、`DiffResult` | `app`、`workspace`、基础层 |
| `app.diff` | 两种模式的编排与结果组装 | `app`、`repo`、`manifest`、`workspace`、`settings`、`paths`、基础层 |
| `app.diff_hints` | 由差异集合生成 1.13 提示 | `app`、基础层 |
| `cli.commands.diff` | 参数 → `Request` → 渲染 | `app`、`cli`、基础层 |
| `cli.render.diff` | `DiffResult` → 文本 | `app`、`cli`、基础层 |
| `app.steps` | `pick_instance` 增加 `flag` 参数 | 既有规则 |
| `paths` | `match_key`、`iter_files` | 基础层 |

`workspace.ranges` / `workspace.compare` 不能导入 `manifest` 或 `repo`；目标集合通过 `workspace.model.TargetEntry` 协议传入。`cli.render.diff` 不能直接导入 `manifest` / `workspace`，差异以 `DiffResult` 的原始列表与计数传入。

`app/diff` 若接近 250 行，拆成 `app/diff_versions`（两版本）与 `app/diff_workspace`（工作区），`app/diff` 只保留 `run`、参数校验与结果组装。`workspace/ranges` 与 `workspace/compare` 各自控制在 250 行内。

### 2.3 数据形状

- `Manifest.files`：`dict[str, Entry]`，`Entry` 有 `hash` / `size` / `source`。
- `State.files`：`dict[str, Record]`，`Record` 有 `hash` / `size` / `mtime_ns`；旧格式可能缺 `size` / `mtime_ns`。
- 工作区磁盘集合：`assets/minecraft/` 下的相对路径列表，正斜杠，按 Unicode 码位升序；不包含目录与空目录。
- `SubpackageSelection`：`subpackages: tuple[str, ...]` 与 `top_files: tuple[str, ...]`；`includes(path)` 判断清单路径是否在推断范围内。
- `WorkspaceDiff`：`only_workspace`、`only_target`、`changed` 三个路径元组，`same` 计数，`stats` 五项统计。

---

## 3. 本轮决策

| # | 决策 | 理由 |
|---|---|---|
| 1 | 工作区推断只到**子包**层：`assets/minecraft/` 下的直接子目录（如 `textures`、`sounds`），子包内部不再拆分 | 状态文件不记录原始 `--only` / `--exclude`；单层与用户「只有 textures、sounds」的口径一致，也避免为 `textures/block`、`textures/item` 等生成大量范围和长提示 |
| 2 | `assets/minecraft/` 下的直接文件（如 `sounds.json`）不属于任何子包，按精确路径单独保留 | 这类文件是真实资源；若按子包规则忽略，`sounds.json` 的差异会漏报 |
| 3 | 显式 `--only` / `--exclude` 不受子包层限制，仍按 checkout 的通用前缀语义，允许 `textures/block` 这类更深前缀 | 推断只是缺省值；需要精确到子目录时用户有显式开关，且与 checkout 的范围语义保持一致 |
| 4 | 目标清单裁剪 = 推断子包内条目 + 顶层文件精确匹配 + 推断范围外但与磁盘文件完全同路径的条目；磁盘集合不裁剪 | 既只比较工作区已有子包，又能识别「用户自建但目标同路径」的文件，提示检出会覆盖 |
| 5 | 工作区侧用 `paths.match_key` 匹配磁盘与状态 / 目标；输出使用状态 / 目标中的原串 | Windows 文件系统不区分大小写；直接字符串比较会把同一个文件当成两条 |
| 6 | jar 条目按清单已计算的 SHA-1 比较；objects 条目按索引哈希比较；不额外读 jar | `manifest.build` 已经算过 SHA-1；路径-only 无法发现同名内容变化，工作区状态也没有 `source` 字段可可靠跳过 jar |
| 7 | 工作区分类用 `workspace.physical` 的 `stat` 短路；已改动文件判定后不再与目标哈希比较；无记录文件完全不读内容 | 内容一致性校验本轮降级；避免对全工作区重新哈希 |
| 8 | 两版本模式解析到同一版本直接拒绝（1）；工作区模式允许目标版本等于 `state.version` | 两版本相同没有可比较的差异；工作区模式正是查看自己改动的用法 |
| 9 | `pick_instance` 增加 `flag` 参数，diff 传 `--instance` / `--instance-a` / `--instance-b` | 错误提示必须写对开关名；不复制实例选择逻辑 |
| 10 | 范围未命中警告沿用事件模型，由 `console.replay_all` 先重放 | 与 checkout / export 一致；stderr 与 stdout 的相对顺序不作为断言，同一流内按事件顺序 |
| 11 | 1.13 提示在 `app.diff_hints` 由差异集合计算，render 只打印预格式化文本 | 需要同时看两侧差异集合；把判定与排版分开，便于单测 |
| 12 | 不新增退出码；有差异返回 0；失败沿用 1 / 2 / 4 / 5 / 7 / 8 / 9 / 10 / 11 | 契约与既有错误码表 |
| 13 | 不提供 `--json`、不输出体积；`--all` 只控制三类列表的 20 行截断 | 契约明确本轮形态；避免为本命令引入额外的输出契约 |
| 14 | 版本号本轮不动 | 只在发布节点变更 |

---

## 4. 行为规格

### 4.1 语法与参数

```
mcasset diff <版本A> [版本B]
             [--instance 名称]
             [--instance-a 名称] [--instance-b 名称]
             [--only 列表] [--exclude 列表]
             [--rebuild] [--all]
```

| 参数 | 作用 | 组合规则 |
|---|---|---|
| `<版本A>` | 第一个版本；工作区模式下是目标版本 | 必需 |
| `[版本B]` | 第二个版本；省略时进入工作区模式 | 省略时给 `--instance-a` / `--instance-b` → 1 |
| `--instance` | 工作区模式指定目标版本的实例 | 两版本模式给出 → 1 |
| `--instance-a` | 两版本模式指定 A 的实例 | 工作区模式给出 → 1 |
| `--instance-b` | 两版本模式指定 B 的实例 | 工作区模式给出 → 1 |
| `--only` | 只比较指定范围；英文逗号分隔、可重复 | 先 `--only` 再 `--exclude`；全角逗号 / 顿号 / 空取值 → 1 |
| `--exclude` | 排除指定范围；同上 | 同上 |
| `--rebuild` | 忽略已缓存清单；两版本模式重建两份，工作区模式只重建目标 | 与 `--all` 可组合 |
| `--all` | 三类差异列表不截断 | 没有列表时无效果 |

`--instance` 与 `--instance-a` / `--instance-b` 的互斥在 `app.diff` 校验，不用 argparse 的互斥组：两版本模式需要同时允许 `--instance-a` 与 `--instance-b`。

### 4.2 判定顺序

两版本模式：

| 顺序 | 检查 | 失败 |
|---|---|---|
| 1 | 参数与实例开关组合 | 1 |
| 2 | `config.json` | 2 / 10 / 11 |
| 3 | `repo-scan.json` | 2 / 10 / 11 |
| 4 | 解析 A、B | 4 |
| 5 | A、B 解析到同一版本 | 1 |
| 6 | 选择 A、B 的实例 | 9 |
| 7 | 解析 A、B 的索引；漂移提示 | 5 |
| 8 | 取 A、B 的清单 | 10 / 11 / 8 |
| 9 | 范围参数与裁剪；零匹配警告 | 1 |
| 10 | 比较、提示、渲染 | 0 |

工作区模式：

| 顺序 | 检查 | 失败 |
|---|---|---|
| 1 | 参数与实例开关组合 | 1 |
| 2 | `config.json` | 2 / 10 / 11 |
| 3 | `repo-scan.json` | 2 / 10 / 11 |
| 4 | `.mcasset/state.json` | 1 / 10 / 11 |
| 5 | `state.repo` 与配置一致 | 7 |
| 6 | 解析目标版本、实例、索引 | 4 / 9 / 5 |
| 7 | 取目标清单 | 10 / 11 / 8 |
| 8 | 范围参数；推断或显式裁剪 | 1；零匹配警告 |
| 9 | 扫描磁盘、分类、提示、渲染 | 8（读取失败）/ 0 |

`state.repo` 校验复用 `steps.guard_dir(False, workspace.classify(...), state, root)`，消息与 checkout 的「目录状态判定」一致。

### 4.3 两版本比较

`manifest.compare.compare(a, b)`：

1. 两侧各自只保留 `assets/minecraft/` 下的路径；不在前缀下的条目不可见。
2. 以 `hash` 为唯一内容身份；`size`、`source` 不参与分类。
3. 返回：
   - `only_a`：A 有、B 无；
   - `only_b`：B 有、A 无；
   - `changed`：两侧都有、`hash` 不同；
   - `same`：两侧都有、`hash` 相同的计数。
4. 三个列表按路径的 Unicode 码位升序；`same` 不输出列表。
5. `--only` / `--exclude` 在比较前用 `manifest.Scope.select` 分别裁剪两份清单；`scope.unmatched` 对两份清单的并集检查，只有两侧都没有命中时才警告。某个前缀只在一侧命中时，不警告。

同路径、同 `hash`、不同 `source` 归「两侧相同」；jar 与 objects 一视同仁。

### 4.4 子包推断与目标裁剪

`workspace.ranges.infer_subpackages(records)`：

1. 只取 `assets/minecraft/` 下的状态记录；没有落在前缀下的记录时返回空选择。
2. 去掉 `assets/minecraft/` 前缀后，取路径第一段：
   - 有 `/`：第一段是子包名，加入 `subpackages`；
   - 没有 `/`：是顶层文件，加入 `top_files`。
3. 两个集合各自去重、按 Unicode 码位升序；同时生成 `subpackage_keys` / `top_keys`（逐项 `match_key`），返回 `SubpackageSelection`。

`includes(path)`：

```
相对路径 = path 去掉 "assets/minecraft/" 前缀
若相对路径含 "/"：match_key(第一段) ∈ subpackage_keys
否则：match_key(relative) ∈ top_keys
```

`SubpackageSelection` 保留原串用于范围提示，`match_key` 集合只用于匹配；大小写不敏感平台上 `Textures` 与 `textures` 视为同一子包。

`scan_disk(root)`：

```
遍历 root/assets/minecraft/ 下的文件，返回 相对路径 → 实际路径；跳过目录，相对路径统一用 "/"；按 match_key 去重，同一键按路径排序取第一条。
```

`clip_target(target_files, disk)`：只处理 `assets/minecraft/` 下的条目；其余忽略。

```
disk_keys = {match_key(p) for p in disk}
保留 target_files 中满足 includes(path) 或 match_key(path) ∈ disk_keys 的条目
```

`covers_all(target_files)`：对 target_files 中所有 `assets/minecraft/` 下的路径，`includes(path)` 都为真。用于决定是否输出推断范围提示；target_files 中因磁盘同路径而额外保留的条目不会让 `covers_all` 变真。`covers_all` 对**原始** `target.files` 计算，不能用裁剪后的集合，否则被丢弃的目标路径不会触发「目标侧只比较工作区已有范围」提示。

`target_files` 是 `target.files` 的映射；`workspace.ranges` 不导入 `manifest`，也不读 `Entry` 的字段。

显式范围不调用 `infer_subpackages`：用 `manifest.Scope` 裁剪目标与状态，用 `scope.matches` 过滤磁盘；显式前缀可以深于子包。显式范围的未命中检查对目标清单、状态记录与磁盘路径的并集进行；三者都没有命中时才警告，只在某一侧命中不警告。

### 4.5 工作区分类与统计

分类表以契约的「工作区模式的分类」为准。`records` 只取 `assets/minecraft/` 下的记录；其余不参与比较。实现按每个路径取五个量：

- `has_record`：状态有记录；
- `has_target`：裁剪后的目标清单有该路径；
- `disk`：磁盘扫描有该路径；
- `physical`：`has_record` 时调用 `workspace.physical`，得到 `missing` / `unchanged` / `modified`；无记录时为 `None`；
- `hash_same`：`has_record` 且 `has_target` 且 `record.hash == target.hash`。

三集合都按 `match_key` 建索引；同一 case-key 的多条磁盘路径按路径排序取第一条；状态与目标清单的同 case-key 重复条目也只保留排序后的第一条；输出保留条目的原路径。

统计口径：

| 统计 | 条件 | 输出 |
|---|---|---|
| N 已改动 | `has_record` 且 `physical == "modified"` | 工作区提示 1 |
| M 无快照记录 | `not has_record` 且 `disk` | 工作区提示 2 |
| K 无记录同路径 | `not has_record` 且 `disk` 且 `has_target` | 工作区提示 2 的后半句 |
| R 可移除 | `has_record` 且 `not has_target` 且 `physical == "unchanged"` | 工作区提示 3 |
| U 可更新 | `has_record` 且 `has_target` 且 `disk` 且 `physical == "unchanged"` 且 `not hash_same` | 工作区提示 4 |

记 `missing`：`has_record` 时为 `physical == "missing"`，无记录时为 `not disk`。

三个列表：

- `only_workspace`：`not missing` 且 `not has_target`；包含「有记录且未改动（R）」与「无记录的用户文件」；
- `only_target`：`has_target` 且 `missing`；包含有记录但磁盘缺失、无记录且磁盘缺失；
- `changed`：`has_record` 且 `has_target` 且（`physical == "modified"` 或（`physical == "unchanged"` 且 `not hash_same`）），或 `not has_record` 且 `has_target` 且 `disk`。

`same` 只计 `has_record` 且 `has_target` 且 `physical == "unchanged"` 且 `hash_same`。无记录的同路径文件即使内容恰好一致，也归 `changed`，不计 `same`。

`has_record` 且 `not has_target` 且 `missing` 是陈旧记录：不输出、不计数。`missing` 以 `stat` 结果为准；扫描后消失的文件按缺失处理。

无记录文件不读内容；已改动文件由 `physical` 的按需哈希判定，判定后不再与目标哈希比较。

### 4.6 输出

`DiffResult` 携带：

- `mode`、`left`、`right`、`left_index`、`right_index`；
- `only_left`、`only_right`、`changed`、`same`；
- `elapsed`、`show_all`；
- `scope_only`、`scope_exclude`、`inferred_ranges`、`covers_all`、`fallback_full`；
- 工作区模式的 `stats`；
- `same_index`、`rename_notes`、`events`。

渲染顺序：

1. 比较头：
   - 两版本：`比较：<A>（索引 <ia>）→ <B>（索引 <ib>）`；
   - 工作区：`比较：当前工作区（<state.version>，索引 <state.index>）→ <version>（索引 <index>）`。
2. 计数：两版本为「仅 A 有 / 仅 B 有 / 两侧同名但内容不同 / 两侧相同」；工作区为「仅工作区有 / 仅目标有 / 同名但内容不同 / 工作区与版本相同」。计数为 0 也输出。
3. `耗时 X.X 秒`。
4. 范围提示：
   - 显式 `--only` / `--exclude`：按契约「范围提示」的三行文案；
   - 推断：`fallback_full` 时输出「工作区没有文件记录，按全量目标比较」；否则 `inferred_ranges` 非空且 `not covers_all` 时输出「目标侧只比较工作区已有范围」。
   - 推断范围列表按路径的 Unicode 码位升序；超过 5 个时列前 5 个并追加「等 N 个范围」，N 为范围总数。
5. 工作区提示：按 N、M/K、R、U 的顺序，只输出非零行。
6. 同索引提示：仅两版本模式且 `left_index == right_index`。
7. 1.13 提示：`rename_notes` 逐行输出。
8. 三类列表：非空才输出；标题见契约；路径行两个空格缩进；`page` 截断，截断提示 `omit_note` 也缩进两个空格；`--all` 不截断。

`same` 不输出列表。范围未命中警告走 stderr，由事件重放；不在 `DiffResult` 里重复。

### 4.7 1.13 提示

`app.diff_hints.rename_hints(only_left, only_right, changed)`：

```
left  = set(only_left)  | set(changed)
right = set(only_right) | set(changed)

对每一对（旧目录, 新目录）：
  n = count(path in left  if path.startswith(旧目录))
  m = count(path in right if path.startswith(新目录))
  n > 0 且 m > 0 → 输出一行
```

两对按 blocks、items 的顺序输出。提示文案按契约「跨 1.13 的目录改名提示」；n、m 是差异集合中的路径数，不是两侧全部文件数。范围排除了纹理目录时自然不命中。

### 4.8 只读与缓存

- 两版本模式不读、不写 `.mcasset/`；可在任意目录执行。
- 工作区模式只读 `state.json` 与资源文件；不写状态、不把 `physical` 刷新的 `size` / `mtime_ns` 落盘。
- 清单缓存是唯一写入：命中复用，过期或 `--rebuild` 时重建并覆盖；两版本模式 A、B 各一份，工作区模式只有目标一份。
- 清单缓存写入失败按 8 处理；清单损坏 11；schema 过新 10。
- 差异不是错误：三类计数非 0 时退出码仍为 0。

### 4.9 错误与提示

- 两版本相同：
  - 消息：`两个版本相同（<version>），没有可比较的差异。`
  - 提示：`如需查看当前工作区与 <version> 的差异，请只给一个版本：mcasset diff <version>。`
- 工作区无 `.mcasset/` 或 `state.json`：
  - 消息：`当前目录不是已检出的工作区，无法比较。`
  - 提示：`请先执行 mcasset checkout <版本>，或给出两个版本进行比较（mcasset diff <版本A> <版本B>）。`
- `state.repo` 与配置不一致：沿用 checkout 的目录冲突消息，退出码 7。
- 实例错误：`pick_instance` 的提示使用传入的 `flag`；`--instance` / `--instance-a` / `--instance-b` 分别出现在对应提示里。
- 范围参数：全角逗号 / 顿号 / 空取值 → 1；范围前缀零匹配只警告，不改变退出码。
- 读取工作区文件失败：`workspace.physical` 抛 8，带路径与「可能被占用」的提示；命令中止，不写状态。
- 不新增退出码；差异返回 0。

---

## 5. 需要回写的权威文档

| 文档 | 要回写的内容 | 本轮 |
|---|---|---|
| [`docs/contract/commands/diff.md`](../../contract/commands/diff.md) | 子包单层推断、顶层文件精确范围、显式范围可深于子包 | 已写 |
| [`docs/contract/concepts.md`](../../contract/concepts.md) | 术语表新增「子包」 | 已写 |
| [`docs/requirement.md`](../../requirement.md) | FR-07 改为双模式；AC-16 从「同索引三类计数均为 0」改为「已知差异 + 同索引不短路」；新增 AC-30–AC-33 | 已写 |
| [`docs/decisions.md`](../../decisions.md) | 新增 diff 的双模式、子包单层推断、jar SHA-1、1.13 证据触发、实例开关、同版本拒绝等决策（D-17–D-21） | 已写 |
| [`docs/architecture.md`](../../architecture.md) | diff 的数据流、`manifest.compare` / `workspace.ranges` / `workspace.compare` / `app.diff` 的落点 | 已写 |
| [`docs/contract/commands/checkout.md`](../../contract/commands/checkout.md)、[`export.md`](../../contract/commands/export.md)、[`list.md`](../../contract/commands/list.md)、[`errors.md`](../../contract/errors.md) | 同索引提示从「产出完全相同」改为「索引资源相同；jar 内资源可能不同」 | 已写 |
| [`README.md`](../../../README.md)、[`AGENTS.md`](../../../AGENTS.md) | 命令表与命令列表加入 `diff` | 已写 |
| [`docs/STATUS.md`](../../STATUS.md) | 任务收口五节与提交哈希 | 收口提交 |

---

## 6. 实现落点

```text
src/mcasset/manifest/compare.py（新） — ManifestDiff、compare(a, b)；纯函数，不读写文件
src/mcasset/workspace/ranges.py（新） — SubpackageSelection、infer_subpackages、scan_disk、clip_target、covers_all；路径前缀复用 paths.MINECRAFT_PREFIX；只碰工作区路径
src/mcasset/workspace/compare.py（新） — WorkspaceStats、WorkspaceDiff、compare(target_files, records, disk, root)；调用 workspace.physical
src/mcasset/paths.py（改） — match_key(path)；iter_files(root)（递归、排序、跟随符号链接、防环）
src/mcasset/app/diff_model.py（新） — Request、DiffResult；字段见 4.6
src/mcasset/app/diff.py（新） — run、_versions、_workspace、参数校验、结果组装；必要时拆 diff_versions / diff_workspace
src/mcasset/app/diff_hints.py（新） — rename_hints(only_left, only_right, changed)
src/mcasset/app/steps.py（改） — pick_instance(..., flag="--instance")；错误提示使用 flag
src/mcasset/cli/parser.py（改） — 注册 diff 子命令与参数；epilog 加入 diff
src/mcasset/cli/dispatch.py（改） — diff → cli.commands.diff
src/mcasset/cli/commands/diff.py（新） — argparse.Namespace → Request；重放事件；调用 render；返回 0
src/mcasset/cli/render/diff.py（新） — 比较头、计数、耗时、范围提示、工作区提示、同索引提示、1.13 提示、三类列表
tests/test_manifest_compare.py（新） — 清单比较与 1.13 提示
tests/test_workspace_compare.py（新） — 子包推断、目标裁剪、十类分类、统计、iter_files
tests/test_cli_diff.py（新） — 两版本 / 工作区 / 部分检出 / 退出码 / 截断的端到端
```

`app/diff` 不导入 `argparse`；`cli.commands.diff` 不直接 `print`；`cli.render.diff` 不导入 `manifest` / `workspace` / `repo`。所有新增 Python 文件不超过 250 行。

---

## 7. 测试清单

| # | 用例 | 对应 |
|---|---|---|
| T1 | `manifest.compare`：only A / only B / changed / same；`size`、`source` 不同但 `hash` 相同仍算 same；前缀外路径被忽略 | 契约「两版本模式的分类」；AC-16 |
| T2 | `infer_subpackages`：`textures/block/...` → `textures`；`textures/block` + `textures/item` → `textures`；`sounds/mob/creeper/...` → `sounds`；`sounds.json` → 顶层文件；空状态 → 空选择 | 契约「工作区范围推断」；待新增验收 |
| T3 | `clip_target`：子包内条目保留；范围外但磁盘同路径的条目保留；范围外且无磁盘同路径的条目丢弃；顶层文件精确匹配 | 契约「工作区范围推断」 |
| T4 | `workspace.compare` 十类分类；N/M/K/R/U 统计；陈旧记录不计数；无记录同路径归 changed；无记录文件不读内容 | 契约「工作区模式的分类」「工作区提示」；待新增验收 |
| T5 | `match_key` / 大小写匹配：Windows 条件用例，状态、目标、磁盘大小写不同仍归同一路径，输出原串 | 契约「比较范围与文件集合」；`compatibility.md` |
| T6 | `paths.iter_files`：递归、排序、目录与空目录不返回、符号链接跟随、环不重复展开 | 契约「比较范围与文件集合」；`compatibility.md` |
| T7 | `rename_hints`：旧、新路径分落两侧时输出；只有一侧时不输出；两对都命中时 blocks 在前 | 契约「跨 1.13 的目录改名提示」；待新增验收 |
| T8 | CLI 两版本：三类计数与列表；同索引提示；同版本退出 1；`--instance-a` / `--instance-b` 错误提示写对开关 | 契约「版本、实例与索引」「同索引提示」；AC-16 |
| T9 | CLI 工作区：检出后改、删、加文件；N/M/K/R/U 提示；状态与资源文件前后不变 | 契约「工作区模式的分类」「工作区提示」；AC-04、待新增验收 |
| T10 | CLI 部分检出：只检出 textures、sounds，未给范围，目标侧只比较两个子包；只检出 textures/block 时提示 `textures`；`sounds.json` 被保留 | 契约「工作区范围推断」；待新增验收 |
| T11 | CLI 显式范围：`--only textures/block` 只比较该前缀；范围提示；零匹配警告；`--exclude` 同理 | 契约「范围提示」 |
| T12 | CLI 1.13：合成旧 `textures/blocks`、新 `textures/block`，输出两行提示（或对应命中行） | 契约「跨 1.13」；待新增验收 |
| T13 | CLI 截断：21 条差异，默认 20 行 + `…（共 21 项，用 --all 显示全部）`；`--all` 全量 | 契约「输出」 |
| T14 | CLI 退出码：未配置 2；版本未找到 4；无状态 1；仓库不一致 7；实例 9；状态损坏 11；有差异 0 | 契约「退出码」 |
| T15 | `pick_instance` 的 `flag`：`--instance-a` / `--instance-b` 出现在提示；checkout / export 默认 `--instance` 文案不变 | 契约「版本、实例与索引」；AC-09 |
| T16 | 结构门禁：`uv run pytest -q`、`check/gate.py commit`、`check/gate.py push`；新增文件分层与 250 行限制 | AGENTS.md「约束」 |
| T17 | 真实仓库手工冒烟：`1.18.1` vs `1.18.2` 报出 jar 内 73 条内容不同与 1 条仅 `1.18.2` 有；`1.21.7` vs `1.21.8` 为 0；部分检出工作区验证子包提示 | AC-16；需求 11.1 |

---

## 8. 提交拆分

按最小改动原子拆分提交：

1. `docs(contract): 定义 diff 的子包范围与术语` — `diff.md` + `concepts.md`。
2. `docs(spec): 增加 diff 实现规格` — 本文件。
3. `feat(manifest): 增加清单差异比较` — `manifest/compare` + T1。
4. `feat(workspace): 增加子包范围与工作区差异分类` — `workspace/ranges`、`workspace/compare`、`paths` + T2–T6。
5. `feat(cli): 增加 diff 命令` — `app/diff*`、`cli/parser`、`cli/dispatch`、`cli/commands/diff`、`cli/render/diff`、`app/steps` + T7–T15。
6. `docs: 回写 diff 验收与决策` — `requirement.md`、`decisions.md`、`architecture.md`、`checkout.md`、`export.md`、`README.md`、`AGENTS.md`。

每个提交按 Conventional Commits，标题之外写正文；不把文档、重构、功能混在同一提交。`STATUS.md` 在实现任务收口时整体重写，不随中间提交变化。

---

## 9. 非目标与遗留

- 已改动文件不读内容与目标比对；无快照记录的同路径文件不读内容，直接归「同名但内容不同」。这是本轮明确接受的能力降级。
- objects 条目只检查对象文件存在，不校验内容与索引哈希一致；索引哈希视为内容身份。
- 同版本不同实例之间的比较不在本命令范围；两版本模式拒绝解析到同一版本。
- 推断只覆盖状态记录中已有的子包与顶层文件；目标新增的子包或顶层文件不会报为「仅目标版本有」，需要显式 `--only`。
- 推断是子包级近似：只检出 `textures/block` 时也按整个 `textures` 比较；需要精确到子目录时显式 `--only textures/block`。
- 顶层文件不属于子包，按精确路径保留；目标新增的顶层文件若状态中没有，需要显式 `--only <文件>`。
- 符号链接按 `compatibility.md` 跟随；目录环用 realpath 去重，重复目录不展开，不额外警告。
- 大小写不敏感文件系统上，同一 case-key 的多条磁盘路径按路径排序取第一条；不新增警告。
- 不提供 `--json`、不输出差异体积、不提供 `--dry-run`；diff 总是写清单缓存。
- `checkout` / `export` / `list` 的同索引提示已按新口径统一，命令的比较逻辑与检出行为不变。
- `docs/requirement.md` 的 FR-07 / AC-16 与 `decisions.md`、`architecture.md`、`README.md`、`AGENTS.md` 已同步。
- 版本号本轮不动。

---

## 10. 完成判据

- [x] `docs/contract/commands/diff.md` 写入子包单层推断与顶层文件规则。
- [x] `docs/contract/concepts.md` 术语表新增「子包」。
- [x] `manifest.compare` 与 T1 通过。
- [x] `workspace.ranges` / `workspace.compare` 与 T2–T6 通过。
- [x] `paths.match_key` / `paths.iter_files` 与 T5–T6 通过。
- [x] `app.diff` / `app.diff_model` / `app.diff_hints` 与 T7 通过。
- [x] `cli.parser` / `cli.dispatch` / `cli.commands.diff` / `cli.render.diff` 与 T8–T14 通过。
- [x] `pick_instance` 的 `flag` 与 T15 通过；checkout / export 既有用例不回归。
- [x] `uv run pytest -q` 全绿；`check/gate.py commit` 与 `check/gate.py push` 通过。
- [x] `docs/requirement.md`、`decisions.md`、`architecture.md`、`checkout.md`、`export.md`、`README.md`、`AGENTS.md` 回写完成。
- [x] 真实仓库手工冒烟完成，AC-16 与待新增的工作区 / 子包验收的证据记录在案。
- [x] 任务收口时重写 `docs/STATUS.md` 五节，变更说明引用已存在的提交；不使用 `amend` 回填。
