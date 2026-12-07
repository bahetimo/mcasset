# export 实现规格（FR-06）

- 轮次：2026-12-03
- 状态：已实现
- 上位契约：[`docs/contract/commands/export.md`](../../contract/commands/export.md)；[`docs/requirement.md`](../../requirement.md) 的 FR-06、FR-04、AC-15
- 定位：把 export 契约细化到可实现、可测试的粒度，记录本轮拍板的实现取舍与共用逻辑的提取方式。**不替代契约**：第 5 节回写完成后，以 `docs/contract/` 与 `docs/requirement.md` 为准。

- 归档说明：2026-12-03 起本文件归入 `archive/`，正文保留原样；文中的章节号、路径与 STATUS 小节按写作时点理解。完成判据中的未勾项保留当时状态，不参与现行门禁。现行契约见 [`docs/contract/commands/export.md`](../../contract/commands/export.md)。

---

## 1. 范围

| 做 | 不做 |
|---|---|
| `export` 子命令的全部参数与输出 | 资源包格式（`pack.mcmeta`、`pack_format`），见 D-03、NG-06 |
| 仓库导出（给版本）与工作区导出（省略版本） | 压缩级别、加密、分卷 |
| 版本、实例、索引、清单、范围的复用 | 增量导出与续传 |
| ZIP_STORED 默认与 `--compress` 开关 | 并发锁与多进程互斥 |
| 输出冲突、空间检查、路径字面校验 | checkout 侧 AC-25 的完整修复（realpath 包含、符号链接） |
| 共用逻辑提取：`app.source`、`cli.render.common` | `diff` / `verify` / `status` / `clean` |
| 测试、golden、文档同步 | 版本号变更（只在发布节点升） |

---

## 2. 数据来源与分层

### 2.1 两种模式的调用顺序

仓库导出：

```
cli → app.export
    → settings.load_config()（2 / 10 / 11）
    → repo.load_scan()（2 / 10 / 11）
    → steps.resolve_version（4）
    → steps.pick_instance（9）
    → 输出路径静态检查（1 / 12）
    → repo.resolve_index_of（4 / 5）+ steps.note_index_drift
    → source.obtain_manifest（清单缓存与重建；10 / 11）
    → source.parse_scope_arg + manifest.Scope（1 / 警告）
    → 目标条目路径校验（8）
    → 输出路径与目标重合检查（1）
    → 空间检查（6）
    → materialize.export_zip（8）
    → cli.render.export
```

工作区导出：

```
cli → app.export
    → workspace.load_state(root)（无状态 1；10 / 11）
    → 输出路径静态检查（1 / 12）
    → 输出路径与状态记录重合检查（1）
    → manifest.Scope 裁剪 state.files（1 / 警告）
    → workspace.judge.physical 逐条判定（8）＋实际 stat
    → 目标条目路径校验（8）
    → 空间检查（6）
    → materialize.export_zip（8）
    → cli.render.export
```

输出路径的「静态检查」放在清单与索引之前，理由同检出把目录冲突排在清单之前：已存在、指向目录、落在仓库内这几类错误不依赖清单，提前拒绝可以避免白读整份 jar。依赖目标集合的「与条目重合」检查只能放在范围之后。

### 2.2 分层

| 模块 | 职责 | 导入 |
|---|---|---|
| `cli.commands.export` | 参数 → `Request` | `app`、`cli`、基础层 |
| `app.export` | 编排两种模式、输出路径判定、空间检查 | `app`、`repo`、`manifest`、`workspace`、`materialize`、基础层 |
| `app.source` | 清单获取（缓存 / 失效 / 重建）与范围参数解析 | `manifest`、`paths`、`app`、基础层 |
| `materialize.export_zip` | 写 ZIP、临时文件、原子替换 | `paths`、`errors`、标准库 |
| `cli.render.export` | `Result` → 文本 | `app`、`cli`、基础层 |
| `cli.render.common` | 共用索引提示 | `order`、`text`、`cli`、基础层 |

`app.export` 导入 `workspace` 是工作区导出的需要；仓库导出路径不调用工作区，但模块级导入不可避免。契约的「不依赖已有工作区」指仓库导出的行为，不是模块级零导入。

`cli.render.common` **不得导入 `repo`**：`cli` 层的允许集合是 `{"cli", "app"} | 基础层`。因此 `shared_index_line` 的签名是 `(index: str, indexes: Mapping[str, str | None])`，由调用方把 `RepoScan` 投影成「版本名 → 索引 id」的映射。

