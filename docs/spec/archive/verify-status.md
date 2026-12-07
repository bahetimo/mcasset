# verify 与 status 实现规格（FR-08、FR-09）

- 轮次：2026-12-07
- 状态：已实现
- 上位契约：[`docs/contract/commands/verify.md`](../../contract/commands/verify.md)、[`docs/contract/commands/status.md`](../../contract/commands/status.md)；[`docs/requirement.md`](../../requirement.md) 的 FR-08、FR-09
- 定位：把两份 command 契约细化到可实现、可测试的粒度，记录本轮对「从既有实现中分离」的取舍。**不替代契约**：契约与需求优先；需要回写的权威文档见下文。
- 归档说明：2026-12-07 起本文件归入 `archive/`，正文保留原样；文中的章节号、路径与 STATUS 小节按写作时点理解。现行契约见 [`docs/contract/commands/verify.md`](../../contract/commands/verify.md)、[`status.md`](../../contract/commands/status.md)。未勾项：STATUS 收口在后续提交完成。

---

## 1. 范围

| 做 | 不做 |
|---|---|
| `verify <版本>` / `verify` / `verify --total` 三种形态 | 生成、重建或刷新清单缓存；`--rebuild` |
| objects 与 jar 条目的存在性、体积核对 | 重算内容 SHA-1；索引条目与清单逐条对账 |
| 清单过期、索引漂移、索引不可解析的警告 | 修改清单缓存、仓库或工作区 |
| `status` 的记录数、已修改、缺失统计与列表 | 扫描磁盘、统计用户自建文件 |
| `--all` 截断；退出码 13 | `--json`、范围限定、实例选择 |
| 删除只写不读的 `Plan.refreshed`，收口 S-04 | 修改 checkout / export / diff 的既有行为 |
| 测试、文档回写、真实仓库只读冒烟 | 版本号变更（只在发布节点升） |

---

## 2. 数据来源与分层

### 2.1 调用顺序

`verify <版本>`：

```
cli → cli.commands.verify
    → settings.load_config()（2 / 10 / 11）
    → repo.load_scan()（2 / 10 / 11）
    → steps.resolve_version(版本, show_all, scan)（4）
    → 仓库路径存在性检查（2）
    → manifest.load(cache_path(版本))（1 / 10 / 11）
    → manifest.verify.verify(manifest, repo_root)（8）
    → app.verify._index_warnings（4 转警告）
    → cli.render.verify
```

`verify`（省略版本）：

```
cli → cli.commands.verify
    → workspace.load_state(root)（1 / 10 / 11）
    → 状态记录的 repo 存在性检查（2）
    → manifest.load(cache_path(state.version))（1 / 10 / 11）
    → manifest.verify.verify(manifest, state.repo)（8）
    → app.verify._index_warnings
    → cli.render.verify
```

`verify --total`：

```
cli → cli.commands.verify
    → settings.load_config()（2 / 10 / 11）
    → 配置的 repo 存在性检查（2）
    → manifest.manifest_dir() + paths.listdir
    → 逐份 manifest.load（单项 10 / 11）
    → 逐份 manifest.verify.verify（单项 8）
    → 按 version 自然序 / 文件名排序
    → 汇总退出码
    → cli.render.verify
```

`status`：

```
cli → cli.commands.status
    → workspace.load_state(root)（1 / 10 / 11）
    → workspace.audit.audit(state, root)（8）
    → cli.render.status
```

`root` 取 `paths.normalize(os.getcwd())`；与 export / diff 的工作区模式一致。`verify` 省略版本与 `status` 都在当前目录执行，不接受路径参数。

### 2.2 分层

| 模块 | 职责 | 允许导入 |
|---|---|---|
| `manifest.verify` | 单份清单的引用核对：objects、jar、jar 元数据；纯查询 | `manifest`、`repo`、`paths`、`errors` |
| `workspace.audit` | 状态记录逐条走 `physical`，汇总已修改 / 缺失 | `workspace`、`paths`、`errors` |
| `app.verify_model` | `Request`、`Report`、`Unreadable`、`Result` | `app`、基础层 |
| `app.verify` | 三种形态的编排、索引警告、结果与退出码 | `app`、`repo`、`manifest`、`workspace`、`settings`、`paths`、`errors` |
| `app.status` | 读状态、调用 audit、组装结果 | `app`、`workspace`、`paths`、`errors` |
| `cli.commands.verify` | 参数 → `Request` → 用例 → 渲染 → 退出码 | `app`、`cli`、`errors` |
| `cli.commands.status` | 参数 → 用例 → 渲染 → 0 | `app`、`cli`、`errors` |
| `cli.render.verify` | 单份 / 汇总的文本输出 | `app`、`cli`、`text`、`paths` |
| `cli.render.status` | 五行摘要与两个列表 | `app`、`cli`、`text`、`paths` |

