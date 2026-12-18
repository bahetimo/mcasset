# 契约 · 数据模型

工具产生的四个文件、格式兼容与损坏处理，以及磁盘落点。

> 本文件是[行为契约](README.md)的一部分，与 [`docs/acceptance.md`](../acceptance.md) 的验收标准配合使用。


## 全局配置 `config.json`

位置：`<MCASSET_HOME>/config.json`
`MCASSET_HOME` 可被同名环境变量覆盖；未设置时 Windows 默认为 `%APPDATA%\mcasset`（`APPDATA` 缺失时退回 `~/mcasset`），macOS 默认为 `~/Library/Application Support/mcasset`，其它平台默认为 `~/mcasset`。

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `schema` | 整数 | 是 | 格式版本，当前为 1 |
| `repo` | 字符串 | 是 | 仓库绝对路径，正斜杠 |

```json
{
  "schema": 1,
  "repo": "D:/Games/.minecraft"
}
```

不存默认范围限定——检出默认全量（D-02）。

## 仓库扫描结果 `repo-scan.json`

位置：`<MCASSET_HOME>/repo-scan.json`
由 `cfg` 生成并覆盖，是 `list` 与 `checkout` 的数据源。

| 字段 | 说明 |
|---|---|
| `repo` | 扫描时的仓库路径 |
| `scanned_at` | 扫描时间，ISO 8601 含时区 |
| `versions` | 键为版本号；值见下表 |

`versions.<版本>` 的字段：

| 字段 | 说明 |
|---|---|
| `index` | 该版本使用的资源索引 id；解析失败时为 `null`（原因见 `index_error`） |
| `index_error` | 仅当 `index` 为 `null` 时存在：已尝试过的索引文件名列表 |
| `instances` | 使用该版本的全部实例目录名，按 [`resolution.md`](resolution.md) 的「实例排序」 |
| `consistent` | 全部实例是否产出**相同的检出结果**（jar 内容一致**且**索引一致） |
| `reason` | 仅 `consistent` 为 `false` 时存在：`缺 jar` / `体积不同` / `内容不同` / `索引不同` |
| `selected` | 默认选用的实例（`instances` 的第一个） |
| `jar_path` | 相对仓库根的 jar 路径 |
| `jar_size` | jar 字节数，用于快速比对 |

**索引解析失败不阻断 `cfg`**：个别版本索引缺失属仓库完整度问题（C-02），记 `index: null` 并针对该版本输出一条警告，其余版本照常入库。`cfg` 仅在**一个版本都解析不出索引**时才以退出码 5 失败。

```json
{
  "schema": 1,
  "repo": "D:/Games/.minecraft",
  "scanned_at": "2026-01-01T00:00:00+08:00",
  "versions": {
    "1.20.1": {
      "index": "5",
      "instances": ["Modpack-A", "Modpack-B"],
      "consistent": true,
      "selected": "Modpack-A",
      "jar_path": "versions/Modpack-A/Modpack-A.jar",
      "jar_size": 23068672
    },
    "1.21.8": {
      "index": "26",
      "instances": ["Modpack-C", "Modpack-D"],
      "consistent": false,
      "reason": "索引不同",
      "selected": "Modpack-C",
      "jar_path": "versions/Modpack-C/Modpack-C.jar",
      "jar_size": 23070144
    },
    "1.7.10": {
      "index": null,
      "index_error": ["1.7.10.json", "1.7.json"],
      "instances": ["Legacy"],
      "consistent": true,
      "selected": "Legacy",
      "jar_path": "versions/Legacy/Legacy.jar",
      "jar_size": 11300000
    }
  }
}
```

## 清单 `manifests/<version>.json`

位置：`<MCASSET_HOME>/manifests/`
首次检出时生成，后续复用。文件名由版本号替换非法字符（`\` `/` `:` `*` `?` `"` `<` `>` `|`）为 `_` 得到——版本号来自版本 json，不能假设它一定是安全的文件名。

**清单失效条件**（任一命中即重建，并在输出中报告一行「清单已过期，正在重建」）：

| 条件 | 理由 |
|---|---|
| `version` 或 `index` 与本次请求不符 | 清单本身就是该版本的产物 |
| `jar_source` 与本次指定的实例不同 | 不同实例的 jar 可能不同 |
| `jar_size` 与仓库当前 jar 不符 | 启动器原地更新同版本 jar |
| `jar_mtime_ns` 与仓库当前 jar 相差超过 2 秒 | 同上；容差见本文件「工作区状态」的改动判定 |