`materialize.export_zip` 通过 `open_source` 回调读取内容，不直接依赖 `repo` 或 `workspace`；两种模式各自提供回调。这样执行层只关心「写 ZIP」，不关心内容来自 jar、objects 还是工作区。

---

## 3. 本轮决策

| # | 决策 | 理由 |
|---|---|---|
| 1 | 新增 `app.source`，把 `checkout._obtain_manifest` 与 `_scope_arg` 提升为公开函数 | 封装边界检查禁止跨模块导入下划线名字；复制一份会让 AC-15 的同源性靠两套代码碰巧一致 |
| 2 | 新增 `cli/render/common::shared_index_line(index, indexes)`，不导入 `repo` | `cli` 层依赖规则不允许导入 `repo`；把排序与文案集中，checkout 与 export 的输出不会漂 |
| 3 | 默认 ZIP_STORED；`--compress` 切 DEFLATE | PNG/OGG 已压缩，DEFLATE 收益接近零；STORED 让空间检查可精确预检。压缩作为显式选项，不改变默认 |
| 4 | 条目按路径字典序、固定时间戳 1980-01-01、不写目录项 | 条目顺序确定，测试与比对稳定；目录项会让 AC-15 的路径集合多出条目 |
| 5 | 写同目录 `<输出>.part`，完成后 `os.replace`；失败尽力删除，中断允许残留 | 导出产物没有状态记录兜底，必须避免「存在但不完整」；固定 `.part` 名让重跑覆盖残留，不累积 |
| 6 | 输出已存在默认拒绝（退出码 12），`--force` 覆盖 | 破坏性动作显式授权；12 与 7（目录冲突）分开，脚本能区分「文件已存在」与「目录状态不对」 |
| 7 | 输出路径四类保护：不得指向目录；不得与目标条目或状态记录重合；不得与清单缓存重合；仓库导出不得落在仓库内 | 防止覆盖源文件、工作区文件与工具数据；仓库导出写入仓库违反 NFR-01 |
| 8 | 路径安全做字面校验：拒绝 `..` 段、绝对路径、盘符、反斜杠、控制字符；命中整次失败（8） | 导出把清单路径搬到 zip 条目，`..` 会在解压时逃出目标目录；跳过会静默产出不完整的包，失败更安全 |
| 9 | 工作区导出的内容来源是工作区当前文件；改动文件导出当前内容并警告，缺失跳过并警告，自建文件不导出 | 契约的两种源语义；用户在工作区改纹理后直接打包是主要使用场景 |
| 10 | 工作区导出只从 state 取版本与索引；不读配置、不读仓库、不写清单缓存、不写状态 | 工作区导出不依赖仓库；写清单缓存会把用户改动后的内容与仓库版本混淆 |
| 11 | 空间按「内容总量 + 每条约 512 字节容器开销」估算；`--compress` 时再乘 1.01 | ZIP_STORED 可精确；DEFLATE 不可预知，保守估算避免写到一半 ENOSPC |
| 12 | `--dry-run` 走完清单、范围、输出判定与空间检查，不写文件、不写清单缓存、不改状态 | 与 checkout 的 dry-run 语义对齐；用户能在落盘前发现冲突与空间不足 |
| 13 | 工作区导出不接受 `--instance` / `--rebuild`，给出即参数错误 1 | 这两个参数只对仓库解析有意义；静默忽略会让用户误以为生效 |
| 14 | `Scope.select` / `Scope.unmatched` 泛型化，接受任意记录类型 | 工作区导出的文件集是 `dict[str, Record]`，不是 `dict[str, Entry]`；泛型化避免为 Record 伪造 Entry |
| 15 | 不新增 NFR；导出侧验收复用 AC-02 / 04 / 06 / 11 / 19 / 20 / 23 / 24 的方法，新增项在 requirement 中按编号只增不重排的规则分配 | 验收唯一来源是 requirement；规格不定义判据 |
| 16 | 版本号本轮不动（0.1.0）；若本轮作为发布节点，同步次版本号到 `pyproject.toml` 与 `src/mcasset/__init__.py` | 版本号只在发布节点变更，不随每次提交变化 |

---

## 4. 行为规格

### 4.1 语法与参数

```
mcasset export [<版本>] [--instance 名称] [--only 列表] [--exclude 列表]
                      [--output 路径] [--compress] [--force] [--dry-run]
                      [--rebuild] [--all]
```