- `manifest.verify` 不导入 `workspace` / `app` / `cli`。
- `workspace.audit` 不导入 `repo` / `manifest` / `app` / `cli`。
- `cli.render.*` 不导入 `repo` / `manifest` / `workspace`；只消费 app 的结果模型。
- 所有新增文件不超过 250 行；`app.verify` 若接近上限，把 `--total` 拆到 `app.verify_total`，`run` 只保留分派。

### 2.3 数据形状

- `manifest.Manifest`：`version`、`index`、`jar_source`、`jar_size`、`jar_mtime_ns`、`files: dict[str, Entry]`；`Entry` 有 `hash` / `size` / `source`。
- `workspace.State`：`repo`、`version`、`index`、`checked_out_at`、`files: dict[str, Record]`；旧格式记录可能缺 `size` / `mtime_ns`。
- `ReferenceReport`：`total`、`missing`、`size_mismatch`、`unverifiable`、`jar_missing`、`jar_meta`（`"size"` / `"mtime"` / `None`）、`jar_abs`。
- `Report`：展示所需的清单身份与 `ReferenceReport` 的投影，另带 `warnings: tuple[str, ...]`（不含 `警告：` 前缀）。
- `Unreadable`：`label`、`reason`、`exit_code`；用于 `--total` 中无法读取的清单或来源 jar。
- `Result`：`mode`（`single` / `total`）、`report`、`items`、`show_all`、`exit_code`。

---

## 3. 本轮决策

| # | 决策 | 理由 |
|---|---|---|
| 1 | `verify` 只读加载缓存清单，绝不调用 `obtain_manifest` | `obtain_manifest` 在清单过期时会重建并覆盖缓存，而「缺文件」恰在重建时被跳过、从新清单消失；那会把待验证的证据抹掉 |
| 2 | 清单过期只警告，仍按当前仓库逐条核对；不改变退出码 | 过期说明检出时会重建，不说明引用缺失；直接失败会让「jar 被启动器碰过但内容完整」误报为坏 |
| 3 | 三种形态：版本（配置仓库）、省略版本（状态记录的仓库）、`--total`（全部缓存，配置仓库） | 版本形态服务仓库侧，省略版本服务「我这快照还能不能复现」，`--total` 服务全局巡检；两种仓库来源分开，避免把配置仓库强加给工作区快照 |
| 4 | `--total` 扫描缓存目录的全部 `.json`，忽略 `.tmp-` 前缀与非 JSON；按 `version` 自然序排序，无法读取的按文件名排最后 | 临时文件是原子写入的残留；自然序与 `list` 一致，用户能按版本定位 |
| 5 | `--total` 一律按当前配置的仓库校验，不读扫描结果 | 清单缓存不记录仓库路径；扫描结果只能判断「版本属于当前仓库」，不能证明缓存来源。限制写进契约的准确性边界 |
| 6 | 只核对存在性与体积，不重算 SHA-1 | 重算等于全量读 objects（约 600 MB），verify 会变成第二次检出；体积能发现截断与大部分替换，内容级一致性留给未来的显式开关 |
| 7 | jar 不存在时，jar 条目全部计「无法校验」，只输出一行；不逐条列路径 | jar 缺失会让上千条同时失败，逐条列没有信息增量；退出码 13 仍能表达「校验未通过」 |
| 8 | jar 存在但无法打开按退出码 8；单份模式中止，`--total` 记该份「无法读取」并继续 | 损坏 jar 是读取失败，不是引用缺失；`--total` 不应因一份坏缓存放弃其余 |
| 9 | 索引解析失败只警告，不中止 | 缓存清单本身自包含，索引只影响重建；版本 json 或索引文件缺失不应阻止核对已有清单 |
| 10 | 新增退出码 13，表示「校验完成但引用缺失 / 不符 / 无法校验」 | 与 8（读写失败）语义分开；脚本能区分「工具没读成」与「读成了，但清单不再可复现」 |
| 11 | `status` 只读 `state.json`，不读配置、扫描、清单，不访问仓库 | 状态文件自包含快照的版本与仓库；配置被改或仓库被移走时，status 仍应能报告手上这份快照 |
| 12 | `status` 不扫描磁盘，不统计用户自建文件；文件数 = 状态记录数 | FR-09 只要求快照版本、文件数、已修改文件数；扫描磁盘会让 status 变成 diff 的一部分，也与「查询快照」语义不符 |
| 13 | `status` 不回写 `physical` 刷新的 `size` / `mtime`；有改动也退出 0 | 查询不应产生副作用；已修改 / 缺失是答案，不是错误 |
| 14 | 删除 `Plan.refreshed`，而不是给 `status` 使用 | status 只读，没有「本次是否写盘」的概念；保留只写不读的字段违反「不预留半成品接口」。删除字段、两处累积与一条断言，不影响 checkout 行为 |
| 15 | 新增 `workspace.audit`，不修改 `app/export.py` 的既有循环 | 变更局部性：新增命令只新增文件；export 的循环还负责收集体积，和 status 的纯统计不同，强行共用一个函数会把两种职责绑死 |
| 16 | 不提供 `--json`；`--all` 只控制列表截断 | 契约本轮只定义文本；JSON 会额外冻结字段名与空值口径，留到有脚本需求时再加 |