清单的 `version`、`index`、`jar_source`、`jar_size`、`jar_mtime_ns` 五个字段必填：缺任一项按文件损坏处理（退出码 11，恢复指引见本文件「文件损坏处理」）。`count` 是派生字段（等于 `files` 的条目数），读取时不校验。**不允许**在不校验 jar 元数据的情况下复用清单：清单记录的哈希来自 jar 内容，jar 变了而清单没变，检出结果会与状态记录不符，静默破坏幂等（NFR-03）。

| 字段 | 说明 |
|---|---|
| `version` | 版本号 |
| `index` | 资源索引 id |
| `jar_source` | 实际读取的实例目录名 |
| `jar_size` | 生成清单时该 jar 的字节数 |
| `jar_mtime_ns` | 生成清单时该 jar 的 mtime，纳秒 |
| `count` | 条目数 |
| `files` | 键为含 `assets/` 前缀的完整路径；值见下 |

`files.<路径>` 的字段：

| 字段 | 说明 |
|---|---|
| `hash` | 内容 SHA-1 |
| `size` | 字节数 |
| `from` | `jar` 或 `objects` |

```json
{
  "schema": 1,
  "version": "1.20.1",
  "index": "5",
  "jar_source": "Modpack-A",
  "jar_size": 23068672,
  "jar_mtime_ns": 1767225600000000000,
  "count": 7846,
  "files": {
    "assets/minecraft/textures/block/stone.png": {
      "hash": "1a2b3c...",
      "size": 512,
      "from": "jar"
    },
    "assets/minecraft/sounds/mob/creeper/death.ogg": {
      "hash": "bd090d4d...",
      "size": 13695,
      "from": "objects"
    }
  }
}
```

## 工作区状态 `<workspace>/.mcasset/state.json`

位置：工作区内（D-01：快照状态随目录走）。

| 字段 | 说明 |
|---|---|
| `repo` | 生成该快照时的仓库路径，校验用 |
| `version` | 当前快照的版本号 |
| `index` | 该版本的索引 id |
| `checked_out_at` | 检出时间 |
| `scope` | 可选对象：最后一次成功检出时的规范化范围，`{only, exclude}` 两个字符串数组；旧状态缺失表示未记录 |
| `empty_dirs_pruned` | 可选布尔值：一次性遗留空目录扫描是否已完成；旧状态缺失按 `false` 读取 |
| `files` | 键为路径；值为该文件写入完成后的 `{hash, size, mtime_ns}` |

```json
{
  "schema": 1,
  "repo": "D:/Games/.minecraft",
  "version": "1.20.1",
  "index": "5",
  "checked_out_at": "2026-01-01T00:00:00+08:00",
  "scope": {
    "only": [],
    "exclude": []
  },
  "empty_dirs_pruned": true,
  "files": {
    "assets/minecraft/textures/block/stone.png": {
      "hash": "1a2b3c...",
      "size": 512,
      "mtime_ns": 1767225600123456700
    },
    "assets/minecraft/sounds/mob/creeper/death.ogg": {
      "hash": "bd090d4d...",
      "size": 13695,
      "mtime_ns": 1767225601123456700
    }
  }
}
```

**`size` 与 `mtime_ns` 必须在该文件写入关闭后立即 `stat` 取得**，不能使用写入前的值，也不能使用清单中的体积（两者可能因换行转换等差异不等）。

**`scope`**：记录最后一次成功检出时使用的范围参数，供 `status` 展示；不驱动任何行为，也不能反向改变目标集合或空目录清理。内容为规范化后的 `only` / `exclude`（规则见 [`checkout-model.md`](checkout-model.md) 的「范围限定规则」）：已剥离 `assets/minecraft/` 前缀、统一 `/`、去首尾斜杠、忽略空段、去重，并按 Unicode 码位升序排序；大小写原样保留，零匹配前缀不丢弃。两个键始终存在，未使用该参数时为空数组；全量检出写为 `{"only": [], "exclude": []}`。成功且非 `--dry-run` 的检出在状态最后写入该字段；`--dry-run`、失败或中断不改变旧值；`--adopt`、`--force`、跳过与缺失文件不影响所记录的范围。字段缺失表示旧状态「未记录」，与全量检出（存在且两个数组为空）不同。字段存在时必须是对象，`only` / `exclude` 必须都是字符串数组且元素非空（空串按损坏），否则按文件损坏退出码 11；对象内未知键忽略；数组内重复与乱序不视为损坏，读取时规范化为去重排序。`differs()` 比较该字段，只有范围变化也会重写状态。字段语义是声明范围，不代表磁盘现状与范围一致。