| 参数 | 作用 | 组合规则 |
|---|---|---|
| `[版本]` | 可选；省略时走工作区导出 | 省略时给 `--instance` 或 `--rebuild` → 1 |
| `--instance` | 指定实例目录名 | 只在仓库导出有效 |
| `--only` | 只保留指定范围；英文逗号分隔、可重复 | 先 `--only` 再 `--exclude`；全角逗号 → 1 |
| `--exclude` | 排除指定范围；同上 | 同上 |
| `--output` | 输出文件路径 | 空串、目录、结尾分隔符 → 1 |
| `--compress` | DEFLATE 压缩 | 与两种模式、`--dry-run` 均可组合 |
| `--force` | 覆盖已存在输出 | 只影响输出冲突 |
| `--dry-run` | 只计算并报告 | 不写输出、不写清单缓存、不改状态 |
| `--rebuild` | 忽略清单缓存 | 只在仓库导出有效；与 `--dry-run` 组合不落盘 |
| `--all` | 候选与改动/缺失列表不截断 | 无列表时无效果 |

### 4.2 判定顺序与退出码

仓库导出按下表短路：

| 顺序 | 检查 | 失败 |
|---|---|---|
| 1 | 参数 | 1 |
| 2 | `config.json` | 2 / 10 / 11 |
| 3 | `repo-scan.json` | 2 / 10 / 11 |
| 4 | 版本解析 | 4 |
| 5 | 实例选择 | 9 |
| 6 | 输出路径静态检查（目录 / 空 / 已存在 / 仓库内 / 清单缓存重合） | 1 / 12 |
| 7 | 索引重解析与漂移提示 | 4 / 5 |
| 8 | 清单（缓存 / 重建） | 10 / 11 |
| 9 | 范围参数与裁剪 | 1；零匹配只警告 |
| 10 | 目标条目路径校验 | 8 |
| 11 | 输出路径与目标条目重合 | 1 |
| 12 | 空间检查 | 6 |
| 13 | 写 ZIP | 8 |

工作区导出：

| 顺序 | 检查 | 失败 |
|---|---|---|
| 1 | 参数互斥与输出路径语法 | 1 |
| 2 | 状态文件 | 1 / 10 / 11 |
| 3 | 输出路径静态检查（目录 / 空 / 已存在） | 1 / 12 |
| 4 | 输出路径与状态记录重合 | 1 |
| 5 | 范围参数与裁剪 | 1；零匹配只警告 |
| 6 | 逐条改动 / 缺失判定 | 8 |
| 7 | 目标条目路径校验 | 8 |
| 8 | 空间检查 | 6 |
| 9 | 写 ZIP | 8 |

`--dry-run` 执行到空间检查后停止，输出与真实导出同格式，末尾追加 `（预演，未写入任何文件）`。

### 4.3 仓库导出

以下步骤直接复用检出，不复制逻辑：

| 步骤 | 复用的函数 | 行为 |
|---|---|---|
| 版本解析 | `app.steps.resolve_version` | 候选列表按展示排序，超过 20 行截断，`--all` 放开 |
| 实例选择 | `app.steps.pick_instance` | 不一致且未指定 → 9；指定不存在 → 9 |
| 索引漂移提示 | `app.steps.note_index_drift` | 缓存与当前解析不一致时警告，始终用当前结果 |
| 索引解析 | `repo.resolve_index_of` | 全部回退失败 → 5 |
| 清单 | `app.source.obtain_manifest` | 缓存命中「复用清单」；失效「清单已过期，正在重建」；首次「正在生成清单」 |
| 范围参数 | `app.source.parse_scope_arg` | 全角逗号、空取值 → 1；重复项去重 |
| 范围裁剪 | `manifest.Scope` | 先 `only` 后 `exclude`；零匹配警告 |
| 共用索引提示 | `cli.render.common.shared_index_line` | 取扫描结果中同索引的版本，按展示排序 |

`jar_abs` 的推导与检出相同：默认实例用 `record.jar_path`，`--instance` 指定其他实例时用 `repo.instance_jar_rel(instance)`。

### 4.4 工作区导出

**前提**：`workspace.load_state(root)` 返回非 `None`。返回 `None` → 1：

```
错误：当前目录不是已检出的工作区，无法确定要导出的版本。
请给出要导出的版本（mcasset export <版本>），或在已检出的工作区中执行。
```

`.mcasset/` 存在但没有 `state.json` 也按「无状态」处理：它是上次检出未完成的残留，没有文件集可打包。