---

## 4. 行为规格

### 4.1 语法

```
mcasset verify [版本] [--total] [--all]
mcasset status [--all]
```

| 参数 | 行为 | 冲突 |
|---|---|---|
| `verify [版本]` | 省略时取当前工作区 `state.version` | 与 `--total` 同时给出 → 1 |
| `verify --total` | 校验缓存目录全部清单；不读 `.mcasset/` | 同上 |
| `verify --all` | 缺失 / 体积不符列表不截断 | 无列表时无效果 |
| `status --all` | 已修改 / 缺失列表不截断 | 无列表时无效果 |

两个命令都不接受 `--instance` / `--rebuild` / `--only` / `--exclude` / `--json`；未知参数按退出码 1。`verify --total` 与版本参数的互斥在 `app.verify.run` 入口判断，不依赖 argparse 的互斥组。

### 4.2 单份清单的判定顺序

给出版本：

| 顺序 | 检查 | 失败 |
|---|---|---|
| 1 | `config.json` | 2 / 10 / 11 |
| 2 | `repo-scan.json` | 2 / 10 / 11 |
| 3 | 解析版本 | 4 |
| 4 | 配置仓库路径是目录 | 2 |
| 5 | 清单缓存存在 | 1 |
| 6 | 清单缓存可读、schema 不高于本工具 | 11 / 10 |
| 7 | 清单 `version` 等于请求版本 | 11 |
| 8 | 引用核对 | 8 / 13 / 0 |

省略版本：

| 顺序 | 检查 | 失败 |
|---|---|---|
| 1 | `.mcasset/state.json` 存在且可用 | 1 / 10 / 11 |
| 2 | 状态记录的 `repo` 是目录 | 2 |
| 3 | 清单缓存存在 | 1 |
| 4 | 清单缓存可读、schema 不高于本工具 | 11 / 10 |
| 5 | 清单 `version` 等于 `state.version` | 11 |
| 6 | 引用核对 | 8 / 13 / 0 |

- 省略版本不读配置、不读扫描结果；`state.repo` 是唯一仓库依据。
- 版本不一致按退出码 11 处理：缓存文件本身可能被替换，继续核对会给出错误归属。
- 清单缓存不存在时只报 1，不生成、不写缓存；消息与提示见契约「关键消息」。

### 4.3 引用核对算法

`manifest.verify.verify(manifest, repo_root)`：

1. `jar_rel = repo.instance_jar_rel(manifest.jar_source)`，`jar_abs = repo_root / jar_rel`。
2. `meta = paths.stat_ns(jar_abs)`：
   - `None` → `jar_missing = True`，`unverifiable = count(entry.source == "jar")`，`jar_meta = None`；
   - 否则 `(size, mtime_ns)`：先比 `manifest.jar_size != size` → `jar_meta = "size"`；否则调用 `manifest.is_stale(manifest, manifest.version, manifest.index, manifest.jar_source, size, mtime_ns)`，为真 → `jar_meta = "mtime"`。版本 / 索引 / 实例与自身比较必相等，`is_stale` 此时只可能因 mtime 触发，避免复制 2 秒容差。
3. jar 存在时打开一次，建立 `members: dict[str, int]`：
   - `repo.open_jar(jar_abs)` 打开失败 → 8；
   - 跳过 `info.is_dir()`；键为 `repo.member_name(info.filename)`，值为 `info.file_size`；
   - 同名归一条目以最后一个为准（与生成清单的写入顺序一致）。
4. 按 `sorted(manifest.files)` 逐条核对：
   - `source == "objects"`：`paths.stat_ns(repo.object_path(repo_root, entry.hash))`；`None` → 缺失；`size != entry.size` → 体积不符。
   - `source == "jar"`：jar 缺失时跳过（已计入 `unverifiable`）；否则 `members.get(path)` 为 `None` → 缺失；与 `entry.size` 不等 → 体积不符。