**`empty_dirs_pruned`**：`false` 或缺失表示一次性遗留空目录扫描尚未完成，下一次真实检出会先扫描 `assets/minecraft/` 子树；成功检出后一律写为 `true`（全新空目录不扫描也直接写 `true`）。`--dry-run` 不写状态，也不改变该字段。字段不是布尔值（含 `0` / `1`、字符串、`null`）按文件损坏退出码 11。该字段缺失不影响读取，schema 仍为 1。

`.mcasset/` 目录是本工具的工作区标记，也是「该目录已有快照」的唯一判据。

#### 改动判定（`stat` 短路 + 按需哈希）

用途：在「更新」与「移除」判定中识别文件是否被用户改过，同时满足 NFR-05。

对某路径 `p`，令 `rec` 为状态记录，`st` 为当前 `stat`：

| 步骤 | 条件 | 结论 | 是否读文件 |
|---|---|---|---|
| 1 | 文件不存在 | 缺失（不是「未改动」） | 否 |
| 2 | `st.size ≠ rec.size` | **已改动** | 否 |
| 3 | `abs(st.mtime_ns − rec.mtime_ns) > 2_000_000_000` | 可疑 | 否 |
| 4 | 其余 | **未改动** | 否 |
| 5 | 上一步为「可疑」或「已改动」时，计算 SHA-1 | 哈希等于 `rec.hash` → 实为未改动（仅元数据变化）；不等 → **已改动** | 是 |

**2 秒容差**只用于抵消文件系统时间粒度（FAT/exFAT 为 2 秒）与跨文件系统复制时的舍入。它带来的漏判窗口是「检出后 2 秒内被改动且体积完全不变」，实际不可达，接受此权衡。

**步骤 5 的作用**：避免 `touch`、杀毒软件重写、目录整体复制等只改元数据的操作把文件误判成「用户改动」而永久跳过。误判为「可疑」的代价只是一次哈希，不会误判为「用户改动」。

**元数据回写**：步骤 5 判定「实为未改动」时，用新的 `size`/`mtime_ns` 更新记录；该更新不改变 `hash`，不产生文件写入。

## schema 兼容规则

| 情形 | 行为 |
|---|---|
| 文件 `schema` 等于当前版本 | 正常读取 |
| 文件 `schema` **小于**当前版本 | 按旧格式读取；下次写入时升级为当前版本 |
| 文件 `schema` **大于**当前版本 | **拒绝使用**，退出码 10（配置过新），提示升级工具。不得静默降级或忽略未知字段 |
| 文件缺少 `schema` | 视为 schema 1 |

理由：读到更高版本说明用户用过更新的工具，静默降级会破坏其数据。

**当前只有 schema 1**，第二行暂无旧格式可读，实现上等价于按当前规则解析。

**同版本内的记录不完整**不作 schema 变更处理：若 `state.json` 的 `files` 值是字符串（缺 `size`/`mtime_ns`），该条目不视为损坏，按本文件「工作区状态」改动判定的第 5 步处理——哈希一致则就地补齐为对象，不一致则判为「已改动」。

**同 schema 的可选字段**缺失按各字段的默认值读取（如 `empty_dirs_pruned` 为 `false`，`scope` 为未记录）；字段存在但类型不符按文件损坏退出码 11。旧版本工具读到新版本写出的未知字段时忽略，不视为损坏。

## 文件损坏处理

| 情形 | 行为 |
|---|---|
| JSON 语法错误 | 退出码 11（文件损坏），指出文件路径与出错位置；不自动删除或覆盖 |
| 必填字段缺失 | 同上，指出缺哪个字段 |
| 字段类型错误 | 同上 |

恢复指引（写进消息），按文件区分：

| 文件 | 指引 |
|---|---|
| `config.json` | 删除后重新执行 `cfg` |
| `repo-scan.json` | 删除后重新执行 `cfg` |
| `manifests/<version>.json` | `checkout` 时加 `--rebuild`，或删除该文件 |
| `.mcasset/state.json` | 删除 `.mcasset/` 目录后重新检出（该目录是快照的唯一凭据，删除即放弃增量能力，已检出的文件不会被删除） |

**工具不自行修复**，避免掩盖问题。上述指引只写进消息，不自动执行。

---

## 目录布局

### 全局（不写仓库）

```
<MCASSET_HOME>/                # 默认按平台：%APPDATA%\mcasset 或 ~/Library/Application Support/mcasset
  config.json
  repo-scan.json
  manifests/
    1.20.1.json
    1.21.8.json
```

### 工作区

```
<当前目录>/
  .mcasset/
    state.json
  assets/
    minecraft/
      textures/  models/  blockstates/  lang/  sounds/  sounds.json
```

结构与标准资源包一致，但**不含 `pack.mcmeta`**（D-03）。

---