**文件集**：`state.files` 的键，经 `Scope` 裁剪。`Scope.select` 泛型化后可以直接传 `dict[str, Record]`。计划集合包含后来缺失的文件；实际写入集合 = 计划集合 − 缺失。渲染时「N 条」用计划集合，「已导出 M 个文件」用实际写入集合，两者在缺失场景下不相等。

**不删除工作区文件**：范围裁剪只决定包内条目，工作区里的文件原样保留。

**逐条判定**：对目标集合中的每条路径调用 `workspace.judge.physical(root, path, record)`：

| `physical` 返回 | 处理 | 列表 |
|---|---|---|
| `missing` | 跳过，不写入 ZIP | `missing` |
| `unchanged` | 写入，大小取 `paths.stat_ns` 的实际值 | — |
| `modified` | 写入当前内容，大小取实际值 | `modified` |

读取失败（`physical` 内部抛 8）→ 中止，消息含路径。

大小必须用实际 `stat`，不能用状态记录的 `size`：改动过的文件体积可能已经变化，空间检查与 ZIP 条目大小都要以磁盘为准。

旧格式（只记哈希）的状态记录由 `physical` 的按需哈希分支处理；无论哪种格式，导出都不写回状态。

**不包含**：状态记录之外的文件（用户自建）、`.mcasset/`、清单缓存。

**不写状态**：`physical` 对「只改元数据」的记录回写只发生在内存；导出结束不调用 `save_state`。

### 4.5 输出路径

默认：

```
<当前目录>/<安全版本号>.zip
```

安全化复用清单文件名的规则：把版本号中的 `\ / : * ? " < > |` 替换为 `_`。实现上可以复用 `manifest.store.cache_name(version)` 去掉 `.json` 再加 `.zip`。

`--output` 的判定：