5. 返回 `ReferenceReport`；三个列表天然按路径升序，不重复排序。

对象路径只做存在性与体积检查，不读内容。jar 条目的 `file_size` 是未压缩体积，压缩方式变化不会造成误报。

### 4.4 索引与过期警告

`app.verify._index_warnings(manifest, repo_root)`：

```
version = manifest.version
try:
    current, tried = repo.resolve_index_of(repo_root, repo.instance_jar_rel(manifest.jar_source))
except McassetError as err:
    if err.exit_code != EXIT_VERSION_NOT_FOUND: raise
    detail = err.message.rstrip("。")
    return [f"版本 {version} 无法解析当前索引（{detail}）；清单仍可校验。"]
if current is None:
    detail = "、".join(tried) if tried else "没有可尝试的索引候选"
    return [f"版本 {version} 无法解析当前索引（已尝试 {detail}）；清单仍可校验。"]
if current != manifest.index:
    return [f"版本 {version} 的索引与清单不一致（清单 {manifest.index}，当前 {current}）。"]
return []
```

- 索引解析失败（版本 json 缺失、索引文件缺失、无候选）都只警告；`resolve_index_of` 的 4 被就地转成警告，不冒泡。
- 版本 json 缺失时 `err.message` 已说明原因；去掉句末句号后再嵌入，避免「。。」。
- 过期警告由 `jar_meta` 生成，顺序在索引警告之前：
  - `"size"`：`版本 <v> 的清单与仓库的 jar 不一致（体积 <旧> → <新>），清单可能已过期；检出时会重建。`
  - `"mtime"`：`版本 <v> 的清单与仓库的 jar 不一致（mtime 已变化），清单可能已过期；检出时会重建。`
- `jar_missing` 时不输出过期警告；「无法校验」行已说明 jar 不存在。

### 4.5 `--total`

1. 读配置、检查仓库路径；失败同单份的 2 / 10 / 11。
2. `directory = manifest.manifest_dir()`；不存在 → 空结果。存在的目录用 `paths.listdir` 取直接子项，只保留普通文件并过滤：
   - 以 `.tmp-` 开头；
   - 不以 `.json` 结尾。
3. 逐份 `manifest.load(path)`：
   - 返回 `None`（扫描后消失）→ `Unreadable(label, "清单文件在扫描后消失", 11)`；
   - 抛 10 / 11 → `Unreadable(文件名去 `.json`, err.message.rstrip("。"), err.exit_code)`；
   - 其他异常不吞。
4. 可读清单调用 `_report`；`manifest.verify.verify` 抛 8 → `Unreadable(文件名去 `.json`, err.message.rstrip("。"), 8)`；其余异常不吞。用缓存文件名而不是清单版本作标签，保证无法读取项统一排在最后。
5. 排序：可读按 `(natural_key(version), version)`；无法读取按 `label`；两组拼接，无法读取在后。
6. 空目录：`Result(mode="total", items=())`，输出「没有清单缓存。」，退出 0。
7. 退出码：
   - 存在 `Unreadable.exit_code == 10` → 10；
   - 否则存在 11 → 11；
   - 否则存在 8 → 8；
   - 否则任一 `Report.has_issues` → 13；
   - 否则 0。
8. `--total` 不读 `.mcasset/` 与 `repo-scan.json`；清单的 `version` 取自缓存内容，不解析用户输入。

`Report.has_issues` 定义为 `missing` 或 `size_mismatch` 非空，或 `unverifiable > 0`。

### 4.6 `status` 判定与统计

1. `state = workspace.load_state(root)`；`None` 时分两种：
   - `paths.is_dir(root / ".mcasset")` 为假 → 1，消息「当前目录不是已检出的工作区。」；
   - 为真 → 1，消息「当前目录的检出未完成（存在 .mcasset/，但没有状态记录）。」。
2. `workspace.audit.audit(state, root)`：
   ```
   for path in sorted(state.files):
       status, _ = workspace.physical(root, path, state.files[path])
       if status == "modified": modified.append(path)
       elif status == "missing": missing.append(path)
   return Audit(len(state.files), tuple(modified), tuple(missing))
   ```
3. `physical` 抛 8 时直接中止，消息带路径与「可能被占用」提示；不写状态。
4. `total = len(state.files)`，不是磁盘上的实际文件数；用户自建文件没有记录，不统计。
5. 旧格式记录（`Record.size` / `mtime_ns` 为 `None`）由 `physical` 全量哈希判定；结果不写回。

### 4.7 输出

`verify` 单份：