| 条件 | 结果 |
|---|---|
| 空字符串 | 1 |
| 以 `/` 或 `\` 结尾 | 1 |
| 指向已存在目录 | 1 |
| 相对路径 | 按当前目录解析 |
| 父目录不存在 | 自动创建 |
| 文件已存在且未 `--force` | 12 |
| 文件已存在且给了 `--force` | 覆盖 |

仓库导出的额外检查：

- 输出路径落在仓库内（`os.path.normcase` 比较，按平台大小写规则）→ 1。
- 输出路径等于 `manifest.cache_path(version)` → 1。

两种模式共同的检查：

- 输出路径与本次目标条目按当前目录解析后重合 → 1。
- 工作区导出：输出路径与 `state.files` 的任何路径重合（包括缺失的文件）→ 1。

路径比较按平台的大小写规则进行：Windows 不区分大小写，POSIX 区分。

### 4.6 路径安全

对每个目标条目路径做字面校验，命中任一即整次失败（8），一个字节都不写：

| 规则 | 说明 |
|---|---|
| 空字符串 | 非法 |
| 以 `/` 或 `\` 开头 | 绝对路径 |
| 匹配 `^[A-Za-z]:` | 盘符 |
| 含 `\` | 清单路径应已归一为正斜杠 |
| 按 `/` 分段后任一段为 `..` | 目录逃逸 |
| 含 `ord(c) < 32` 的字符 | 控制字符 |

校验在空间检查之前。失败消息：

```
错误：清单中的路径不合法，无法安全导出：<路径>。
该路径可能逃出解压目录；请检查仓库的索引或 jar 是否被篡改。
```

工作区导出同样适用：状态记录的路径来自清单，也可能含 `..`。

### 4.7 空间检查

| 模式 | 所需空间 |
|---|---|
| 仓库导出 | `sum(entry.size) + n * 512` |
| 工作区导出 | `sum(实际 stat size) + n * 512` |
| `--compress` | `(sum(size) * 1.01) + n * 512` |

`n` 是实际写入的条目数（工作区导出不含缺失文件）；512 是每条目本地头、中央目录项、data descriptor 与文件名的保守上界。

不足 → 6，消息给出所需与可用字节；不创建输出文件，也不创建 `.part`。覆盖已有输出时，旧文件占用的空间不计入可用量。

### 4.8 ZIP 写入

`materialize.export_zip` 的签名：

```python
def export_zip(
    entries: Mapping[str, int],
    open_source: Callable[[str], ContextManager[BinaryIO]],
    output: str,
    *,
    compress: bool,
) -> int:
```

- `entries`：路径 → 大小。
- `open_source`：按路径返回一个可读二进制流的上下文管理器。仓库导出在 `export_zip` 调用期间只打开一次 jar（`repo.open_jar`）：jar 条目返回 `jar.open(member)`，objects 条目返回 `paths.open_binary(object_path)`；工作区导出返回 `paths.open_binary(join(root, path))`。调用方负责在 `export_zip` 返回前保持 jar 打开。
- 返回产物字节数。

写入步骤：

1. 创建 `<output>.part`。
2. `zipfile.ZipFile(part, "w", compression=ZIP_DEFLATED if compress else ZIP_STORED, allowZip64=True)`。
3. 按 `sorted(entries)` 逐条写入：
   - `ZipInfo(path, date_time=(1980, 1, 1, 0, 0, 0))`；
   - 条目名保留原始大小写，不额外加版本目录；
   - `info.compress_type` 与容器一致；
   - `with archive.open(info, "w") as sink: for chunk in open_source(path): sink.write(chunk)`。
4. 关闭 archive。
5. `os.replace(part, output)`。
6. 返回 `os.stat(output).st_size`。

异常：

- `OSError`、`zipfile.BadZipFile`、`EOFError` → 8；尽力删除 `.part`。
- `McassetError`（来自 `open_source`）→ 原样透传；尽力删除 `.part`。
- `KeyboardInterrupt` 不捕获：`.part` 残留，目标文件不受影响。

覆盖场景下，`os.replace` 之前的任何失败都让目标文件保持原有内容；`os.replace` 是原子操作，不会出现半新半旧的目标文件。

### 4.9 输出文案

仓库导出：

```
复用清单：1.20.1（索引 5，来源 Vanilla，7846 条）
已导出 7846 个文件，耗时 12.3 秒
输出：D:/backup/1.20.1.zip（629.1 MB）
```

工作区导出：

```
以当前工作区为源：1.20.1（7846 条，索引 5）
已导出 7846 个文件，耗时 8.2 秒
输出：D:/backup/1.20.1.zip（629.1 MB）
```

- 预演：第一行仍是 `已导出 N 个文件，耗时 X 秒`；第二行 `预计输出：<路径>（内容 <content>）`；末尾追加 `（预演，未写入任何文件）`。
- 范围提示与共用索引提示复用现有文案，只把「工作区」换成「导出内容」。
- 改动 / 缺失警告走 stderr，出现在结果摘要之后；先改动、后缺失；超过 20 行截断，追加 `…（共 N 项，用 --all 显示全部）`，`--all` 显示全部。

### 4.10 错误消息

| 场景 | 消息 |
|---|---|
| 输出已存在 | `错误：输出文件已存在：<路径>。` + `加 --force 覆盖，或用 --output 指定其他路径。` |
| 输出是目录 | `错误：输出路径是一个目录：<路径>。` + `请给出文件名，例如 <路径>/1.20.1.zip。` |
| 输出在仓库内 | `错误：输出路径位于仓库内：<路径>。` + `仓库只读，请用 --output 指定仓库外的路径。` |
| 输出与内容重合 | `错误：输出路径与导出内容重合：<路径>。` + `请换一个输出路径，避免覆盖源文件。` |
| 无状态记录 | 见 4.4 |
| 参数互斥 | `错误：省略版本时以当前工作区为源，不接受 --instance 或 --rebuild。` + `请给出要导出的版本，或去掉该参数。` |
| 路径非法 | 见 4.6 |

所有错误沿用两段式：发生了什么 + 下一步做什么，不输出堆栈。

---

## 5. 需要回写的权威文档

| 文件 | 回写内容 |
|---|---|
| `docs/contract/README.md` | 「命令与需求」表加 export；「契约文件清单」加 `commands/export.md`；后续版本列表删掉 export |
| `docs/contract/errors.md` | 错误码表加 12「输出已存在」 |
| `docs/requirement.md` | FR-06 补全「失败时 / 契约」；4.2 阶段表；G-04 阶段；Q-01 标记“不做”；11.2 的 AC-15 说明；验收表补导出侧判据（AC-02 / 04 / 06 / 11 / 19 / 20 / 23 / 24 的等价项与工作区导出的新增项，编号按只增不重排分配）；12 追溯矩阵 |
| `docs/architecture.md` | 目录布局加 4 个新源文件；export 数据流；现状表；扩展点 |
| `docs/decisions.md` | 新增导出相关决策（ZIP_STORED、清单同源、输出冲突、原子替换、工作区源）与被否决方案 |
| `AGENTS.md` | 命令数改为四条；执行层定义改为「写工作区或导出产物」；变更局部性补充共用逻辑提取的例外 |
| `README.md` | 快速开始、范围、示例 |
| `docs/STATUS.md` | 任务收口时整体重写 |

`errors.md` 与 `errors.py` 的退出码集合由检查器强制一致：加 12 时两处必须同一提交，否则 `check/docfacts.py` 失败。

---

## 6. 实现落点

未创建的模块以不带 `.py` 的路径表示，对应 `src/mcasset/` 或 `tests/` 下的 `.py` 文件；已存在的文件保留 `.py` 后缀。

| 文件 | 内容 |
|---|---|
| `src/mcasset/app/source` | `obtain_manifest(...)`、`parse_scope_arg(...)`，从 checkout 原样搬迁并显式化参数 |
| `src/mcasset/app/export` | `Request`、`Result`、两种模式、输出路径判定、路径安全、空间检查 |
| `src/mcasset/materialize.py` | `export_zip(entries, open_source, output, *, compress) -> int` |
| `src/mcasset/cli/commands/export` | 参数 → `Request` |
| `src/mcasset/cli/render/export` | `Result` → 文本 |
| `src/mcasset/cli/render/common` | `shared_index_line(index, indexes)` |
| `src/mcasset/cli/parser.py` | 注册 export 子命令 |
| `src/mcasset/cli/dispatch.py` | 加 export 分支 |
| `src/mcasset/app/checkout.py` | 删除 `_obtain_manifest` / `_scope_arg`，改调用 `app.source` |
| `src/mcasset/cli/render/checkout.py` | 改调用 `cli.render.common.shared_index_line` |
| `src/mcasset/manifest/scope.py` | `select` / `unmatched` 泛型化 |
| `tests/test_cli_export` | 端到端 |
| `tests/test_export` | 输出路径、路径安全、空间检查的单元 |
| `tests/test_materialize.py` | `export_zip` 的单元 |
| `tests/golden/export-*.json` | 快照 |
| `tests/test_snapshot.py` | 新增 export 场景，更新文档字符串的场景数 |

`materialize.py` 当前 123 行；加 `export_zip` 后预计 190–220 行，仍在 250 行上限内。若实现后超过上限，拆出 `src/mcasset/archive`，并在 `check/test_architecture.py` 的 `ALLOWED` 登记 `archive: {"archive", "paths"} | BASE`。

`app/checkout.py` 删除两个私有函数后行数会下降，不会触碰 250 行上限。

---

## 7. 测试清单

### 7.1 仓库导出

| 编号 | 场景 | 断言 | 依据 |
|---|---|---|---|
| T1 | 首次全量 | 退出 0；默认输出 `<版本>.zip`；条目集合等于清单；ZIP_STORED；无目录项；时间戳为 1980-01-01 | 契约「产物结构」 |
| T2 | 复用清单 | 第二次输出「复用清单」 | 契约「仓库导出」 |
| T3 | 清单过期 | 改 jar 的 mtime 后输出「清单已过期，正在重建」 | 契约「仓库导出」 |
| T4 | `--rebuild` | 忽略缓存并重建 | 契约「仓库导出」 |
| T5 | `--only textures` | 100% 条目以 `assets/minecraft/textures/` 开头 | AC-06 的导出版 |
| T6 | `--exclude sounds` | 条目不含 `assets/minecraft/sounds/` | 契约「范围限定」 |
| T7 | `--only` + `--exclude` | 先 only 后 exclude | 契约「范围限定」 |
| T8 | 未匹配范围 | stderr 含 `警告：范围 "xxx" 未匹配任何文件。` | 契约「范围限定」 |
| T9 | AC-15 | 与同版本同范围检出的路径集合、每条 SHA-1 全等 | AC-15 |
| T10 | 抽样一致 | jar 与 objects 各 20 条等距样本，ZIP 内 SHA-1 与源一致 | AC-02 的导出版 |
| T11 | 多实例不一致 | 未指定 → 9；指定不存在 → 9 | 契约「仓库导出」 |
| T12 | 版本未找到 | 退出 4；候选列表截断；`--all` 放开；扫描结果超过 7 天时追加提示 | 契约「版本未找到」 |
| T13 | 索引缺失 | 退出 5 | 契约「仓库导出」 |
| T14 | 未配置 | 退出 2 | 契约「仓库导出」 |
| T15 | 只读仓库 | 导出前后仓库 `(path, size, mtime)` 不变 | AC-04 的导出版 |
| T16 | 输出已存在 | 退出 12，原文件未变；`--force` 后内容为新的 ZIP | 契约「输出文件判定」 |
| T17 | 输出是目录 | 目录、结尾分隔符、空串各退出 1 | 契约「输出文件判定」 |
| T18 | 输出在仓库内 | 退出 1 | 契约「输出文件判定」 |
| T19 | 输出与清单缓存重合 | 退出 1 | 契约「输出文件判定」 |
| T20 | 输出与目标条目重合 | 退出 1 | 契约「输出文件判定」 |
| T21 | 空间不足 | 退出 6；无输出、无 `.part` | 契约「空间检查」 |
| T22 | 写入失败 | 注入 `OSError` → 8；目标不存在；`.part` 被清理 | 契约「写入与完整性」 |
| T23 | 预演 | 无输出、无清单缓存；输出含预演尾行 | 契约「默认行为」、AC-23 的导出版 |
| T24 | 中文与空格路径 | 导出成功；抽查 SHA-1 一致 | AC-20 的导出版 |
| T25 | 长路径 | 最长条目在 ZIP 内存在且 SHA-1 一致 | AC-11 的导出版 |
| T26 | `--compress` | 条目的 `compress_type` 为 DEFLATE；解压后 SHA-1 一致 | 契约「产物结构」 |
| T27 | zip slip | 造 `..` 条目 → 8；无输出 | 契约「路径安全」 |
| T28 | 大文件流式 | 256 MB object 导出峰值低于 128 MB（可选） | AC-19 的导出版 |

### 7.2 工作区导出

| 编号 | 场景 | 断言 | 依据 |
|---|---|---|---|
| T29 | 正常导出 | 条目集合等于 `state.files ∩ 范围`；版本号显示 state.version | 契约「工作区导出」 |
| T30 | 改动文件 | 改 2 个文件；ZIP 内是改动后内容；stderr 含 2 条改动警告 | 契约「工作区导出的改动与缺失」 |
| T31 | 缺失文件 | 删 1 个文件；ZIP 不含该路径；「N 条」比「已导出 M 个文件」多 1；stderr 含 1 条缺失警告 | 同上 |
| T32 | 自建文件 | 新建文件不在 state 中；ZIP 不含 | 同上 |
| T33 | 范围裁剪 | `--only textures` 只保留范围内记录 | 契约「范围限定」 |
| T34 | 无状态 | 空目录、只有 `.mcasset/` 无 state 均退出 1 | 契约「工作区导出」 |
| T35 | 状态损坏 / 过新 | 语法错误 → 11；`schema: 2` → 10 | 契约「工作区导出」 |
| T36 | 参数互斥 | `--instance` / `--rebuild` → 1 | 契约「参数」 |
| T37 | 输出与状态重合 | 指向 state 中某路径（含缺失文件）→ 1 | 契约「输出文件判定」 |
| T38 | 输出已存在 | 12；`--force` 覆盖 | 同上 |
| T39 | 改动后体积变大 | 空间检查按实际体积，而不是 state 的 size | 契约「空间检查」 |
| T40 | 不写状态 | 导出前后 `state.json` 的 size 与 mtime 不变 | 契约「工作区导出」 |

### 7.3 共用重构与快照

| 编号 | 场景 | 断言 | 依据 |
|---|---|---|---|
| T41 | checkout 回归 | 既有测试全绿，行为不变 | 决策 1 |
| T42 | 共用索引提示 | checkout 与 export 的三种形态一致 | 决策 2 |
| T43–T46 | 快照 | export 首次、复用 + 范围、工作区 + 改动、已存在错误各一份 | 契约「输出示例」 |

手工冒烟（真实仓库）：

- AC-15：同版本同范围导出与检出，路径集合与 40 条抽样 SHA-1 全等。
- AC-04：导出后仓库文件 `(path, size, mtime)` 不变。
- 中文与空格路径：仓库根、工作区、输出路径各含中文与空格，抽查 5 条 SHA-1。
- 大文件：256 MB object 导出时取峰值工作集（可选）。

---

## 8. 提交拆分

| 顺序 | 提交 | 内容 |
|---|---|---|
| 1 | `docs(contract): 定义 export 命令的契约与退出码` | `commands/export.md`、`contract/README.md`、`errors.md` 与 `errors.py` 的 12、`requirement.md` 的 FR-06 与追溯矩阵 |
| 2 | `docs(spec): 记录 export 的实现规格` | `docs/spec/export.md`（状态「待实现」）；上位契约已由第 1 个提交落盘 |
| 3 | `refactor(app): 提取清单获取与范围参数解析为共用步骤` | `app.source`、`app/checkout.py` 改调用；测试全绿 |
| 4 | `refactor(cli): 提取共用索引提示` | `cli.render.common`、`cli/render/checkout.py` 改调用 |
| 5 | `refactor(manifest): 范围裁剪支持任意记录类型` | `manifest/scope.py` 泛型化 |
| 6 | `feat(materialize): 新增 ZIP 导出执行函数` | `materialize.export_zip`、`test_materialize.py` |
| 7 | `feat(app): 新增 export 用例` | `app.export`、`test_export` |
| 8 | `feat(cli): 注册 export 命令与渲染` | `cli/parser.py`、`dispatch.py`、`commands/export`、`render/export`、`test_cli_export`、golden |
| 9 | `docs: 同步 export 的说明文档` | `architecture.md`、`AGENTS.md`、`README.md`、`decisions.md`、`requirement.md` 的验收表 |
| 10 | `docs(spec): 归档 export 实现规格` | 状态改「已实现」，移动到 `docs/spec/archive/export.md`；`docs/spec/README.md` 只有规则、没有现行列表，无需改动 |
| 11 | `docs: 收口 export 任务状态` | `STATUS.md` 五节重写；「结束后」指向第 10 个提交 |

第 1 个提交把契约与退出码常量放在一起：`check/docfacts.py` 要求 `errors.md` 的码表与 `errors.py` 的常量是同一集合，分开提交会让 gate 在中间态失败。

第 2 个提交紧随契约之后：规格的上位契约必须先存在，评审时引用的路径才成立。规格先以「待实现」状态进入版本管理，实现过程中按它执行，不再改方案。

第 3、4、5 个提交是纯重构，行为不变；每个提交后跑全量测试，证明既有命令没有漂移。

第 10 个提交在全部验收通过后执行：`docs/spec/export.md` 不再存在，`docs/spec/archive/export.md` 按写作时点理解；归档前的最后一次修改就是把状态从「待实现」改为「已实现」。

第 11 个提交收口：STATUS 的「结束后」只能指向已存在的提交，因此把它放在最后，指向第 10 个提交；`check/gate.py` 的 STATUS 收口核对接受「最后触碰 STATUS 的提交的父提交」。

---

## 9. 非目标与遗留

1. **不做资源包格式**：产物不含 `pack.mcmeta`，Q-01 关闭；导出的是资源压缩包，不是可加载资源包。
2. **不做压缩级别、加密、分卷**：`--compress` 只切换 ZIP_DEFLATED，级别用标准库默认。
3. **不做增量导出与续传**：每次从头生成；中断只留 `.part`。
4. **不做并发锁**：同一输出文件的并发导出由用户自己避免。
5. **checkout 侧的 AC-25 不在本轮**：导出侧的路径校验只挡字面逃逸；符号链接与 realpath 包含仍由 S-09 跟踪。
6. **工作区导出不包含自建文件**：这是契约语义，不是缺陷；要打包整个目录应使用其他工具。
7. **工作区导出的改动判定不做内容校验**：`physical` 判定为改动后直接导出当前内容并警告，不比对状态记录的 hash。
8. **空间检查是保守估算**：ZIP 容器开销按每条约 512 字节计；`--compress` 再乘 1.01。实际产物可能略小，宁可保守。

---

## 10. 完成判据

- [ ] 第 5 节的权威文档回写完成，且与本文无矛盾。
- [ ] `uv run pytest -q` 全绿；T1–T40 覆盖到位，T41–T46 的快照已人工核对。
- [ ] `uv run python check/gate.py commit` 与 `push` 全绿。
- [ ] AC-15 手工验收：真实仓库同版本同范围，导出与检出的路径集合、40 条抽样 SHA-1 全等。
- [ ] AC-02 的导出版：jar 与 objects 各 20 条抽样 SHA-1 一致。
- [ ] AC-04 的导出版：导出前后仓库文件 `(path, size, mtime)` 不变。
- [ ] 中文与空格路径导出成功，抽查 5 条 SHA-1 一致。
- [ ] 工作区导出：改动、缺失、自建文件三种情形符合契约。
- [ ] 输出冲突、空间不足、路径非法、无状态记录四类错误的消息与退出码符合契约。
- [ ] README、AGENTS、architecture、STATUS 与实现一致。
- [ ] 版本号按发布节点处理：不发布保持 0.1.0；发布则同步次版本号与 tag。

---