```
校验清单：<version>（索引 <index>，来源 <jar_source>，<N> 条）
引用完好：<N> 条
```

有问题时按「缺失 → 体积不符 → 无法校验」输出非零项：

```
缺失 <A> 条：
  <path>
体积不符 <B> 条：
  <path>
无法校验 <C> 条：版本 jar 不存在：<jar_abs>
```

- 「引用完好」只在三类计数全为 0 时出现。
- 列表按路径 Unicode 码位升序；路径缩进两个空格；截断提示也缩进两个空格。
- 每类 `text.page` 截断；`omit_note` 文案由 `text` 统一生成。
- 警告在结果之后逐条 `console.warn`。
- 退出码：`Report.has_issues` → 13，否则 0；jar 无法打开在 `_report` 阶段已按退出码 8 抛出。

`verify --total`：

```
校验全部清单缓存：<S> 份（仓库 <repo>）
<version>：引用完好（<N> 条）
<version>：缺失 <A> 条、体积不符 <B> 条、无法校验 <C> 条（<N> 条）
  缺失：
    <path>
  体积不符：
    <path>
  无法校验 <C> 条：版本 jar 不存在：<jar_abs>
<label>：无法读取：<reason>
汇总：<S> 份清单，<ok> 份引用完好，<bad> 份有问题，<unreadable> 份无法读取
```

- 每份可读清单先输出一行结论；结论只列非零项，三类全为零时用「引用完好」；有问题时列表跟在结论后，标题缩进两个空格、路径缩进四个空格、截断提示缩进四个空格；「无法校验」行缩进两个空格，不列路径。
- 无法读取的项没有列表，只有一行 `label：无法读取：reason`。
- 汇总计数：`ok` = 无可读问题；`bad` = 有可读问题；`unreadable` = `Unreadable` 数；标题与汇总里的 `<S>` 是扫描到的缓存文件数（含无法读取），`ok + bad + unreadable = S`；每份结论里的 `<N>` 是该清单的条目总数。
- 警告在汇总之后统一输出，每条自带版本号。
- 退出码为 10 / 11 / 8 时，汇总后由命令层抛出 `McassetError`；顶层错误处理在 stderr 输出 `错误：<U> 份清单无法读取。` 与提示，具体原因已在逐份结果中给出。13 不抛错，直接返回退出码。
- 没有清单缓存时只输出 `没有清单缓存。`。

`status`：

```
工作区：<root>
仓库：<state.repo>
快照版本：<state.version>（索引 <state.index>）
检出时间：<state.checked_out_at>
文件：<N> 个，其中 <M> 个已修改、<K> 个缺失
已修改的文件：
  <path>
缺失的文件：
  <path>
```

- 前五行总是输出；仓库与检出时间取自状态记录，不检查仓库路径是否存在。
- 两个列表仅在计数大于 0 时输出；先已修改，后缺失；路径按 Unicode 码位升序，缩进两个空格；截断提示缩进两个空格。
- 全部走 stdout；没有警告输出。
- 有已修改 / 缺失时退出 0。

路径展示用 `paths.display`：工作区、仓库与 jar 路径转为正斜杠并去掉扩展前缀；状态记录里的版本、索引、检出时间与资源路径保持原串。

### 4.8 只读与写入

| 命令 | 读 | 写 |
|---|---|---|
| `verify` | 配置、扫描、清单缓存、状态（仅省略版本）、仓库 objects / jar / 版本 json / 索引 | 无 |
| `verify --total` | 配置、清单缓存目录、仓库 | 无 |
| `status` | `.mcasset/state.json`、工作区资源 | 无 |

- `open_jar` 只读打开，不会写 jar；`stat_ns` / `sha1_file` 只读。
- `status` 忽略 `physical` 返回的刷新记录；状态文件的 `size` / `mtime_ns` 不更新。
- 不创建 `.mcasset/`、`manifests/` 或 `MCASSET_HOME`；空缓存目录只报告，不生成。

### 4.9 错误与消息

- 新增 `EXIT_REFERENCE_MISSING = 13`；`docs/contract/errors.md` 的错误码表同步增加一行，并说明「13 是校验结果，不是执行失败」。
- 单份模式：
  - 清单不存在 → 1，消息与提示用契约「关键消息」的第一段；
  - 无工作区状态 → 1，用契约「关键消息」的第二段；
  - `--total` 与版本同时给出 → 1，用第三段；
  - 配置仓库无效 → 2；省略版本时 `state.repo` 无效 → 2，用对应的两段；
  - 清单缓存版本不一致 → 11，用最后一段；
  - jar 无法打开 → 8，沿用 `open_jar` 的消息与提示。
- `--total` 的单份读取失败保留原始退出码，最终按退出码 10 → 11 → 8 → 13 → 0 取最高优先级；单项失败不中止其余清单。退出码为 10 / 11 / 8 时，渲染完成后由 `cli.commands.verify` 抛出 `McassetError`，消息为 `<U> 份清单无法读取。`，提示固定为 `请修复或删除对应的清单缓存后重试；来源 jar 无法打开的，先补全或重新下载该版本。`
- `status`：
  - 无 `.mcasset/` 与有 `.mcasset/` 无 `state.json` 用契约「缺少状态记录」的两段消息，均退出 1；
  - 状态损坏 → 11；schema 过新 → 10；`physical` 读取失败 → 8。
- 13 不抛错：结论与列表已在 stdout 报告；脚本用退出码判断。10 / 11 / 8 仍按错误规范输出两段式消息。

---

## 5. 需要回写的权威文档

| 文档 | 要回写的内容 | 本轮 |
|---|---|---|
| [`docs/contract/commands/verify.md`](../../contract/commands/verify.md)、[`status.md`](../../contract/commands/status.md) | 两种命令的完整行为 | 已写 |
| [`docs/contract/README.md`](../../contract/README.md) | 命令表、契约清单、`--all` 截断行 | 已写 |
| [`docs/contract/errors.md`](../../contract/errors.md) | 错误码表新增 13；说明它是校验结果而非执行失败 | 已写 |
| [`docs/requirement.md`](../../requirement.md) | FR-08 / FR-09 补输入、可观察输出、失败、契约与验收；功能清单与 R-03 状态更新；按场景补验收项（编号按序分配，覆盖契约「验收对应」列出的判据）；追踪表补行 | 已回写 |
| [`docs/decisions.md`](../../decisions.md) | 新增本轮决策：只读缓存、13、三形态、`--total` 的仓库口径、只核对存在性与体积、`status` 只读、删除 `Plan.refreshed` | 已回写 |
| [`docs/architecture.md`](../../architecture.md) | verify / status 的数据流、`manifest.verify` / `workspace.audit` / `app.verify` / `app.status` 的落点；现状表更新 | 已回写 |
| [`README.md`](../../../README.md)、[`AGENTS.md`](../../../AGENTS.md) | 命令表与快速开始加入 `verify` / `status`；「当前命令数」更新 | 已回写 |
| [`docs/note/Archive/2026-12-07-unused-plan-refreshed.md`](../../note/Archive/2026-12-07-unused-plan-refreshed.md) | 已移到 `Archive/`，状态改 `Archived`，结论写「status 只读，不需要该字段，已删除」 | 已归档 |
| [`docs/STATUS.md`](../../STATUS.md) | 任务收口五节与提交哈希 | 收口提交 |

与契约冲突时以契约为准；本表只记录需要同步的落点，不复制契约条文。

---

## 6. 实现落点

```text
src/mcasset/manifest/verify.py（新） — ReferenceReport、verify(manifest, repo_root)
src/mcasset/manifest/__init__.py（改） — 导出 ReferenceReport；不导出同名 verify 函数，避免遮蔽子模块
src/mcasset/app/verify_model.py（新） — Request、Report、Unreadable、Result
src/mcasset/app/verify.py（新） — run、_version、_workspace、_total、_report、_index_warnings
src/mcasset/app/status.py（新） — Request、Result、run
src/mcasset/workspace/audit.py（新） — Audit、audit(state, root)
src/mcasset/workspace/__init__.py（改） — 导出 Audit；audit 函数由 app 直接按子模块导入
src/mcasset/workspace/model.py（改） — 删除 Plan.refreshed
src/mcasset/workspace/plan.py（改） — 删除两处 refreshed 累积
src/mcasset/cli/parser.py（改） — 注册 verify / status；epilog 加两个命令
src/mcasset/cli/dispatch.py（改） — verify / status 分支
src/mcasset/cli/commands/verify.py（新） — Namespace → Request → run → render → 退出码
src/mcasset/cli/commands/status.py（新） — Namespace → run → render → 0
src/mcasset/cli/render/verify.py（新） — 单份 / --total 输出与警告
src/mcasset/cli/render/status.py（新） — 五行摘要 + 两个列表
src/mcasset/errors.py（改） — EXIT_REFERENCE_MISSING = 13
tests/test_manifest_verify.py（新） — 引用核对的单元用例
tests/test_workspace_audit.py（新） — 状态统计的单元用例
tests/test_cli_verify.py（新） — 三种形态、退出码、截断、只读的端到端
tests/test_cli_status.py（新） — 统计、缺少状态、只读、截断的端到端
tests/test_workspace.py（改） — 删除 refreshed 断言，保留元数据刷新断言
```

- `cli.commands.*` 不直接 `print`；输出经 `console` 与 render 分流。
- `cli.render.verify` 不导入 `manifest` / `repo` / `workspace`；只读 `app.verify_model`。
- `app.verify` 不导入 `argparse`；参数校验在入口函数完成。
- `manifest.verify` 只导入 `repo` / `paths` / `errors` / `manifest.model`，不导入 `workspace`。
- 所有新增 Python 文件不超过 250 行。

---

## 7. 测试清单

| # | 用例 | 对应 |
|---|---|---|
| T1 | `manifest.verify`：objects 与 jar 全部存在且体积一致 → `missing` / `size_mismatch` 为空，`unverifiable = 0` | 契约「校验内容」 |
| T2 | 删除 object → 该路径进 `missing`；截断 object（体积变小）→ 进 `size_mismatch`；其余条目不受影响 | 契约「校验内容」；退出码 13 |
| T3 | 删除 jar 条目 → `missing`；同名条目换成长度不同的内容 → `size_mismatch`；jar 内目录项不参与 | 契约「校验内容」 |
| T4 | 删除 jar → `jar_missing`，`unverifiable` 等于 jar 条目数，objects 仍照常核对 | 契约「校验内容」 |
| T5 | jar 写成非 ZIP → `open_jar` 抛 8 | 契约「退出码」 |
| T6 | jar mtime 超出 2 秒容差 → `jar_meta == "mtime"`；体积变化 → `"size"`；2 秒内 → `None` | 契约「校验内容」；`data-model.md` 的改动判定 |
| T7 | CLI 给出版本：`cfg` + `checkout` 后 `verify <版本>` → 0 与「引用完好」；删除 object / 截断 object / 重写 jar 少条目 → 13 与对应列表 | 契约「输出」「退出码」 |
| T8 | CLI 省略版本：检出后 `verify` → 0；无 `.mcasset/`、有 `.mcasset/` 无 `state.json` → 1；`state.repo` 不存在 → 2；缓存不存在 → 1 | 契约「判定顺序」「关键消息」 |
| T9 | 清单缓存损坏 → 11；schema 过新 → 10；清单 `version` 与请求不一致 → 11 | 契约「判定顺序」「退出码」 |
| T10 | 只 `touch` jar → 0 + 过期警告；索引 id 漂移 → 警告；索引文件或版本 json 缺失 → 「无法解析当前索引」警告，退出码不变 | 契约「校验内容」「准确性边界」 |
| T11 | `--total`：两份清单，一份完好一份缺对象 → 逐份结论 + 汇总，退出 13；混入损坏清单 → 11；损坏 + 缺失 → 11 优先 | 契约「`--total`」「退出码」 |
| T12 | `--total` 空缓存 → 「没有清单缓存。」退出 0；`.tmp-` 临时文件与非 JSON 被忽略 | 契约「`--total`」 |
| T13 | `verify` 前后仓库文件、清单缓存、状态文件的内容与 mtime 不变；不生成新缓存 | 契约「只读保证」；NFR-01 |
| T14 | 21 条缺失：默认 20 行 + `…（共 21 项，用 --all 显示全部）`；`--all` 全量；`--total` 每份清单同样截断 | 契约「输出」「`--total`」 |
| T15 | `workspace.audit`：未改动 / 已修改 / 缺失三类；`total` 是记录数；列表按路径升序 | 契约「统计口径」 |
| T16 | CLI `status`：检出后 0/0；改内容 → 1 个已修改；删文件 → 1 个缺失；`touch` → 0 个已修改；均退出 0 | 契约「输出」「退出码」 |
| T17 | `status` 无 `.mcasset/` 与有目录无 `state.json` 的两段消息；损坏 → 11；schema 过新 → 10；旧格式字符串记录可用 | 契约「缺少状态记录」「退出码」 |
| T18 | `status` 前后 `state.json` 与资源文件内容、mtime 不变；旧格式记录不被写回 | 契约「只读保证」 |
| T19 | `status` 21 条已修改：20 行 + 截断提示；`--all` 全量 | 契约「输出」 |
| T20 | 删除 `Plan.refreshed` 后 checkout / diff / export 用例全绿；`test_plan_refreshes_metadata_on_touch` 仍断言 `kept` 的 `mtime_ns` 被刷新 | 决策 14；S-04 |
| T21 | 结构门禁：`uv run pytest -q`、`check/gate.py commit`、`check/gate.py push`；新增文件分层与 250 行限制 | AGENTS.md「约束」 |
| T22 | 真实仓库只读冒烟：已有工作区执行 `status`；真实版本执行 `verify <版本>`、`verify`、`verify --total`；不删除、不改写真实仓库文件 | 需求 11.1；契约「只读保证」 |

T7–T14 的 CLI 用例用 `home` 夹具隔离 `MCASSET_HOME`，用合成仓库生成真实清单缓存；T22 只做只读操作，负例全部放在合成仓库。

---

## 8. 提交拆分

按最小改动原子拆分：

1. `docs(contract): 定义 verify 与 status 契约` — `commands/verify.md`、`commands/status.md`、`contract/README.md`。
2. `docs(spec): 增加 verify 与 status 实现规格` — 本文件。
3. `feat(manifest): 增加清单引用校验` — 新增 `manifest.verify` 模块与 `manifest` 包导出 + T1–T6。
4. `feat(workspace): 增加工作区状态统计` — 新增 `workspace.audit` 模块与 `workspace` 包导出 + T15。
5. `feat(cli): 增加 verify 命令` — `app/verify*`、`cli/parser`、`cli/dispatch`、`cli/commands/verify`、`cli/render/verify`、`errors.py` 的 13 + T7–T14。
6. `feat(cli): 增加 status 命令` — `app.status`、`cli/parser`、`cli/dispatch`、`cli/commands/status`、`cli/render/status` + T16–T19。
7. `refactor(workspace): 删除只写不读的 Plan.refreshed` — `workspace/model.py`、`workspace/plan.py`、`tests/test_workspace.py`、S-04 归档 + T20。
8. `docs: 回写 verify 与 status 的需求、决策与架构` — `errors.md`、`requirement.md`、`decisions.md`、`architecture.md`、`README.md`、`AGENTS.md`。
9. `docs: 收口 STATUS` — 整体重写 `docs/STATUS.md`。

每个提交按 Conventional Commits，标题之外写正文；不把文档、重构、功能混在同一提交。`STATUS.md` 只在最后收口时整体重写。

---

## 9. 非目标与遗留

- 不重算内容 SHA-1：对象或 jar 条目「体积相同但内容不同」检测不到；这是本轮明确接受的能力边界。
- 不重建清单：没有缓存就没有校验对象；`verify` 不提供 `--rebuild`，需要新清单时用 checkout / export。
- 清单缓存不记录仓库路径：`--total` 按当前配置的仓库校验，切换过仓库时可能把其他仓库的缓存报为缺失；不扩清单 schema。
- 索引只比较 id 与文件是否存在，不把索引条目与清单逐条对账；索引解析失败只警告。
- `status` 不扫描磁盘，不报告用户自建文件；那属于 diff 的工作区比较。
- `status` 按状态记录的路径直接判定，不额外做路径包含校验；NFR-09 的路径包含仍是独立待实现项，状态文件由本工具生成。
- `status` 不提供 `--json`、不支持部分路径查询；`--all` 只控制列表截断。
- 不修改 checkout / export / diff 的既有行为；`workspace.audit` 不复用 export 的循环，允许少量重复。
- `Plan.refreshed` 删除后，`plan()` 仍会把 `physical` 刷新的记录放进 `kept` / `removes` 的输入，checkout 的元数据刷新行为不变。
- 不新增 `--instance` / `--only` / `--exclude`；verify 只按清单记录的全部条目校验。
- 版本号本轮不动。

---

## 10. 完成判据

- [x] `docs/contract/commands/verify.md`、`commands/status.md` 与 `contract/README.md` 已评审；无待改条款。
- [x] `errors.md` 增加 13，`errors.py` 增加 `EXIT_REFERENCE_MISSING`，`docfacts` 通过。
- [x] `manifest.verify` 与 T1–T6 通过。
- [x] `workspace.audit` 与 T15 通过。
- [x] `app.verify`、`cli.commands.verify`、`cli.render.verify` 与 T7–T14 通过。
- [x] `app.status`、`cli.commands.status`、`cli.render.status` 与 T16–T19 通过。
- [x] `Plan.refreshed` 删除，S-04 归档，T20 与既有 checkout / diff / export 用例全绿。
- [x] `uv run pytest -q` 全绿；`check/gate.py commit` 与 `check/gate.py push` 通过。
- [x] `requirement.md`、`decisions.md`、`architecture.md`、`README.md`、`AGENTS.md` 回写完成；新增验收编号按序登记。
- [x] 真实仓库只读冒烟完成；不修改真实仓库文件。
- [ ] 任务收口时整体重写 `docs/STATUS.md` 五节，变更说明引用已存在的提交；不使用 `amend` 回填。
