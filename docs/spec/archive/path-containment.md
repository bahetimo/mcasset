# 路径包含实现规格（NFR-09）

- 轮次：2026-12-08
- 状态：已实现
- 上位契约：`docs/contract/compatibility.md` 的「路径包含」；`docs/contract/checkout-model.md` 的「路径安全」；`docs/contract/commands/checkout.md` 的「路径安全」；`docs/contract/commands/clean.md` 的「路径校验」「路径逃逸」「准确性边界」；`docs/contract/commands/export.md` 的「路径安全」；`docs/requirement.md` 的「非功能需求」「验收标准」
- 定位：把 S-09「清单路径可以逃出工作区，符号链接会被跟随」的取舍细化到可实现、可断言的程度；不替代契约。
- 归档说明：2026-12-08 起本文件归入 `archive/`，正文保留写作时点的章节号与提交计划；实现已落地，现行契约见上面的链接。实际测试落点与计划不同：`tests/test_cli_checkout.py` / `tests/test_cli_clean.py` 合并为 `tests/test_cli_path_safety.py`，并新增 `.mcasset` 标记路径用例。未勾项：push 门禁与 STATUS 收口待本任务收口完成。

## 1. 范围

做：

- 清单条目的字面校验：清单生成时拒绝非法路径；检出使用目标集合时再校验一次，挡住旧缓存与被手工改过的缓存。
- 状态记录的字面校验：检出与清理在接触磁盘之前校验 `state.json` 的键。
- 写入与删除前的链接包含校验：检出对计划中的写入与删除、清理对实际要删的文件，按解析后的真实路径判断是否仍在工作区内。
- 字面规则统一到一个基础层模块；导出与清理改用同一套规则。
- 单元用例与端到端用例，含 junction、符号链接与中文/空格路径。
- 契约、需求、决策、架构与 S-09 的回写计划（第 5 节）。

不做：

- 不改变扫描对链接的跟随：`repo.scan` 的 `versions/` 扫描、`paths.iter_files`、`workspace.ranges.scan_disk`、`diff` 的工作区扫描都保持现状。
- 不校验只读路径的链接包含：`status` 对状态记录的读取、`export` 工作区源对状态记录的读取、`diff` 的工作区扫描不属于 NFR-09「写入工作区」的范围。导出仍校验 ZIP 条目名的字面合法性，但那是输出安全，不是链接包含。
- 不做 TOCTOU 防护，不检测硬链接。
- 不新增 CLI 参数，不改清单缓存 `schema`，不自动删除非法缓存。
- 不改 `paths.join` 的归一化行为；校验放在入口，不在拼接函数里兜底。

本轮交付物为实现规格、代码、测试与文档回写；写作时点本节只列规格，实现落点见第 6 节。

## 2. 数据来源与分层

| 输入 | 来源 | 用途 |
|---|---|---|
| 索引条目 | `repo.iter_index_entries` → `manifest.build` | 生成清单前做字面校验 |
| jar 条目 | `repo.open_jar` → `manifest.build` | `member_name` 归一后、读内容前做字面校验 |
| 清单缓存 | `manifest.store.load` | 不在读取处校验；由检出目标与导出的使用点校验 |
| 工作区状态 | `workspace.store.load_state` | 检出与清理在 `plan` / `classify` 前做字面校验 |
| 磁盘现状 | `os.path.realpath`、`os.path.islink`、`os.path.dirname` | 链接包含校验 |

分层：

- 基础层新增 `pathsafety`：字面规则与 `Guard`，只导入 `paths` 与标准库。`paths.py` 已有 244 行，接近 250 行上限，新增判定不塞进 `paths.py`。
- `manifest` 在生成时调用字面规则；`workspace` 的状态校验与清理包含校验调用同一模块；`materialize` 承载检出的写入/删除包含校验；`app` 只编排顺序与错误消息。
- `pathsafety` 必须登记进 `check/test_architecture.py` 的 `BASE`，否则新增顶层模块会逃过分层检查。

## 3. 本轮决策

| 编号 | 决策 | 理由 |
|---|---|---|
| 1 | 非法清单路径整次失败（退出 8），不跳过条目、不写清单缓存 | 整合包替换 jar 是篡改信号；跳过会产出不完整工作区并污染全局缓存。与导出侧 D-16「命中整次失败」同口径 |
| 2 | 清单校验分两处：生成时校验来源，检出使用目标集合时再校验一次 | 只校验生成挡不住旧版本生成的缓存与被手工改过的缓存；只校验使用点会让非法条目进入缓存。`manifest.load` 不做校验，避免把导出的 8 变成 11 |
| 3 | 状态记录的字面校验在 `plan` / `classify` 之前，退出 11 | 状态路径会进入删除候选；先校验才能保证「一个文件都不写、不删」。与 `clean` 现有「记录路径逃出工作区」同码 |
| 4 | 字面规则统一：清单生成与检出目标用 `is_safe_manifest_path`（非空 `assets/minecraft/` 前缀）；状态记录、清理与导出用 `is_safe_relative` | 清单与状态是两种路径空间；状态用例与既有 `clean` 语义允许 `a.txt` 这类相对路径，导出工作区源也以状态记录为源。导出随共享规则收紧 `.`、空段、冒号与反斜杠，但不额外要求清单前缀 |
| 5 | 链接包含用 `realpath`，不用 `islink` 判断目录链接 | Windows junction 的 `islink` 为假但 `realpath` 能解析；实测 junction 会被当作普通目录展开 |
| 6 | 父目录 `realpath` 按目录缓存；写入目标再单独检查文件链接；删除只检查父目录 | 逐文件 `realpath` 实测约 2.8 ms/个，一万个约 34 秒；按目录缓存后 453 个目录约 0.48 秒。删除文件链接只移除链接本身，不跟随目标 |
| 7 | 包含校验覆盖计划路径与 `.mcasset/state.json`，在空间检查与 `.mcasset/` 标记之前；清理在 `classify` 之后、任何删除之前；预演同样校验 | 失败时不产生任何写入或删除，也不创建占用标记；预演要与真实执行同结论。状态文件本身也可能是链接的落点，不能只查 plan/cleaning |
| 8 | 扫描仍跟随链接，不跳过目录链接 | 启动器常用 junction 组织实例；跳过会改变 `cfg` 的版本列表与 `diff` 的工作区结果。包含校验只约束写入与删除 |
| 9 | 退出码：清单字面非法 8；状态字面非法 11；检出链接逃逸 8；清理链接逃逸 11 | 清单是外部输入被篡改，与导出一致；状态文件内容是本地元数据损坏，与 `clean` 一致；链接是执行条件问题 |
| 10 | 不改清单缓存 `schema`，非法旧缓存只在使用时报错并提示 `--rebuild` 或删除缓存 | 升 `schema` 不会自动拒绝低版本缓存；缓存可能仍有价值，不应因路径问题自动删除 |

## 4. 行为规格

### 字面规则

`pathsafety` 提供三个纯函数：

- `is_safe_relative(name)`：状态记录等相对路径是否可安全拼在工作区根下。
- `is_safe_manifest_path(name)`：`assets/minecraft/` 下的清单路径是否合法。
- `unsafe_paths(names)` / `unsafe_manifest_paths(names)`：返回按码位升序的非法名单，交给调用方生成消息。

`is_safe_relative` 全部条件：

1. 非空；
2. 不含 `U+0000`–`U+001F` 与 `U+007F` 控制字符；
3. 不含反斜杠 `\`；
4. 不含冒号 `:`（覆盖盘符与 Windows 数据流语法）；
5. 不以 `/` 开头；
6. 按 `/` 切分后，每一段非空，且不是 `.` 或 `..`。

中文、空格与其他 Unicode 字符不拒绝；不做 NFC/NFD 归一化。

`is_safe_manifest_path` 在 `is_safe_relative` 之上要求：

- 以 `assets/minecraft/` 开头；
- 前缀之后还有内容（不能只有 `assets/minecraft/`）。

判定示例：

| 输入 | `is_safe_relative` | `is_safe_manifest_path` |
|---|---|---|
| `assets/minecraft/textures/block/stone.png` | 真 | 真 |
| `assets/minecraft/lang/中文 空格.json` | 真 | 真 |
| `assets/minecraft/../../evil.png` | 假 | 假 |
| `assets/minecraft/../../../evil.png` | 假 | 假 |
| `assets/minecraft//a.png` | 假 | 假 |
| `assets/minecraft/./a.png` | 假 | 假 |
| `/abs/evil.png` | 假 | 假 |
| `C:/abs/evil.png` | 假 | 假 |
| `C:relative.png` | 假 | 假 |
| `assets\minecraft\a.png` | 假 | 假 |
| `assets/minecraft/a\x01.png` | 假 | 假 |
| `notes.txt` | 真 | 假（不在清单路径空间） |

### 清单生成

`manifest.build` 在两处校验，命中即抛 `McassetError(EXIT_PARTIAL, ...)`：

1. 索引条目：`manifest.build` 的索引循环中、`paths.is_file(repo.object_path(...))` 之前（`repo.iter_index_entries` 已补好 `assets/` 前缀）；
2. jar 条目：`repo.member_name` 与 `_keep` 之后、`archive.open` 读内容与计算 SHA-1 之前。

校验用 `is_safe_manifest_path`。错误消息固定：

```text
错误：清单中的路径不合法：assets/minecraft/../../../evil.png。
该路径可能逃出工作区或导出目录；请检查仓库的索引或 jar 是否被篡改。
```

- 抛出发生在 `manifest.build` 内部，`obtain_manifest` 的 `manifest.save` 不会执行；已有缓存保持原样。
- 非法条目即使被 `_keep` 判定为不在产品范围（如非 `assets/minecraft/` 前缀），也不会进入校验：它本来就不会进清单。
- `manifest.build` 的签名与返回值不变；合法输入仍返回 `(Manifest, warnings)`。

### 检出目标校验

`app.checkout` 在 `scope.select` 得到 `target` 之后、`workspace.plan` 之前：

- 调 `pathsafety.unsafe_manifest_paths(target)`，非空即抛 `McassetError(EXIT_PARTIAL, ...)`。
- 错误消息固定：

```text
错误：清单中的路径不合法：assets/minecraft/../../../evil.png。
该路径可能逃出工作区；请加 --rebuild 重新生成清单，或删除该清单文件后重试。若仍出现，请检查仓库的索引或 jar 是否被篡改。
```

- 该校验只覆盖**本次目标集合**：`--only` 排除掉的非法条目不会让本次检出失败，因为它们不会被写入；生成时的校验已经挡住新清单中的任何非法条目。
- `--dry-run` 同样校验，并在校验失败时停止。
- 失败时不进入 `plan`，不检查空间，不创建 `.mcasset/`。

### 状态记录校验

`workspace.model` 提供 `invalid_paths(files)`，返回 `files` 键中未通过 `is_safe_relative` 的路径，按码位升序。`workspace` 包对外导出该函数。

检出：`workspace.load_state` 之后、`workspace.classify` / `steps.guard_dir` 之前调用。`state` 为 `None` 时跳过校验，继续目录冲突判定。非空时：

```text
错误：状态记录的路径 assets/minecraft/../../../victim.txt 不在工作区内。
状态文件可能已损坏；本次未写入任何文件。删除 .mcasset/ 后重新检出（必要时加 --adopt）。
```

退出 11。这样状态文件损坏优先于目录冲突（7），与 `clean` 现有顺序一致。

清理：沿用现有位置（`load_state` 之后、`classify` 之前）与现有消息，只把实现换成同一函数；退出 11，一个文件都不删。

状态路径不要求 `assets/minecraft/` 前缀：现有 `clean` 用例与语义允许工具记录过的任意安全工作区相对路径。

### 链接包含校验

`pathsafety.Guard`：

- 构造：`base = paths.match_key(real(root))`，其中 `real(p)` 是 `paths.display(os.path.realpath(paths.fs(p)))`；缓存键 `paths.match_key(parent)` → `real(parent)`。
- `escapes(target, *, follow_target) -> str | None`：
  1. `parent = os.path.dirname(target)`；取 `real(parent)`（按父目录缓存）。若它不在 `base` 内（不等于 `base` 且不以 `base + "/"` 开头），返回该真实路径；
  2. `follow_target` 为真且 `os.path.islink(paths.fs(target))` 为真时，取 `real(target)`；若不在 `base` 内，返回该真实路径；
  3. 否则返回 `None`。
- `realpath` 用 `paths.fs` 交给操作系统，再用 `paths.display` 去掉扩展前缀；比较用 `paths.match_key`，与平台大小写规则一致。`realpath` 会解析路径中已存在的链接祖先；不存在的尾段保留在解析结果里，因此「junction 下的新子目录」也会被识别为外部。
- `realpath` 或 `islink` 抛 `OSError`（权限、非法字符等）时按不安全处理，即 `escapes` 返回该路径，由调用点按 8 / 11 报错；不把异常透出成堆栈。
- `target` 由调用方用 `paths.join(root, relative)` 得到，已是绝对、正斜杠路径；`relative` 的字面校验已在入口完成。

调用点：

| 场景 | 检查对象 | `follow_target` | 失败 |
|---|---|---|---|
| 检出写入 | `plan.writes` 的每个 `write.path` | 真 | 退出 8 |
| 检出删除 | `plan.removes` 的每个路径 | 假 | 退出 8 |
| 检出标记/状态写入 | `root/.mcasset/state.json` | 假 | 退出 8 |
| 清理删除 | `Cleaning.removed` 的每个路径 | 假 | 退出 11 |
| 清理标记/状态删除 | `root/.mcasset/state.json` | 假 | 退出 11 |

检出的失败消息：

```text
错误：路径 assets/minecraft/textures/block/stone.png 经链接指向工作区之外：C:/outside/block/stone.png。
请移除该链接或换一个工作区；本次未写入或删除任何文件。
```

清理的失败消息：

```text
错误：状态记录的路径 assets/minecraft/textures/block/stone.png 经链接指向工作区之外：C:/outside/block/stone.png。
本次未删除任何文件；请移除该链接后重试。
```

标记路径的失败消息：

```text
错误：路径 .mcasset/state.json 经链接指向工作区之外：C:/outside/state.json。
请移除该链接或换一个工作区；本次未写入或删除任何文件。
```

清理的标记路径消息只把最后一句换成「本次未删除任何文件；请移除该链接后重试。」

- 检出在 `plan` 之后、`check_space` 之前调用 `materialize.check_containment(plan, root)`；先检查标记路径，再遍历 `plan.writes`（follow=true）与 `plan.removes`（follow=false）。`plan.writes` 与 `plan.removes` 都为空时，标记检查仍执行，然后返回。
- `clean` 在 `classify` 之后、`--dry-run` 分支与真实执行之前调用 `workspace.clean.check_containment(cleaning)`；先检查标记路径，再遍历 `cleaning.removed`（follow=false）。`cleaning.removed` 为空时，标记检查仍执行，然后返回。
- 标记路径检查用 `workspace.state_path(root)`，`follow_target=False`；父目录是 `.mcasset`，因此 junction 或目录符号链接指向外部时，`realpath` 会把 `state.json` 的父目录解析到外部。即使 `state.json` 尚不存在，也按父目录解析结果判断。
- 目标不存在、父目录是普通目录时视为安全；父目录不存在但最近存在祖先解析后在工作区内，也视为安全（缺的目录由本工具创建）。
- 删除目标是文件链接时允许删除：`paths.remove` 移除的是链接本身，不会动目标文件；但若链接位于工作区内、目标在工作区外，写入仍然会被拦住。

### 扫描不跳过链接

以下行为保持不变：

- `repo.scan` 用 `paths.is_dir` 判断 `versions/<实例>`，junction 仍被当作实例目录；
- `paths.iter_files` 继续跟随目录链接，并用 `realpath` 去重防环；
- `workspace.ranges.scan_disk` 与 `diff` 工作区模式仍展开链接目标中的文件，属于只读。

后果写进契约：指向工作区外的链接目录在 `diff` 中仍会显示为目标/状态之外的文件，但检出与清理不会通过它写入或删除；用户要处理这类目录，只能自己移除链接或换工作区。

### 导出

`app.export_paths.check_safe_paths` 改用 `is_safe_relative`，仍逐条校验并整次失败（退出 8），消息保持不变：

```text
错误：清单中的路径不合法，无法安全导出：assets/minecraft/../../../evil.png。
该路径可能逃出解压目录；请检查仓库的索引或 jar 是否被篡改。
```

- 不额外要求 `assets/minecraft/` 前缀：仓库导出的条目已由清单生成保证前缀；工作区导出的条目来自状态记录，与清理共用同一相对路径规则。
- 行为变化：缓存清单或状态记录中的 `assets//a.png`、`assets/./a.png`、`assets/minecraft/C:/a.png` 以及反斜杠路径现在也会被拒绝；此前只拒绝 `..`、绝对路径、盘符、反斜杠与控制字符。
- `manifest.build` 的生成校验会让非法新清单更早失败，导出仍保留自己的使用点校验。

### 顺序与失败边界

检出流水线变为：

```text
配置 → 版本/实例 → 状态读取与字面校验 → 目录 → 索引 → 清单 → 范围 → 目标字面校验 → 计划 → 链接包含 → 空间 → 执行
```

- 状态字面校验失败：不进入目录冲突判定，不生成清单，不创建 `.mcasset/`。
- 目标字面校验失败：不进入计划，不检查空间，不创建 `.mcasset/`。
- 链接包含失败（含 `.mcasset/state.json` 标记路径）：不进入空间检查，不创建 `.mcasset/`，不写任何文件、不删任何文件。
- 空间检查失败仍保持现有行为：一个文件都不写，`.mcasset/` 不创建。
- `--dry-run` 走完上述所有校验，只跳过执行与状态写入。
- 清理顺序：读状态 → 字面校验 → 归类 → 链接包含（含标记路径） → 预演/执行 → 标记处置。链接包含失败时不删任何文件，`state.json` 保持原样。

### 退出码与消息汇总

| 情形 | 码 | 消息要点 |
|---|---|---|
| 清单生成遇到非法路径 | 8 | 「清单中的路径不合法：<路径>」+ 检查索引/jar |
| 检出目标含非法路径（旧缓存/手改缓存） | 8 | 同上 + `--rebuild` 或删除缓存 |
| 检出状态记录含非法路径 | 11 | 「状态记录的路径 <路径> 不在工作区内」+ 未写入 + 删除 `.mcasset/` 后重检 |
| 检出写入或删除经链接逃逸 | 8 | 相对路径 + 真实落点 + 未写入或删除 |
| 检出标记/状态写入经链接逃逸 | 8 | `.mcasset/state.json` + 真实落点 + 未写入或删除 |
| 清理状态记录含非法路径 | 11 | 现有消息，不变 |
| 清理删除经链接逃逸 | 11 | 相对路径 + 真实落点 + 未删除 |
| 清理标记/状态删除经链接逃逸 | 11 | `.mcasset/state.json` + 真实落点 + 未删除 |
| 导出条目非法 | 8 | 现有消息，不变 |

### 性能预期

- 字面规则是纯字符串检查，每个条目一次，11k 条目可忽略。
- 链接包含在空计划时为零成本：零差异重复检出不增加开销。
- 首次与增量检出按父目录缓存 `realpath`，并对每个写入目标做一次 `islink`。本机实测：453 个目录 0.48 秒，5920 个文件 `islink` 0.79 秒；11k 文件预计 1.5–2 秒，仍在 NFR-05 的 60 秒 / 10 秒预算内。
- 若真实仓库冒烟超出预算，再把父目录判定改为 `lstat` + `st_reparse_tag`，只在命中重解析点时 `realpath`；本轮不预先复杂化。

## 5. 需要回写的权威文档

| 文档 | 回写内容 |
|---|---|
| `docs/contract/compatibility.md` | 「兼容性」的「符号链接」「路径来源」两行改写；新增「路径包含」小节：字面规则、链接规则（含 `.mcasset/state.json`）、扫描仍跟随、TOCTOU 与硬链接边界 |
| `docs/contract/checkout-model.md` | 新增或前置「路径安全」段：状态校验、目标校验、链接包含（含标记路径）都在空间检查与占用标记之前；`--dry-run` 同样执行；失败不写文件、不建标记 |
| `docs/contract/commands/checkout.md` | 新增「路径安全」小节，放在「空间检查」之前，给出 8 / 11 两类错误示例与 `.mcasset/state.json` 标记路径示例；「空间检查」说明其前置校验 |
| `docs/contract/commands/clean.md` | 「路径校验」改为共享字面规则（反斜杠与冒号也拒绝）；「路径逃逸」补链接情形与 `.mcasset/state.json` 标记路径；「准确性边界」删去「AC-25 不在本轮」并写明硬链接、TOCTOU 边界 |
| `docs/contract/commands/export.md` | 「输出文件判定」下补「条目路径安全」：共享相对规则（不要求清单前缀）、拒绝规则与缓存/状态记录场景，说明导出侧仍独立校验 |
| `docs/requirement.md` | NFR-09 改为已实现并指向 AC-25 与新增的链接包含验收项（编号在回写时分配）；NFR-09 说明段改写；AC-25 示例改为三层 `..`，判据改为「退出码 8、不跳过条目、工作区外无文件」，并补「两层只到工作区根」的断言；11.2 新增链接包含验收项（检出与清理各一条判据，含 `.mcasset` 标记路径），编号在回写时分配；11.2 段落与「追溯矩阵」同步 |
| `docs/decisions.md` | 新增两条决策（编号在回写时分配）：两层校验、统一字面规则、非法路径整次中止；扫描保持跟随链接，包含校验只约束写入与删除 |
| `docs/architecture.md` | checkout 数据流加状态校验、目标校验与链接包含（含标记路径）；clean 数据流加包含校验；基础层名单与目录布局加 `pathsafety` 模块；目录树补新增的 pathsafety 测试文件；现状表加一行 |
| `docs/note/Active/symlink-and-path-containment.md` | 「结论」写实测与取舍，状态改 `Archived`，移到 `docs/note/Archive/2026-12-08-symlink-and-path-containment.md` |
| 本文件 | 实现完成后状态改「已实现」，勾选完成判据，移入 `docs/spec/archive/path-containment.md` 并加归档说明 |
| `docs/STATUS.md` | 任务收口时整体重写 |

`docs/contract/errors.md` 不新增退出码，无需改动。`README.md` 与 `AGENTS.md` 不描述路径安全细节，无需改动。

## 6. 实现落点

```text
src/mcasset/pathsafety.py（新） — is_safe_relative、is_safe_manifest_path、unsafe_paths、
                     unsafe_manifest_paths、Guard（realpath 缓存、escapes）
src/mcasset/manifest/build.py（改） — 索引与 jar 条目在哈希前做字面校验并抛 8
src/mcasset/app/checkout.py（改） — load_state 后校验状态路径；scope.select 后校验目标；
                     plan 后调用 materialize.check_containment；更新顺序注释
src/mcasset/materialize.py（改） — check_containment(plan, root)：先查
                     workspace.state_path(root)，再按写 follow、删不 follow 遍历
src/mcasset/workspace/model.py（改） — invalid_paths(files)，使用 pathsafety
src/mcasset/workspace/__init__.py（改） — 导出 invalid_paths
src/mcasset/workspace/clean.py（改） — 删除本地 _safe / invalid_paths；新增
                     check_containment(cleaning)，先查标记路径再查 removed
src/mcasset/app/clean.py（改） — invalid_paths 改从 workspace 导入；classify 后调用
                     check_containment
src/mcasset/app/export_paths.py（改） — check_safe_paths 改用 is_safe_relative，
                     删除本地 _unsafe 与 re
check/test_architecture.py（改） — BASE 增加 pathsafety
tests/test_pathsafety.py（新） — 字面规则矩阵与 Guard 单元用例
tests/test_manifest.py（改） — 生成拒绝索引/jar 非法路径
tests/test_materialize.py（改） — check_containment 的写/删/链接用例
tests/test_workspace_clean.py（改） — invalid_paths 来源变更、清理包含用例
tests/test_cli_checkout.py（改） — 清单逃逸、状态逃逸、junction/符号链接端到端
tests/test_cli_clean.py（改） — 链接逃逸端到端
tests/test_export.py（改） — 收紧后的字面规则用例
```

行数预估：`pathsafety` 约 80 行；`materialize` 约 195 行；`workspace.clean` 约 215 行；其余改动各 10–20 行；均在 250 行上限内。

## 7. 测试清单

| 编号 | 用例 | 对应 |
|---|---|---|
| T1 | 字面规则矩阵：正常路径、中文与空格通过；`..`、`.`、空段、绝对路径、盘符/冒号、反斜杠、控制字符、空串拒绝；`notes.txt` 只在状态规则下通过 | 契约「路径包含」字面规则 |
| T2 | 合成仓库索引键 `minecraft/../../../evil.png`：`manifest.build` 抛 8，消息含路径，缓存文件未生成 | AC-25 |
| T3 | jar 条目 `assets/minecraft/../../../evil.png`（含反斜杠写法归一后）：同上，抛 8 且未读大条目内容 | AC-25 |
| T4 | 空工作区检出含上述索引与 jar 条目的版本：退出 8，工作区外没有任何新文件，`.mcasset/` 不存在 | AC-25 |
| T5 | 先正常生成缓存，再手工把缓存条目改成 `assets/minecraft/../../../evil.png`：检出退出 8，未写文件；`--rebuild` 若仓库正常可成功 | 决策 2 |
| T6 | 两层 `..`（`assets/minecraft/../../evil.png`）也被拒，证明路径空间校验不依赖是否真正逃出根目录 | AC-25、决策 4 |
| T7 | 状态记录 `assets/minecraft/../../../victim.txt`：检出退出 11，外部 victim 内容不变，未生成清单 | 决策 3 |
| T8 | 状态记录绝对路径 `C:/victim.txt` 与 `/abs/victim.txt`：检出退出 11 | 决策 3、T1 |
| T9 | 工作区 `assets/minecraft/textures` 为指向外部目录的 junction：检出写该子包退出 8，外部目录无新文件，`.mcasset/` 未创建 | 拟新增的链接包含验收项 |
| T10 | 同上但目录链接指向工作区内：检出成功，文件落在链接目标内（允许合法内部链接） | 决策 5、6 |
| T11 | 写入目标是文件符号链接且指向外部：检出退出 8，目标文件未改动；Windows 无权限创建符号链接时跳过 | 拟新增的链接包含验收项 |
| T12 | 检出删除：状态记录位于指向外部的 junction 下，目标版本不含该路径：退出 8，外部文件未被删 | 拟新增的链接包含验收项 |
| T13 | 检出删除目标是文件符号链接（指向外部）：允许删除链接本身，外部目标仍在 | 决策 5、6 |
| T14 | 清理：状态记录位于指向外部的 junction 下，`clean` 与 `clean --dry-run` 都退出 11，外部文件内容与 mtime 不变 | 拟新增的链接包含验收项 |
| T15 | 清理普通目录回归：既有 clean 用例全绿；`invalid_paths` 迁移后消息与 11 不变 | 契约 clean「路径校验」 |
| T16 | 导出：缓存清单或状态记录中的 `assets//a.png`、`assets/./a.png` 等新拒绝情形退出 8，输出文件不存在 | AC-29、决策 4 |
| T17 | `Guard` 单元：junction 下存在/不存在的子路径都解析到外部；父目录缓存只解析一次；大小写与正反斜杠比较正确 | 决策 5、6 |
| T18 | 顺序：状态非法时未生成清单缓存；链接逃逸时未创建 `.mcasset/`、未写任何文件；`--dry-run` 与真实执行同结论 | 决策 3、7 |
| T19 | 性能手工验收：真实仓库 `checkout 1.20.1` 首次与增量耗时增加不超过 2 秒；零差异重复检出不超过 10 秒 | NFR-05、AC-21 |
| T20 | 结构门禁：`pathsafety` 已登记，新增文件通过分层、封装边界、250 行与不 `print` 检查 | `AGENTS.md` 的「约束」 |
| T21 | `.mcasset` 为指向外部目录的 junction（内部放一份有效 `state.json`）：检出与 `--dry-run` 都退出 8，外部 state 未改写、工作区未写资源文件；`clean` 与 `--dry-run` 都退出 11，外部 state 未被删除 | 决策 7、拟新增的链接包含验收项 |

## 8. 提交拆分

| 序 | 提交 | 内容 |
|---|---|---|
| 1 | `docs: 定义路径包含的契约与验收` | 第 5 节中的 `contract/` 文件与 `requirement.md`；决策留到实现完成后回写 |
| 2 | `docs: 记录路径包含实现规格` | 本文件 |
| 3 | `feat(manifest): 清单生成拒绝非法路径` | `pathsafety` 的字面规则、`manifest.build`、T1–T3 的单元部分 |
| 4 | `feat(workspace): 校验状态路径与链接包含` | `pathsafety.Guard`、`workspace.model`、`workspace.clean`、`materialize.check_containment`、T7、T10、T13、T17 的单元部分 |
| 5 | `feat(cli): 检出与导出接入路径校验` | `app.checkout`、`app.clean`、`app.export_paths`、T4–T6、T8、T9、T11、T12、T14–T16、T21 的端到端 |
| 6 | `docs: 回写决策、架构与归档 S-09` | `decisions.md`、`architecture.md`、S-09 归档、本文件改「已实现」并归档 |
| 7 | `docs: 收口路径包含任务状态` | `docs/STATUS.md`；按收口规则先提交占位版本再回填哈希 |

## 9. 非目标与遗留

- **只读路径**：`status`、`export` 工作区源、`diff` 工作区扫描仍可读取状态记录或链接目标中的外部文件。这是读取，不是写入；若担心信息暴露，应另立条目，不在本轮扩大。
- **硬链接**：路径解析看不到「同一个文件的另一个名字」；指向工作区外的硬链接写入无法用包含校验拦住。契约的「准确性边界」明确写出。
- **TOCTOU**：包含校验与真正 `open` / `remove` 之间，目录可能被本机其他进程换成链接。能改写工作区目录的进程不在威胁模型内。
- **目录链接别名**：两个清单路径经内部链接指向同一文件时可能写两次；不构成逃逸，不在本轮。
- **Windows 尾随点/空格**：不额外拒绝段尾的点或空格；Minecraft 资源路径不含这类名字，暂不作为攻击面。
- **非法缓存**：不自动删除，也不升 `schema`；用户按消息加 `--rebuild` 或删除缓存。
- **清理的读取**：`classify` 在包含校验前可能已 `stat` 或哈希链接目标中的文件（只读元数据/内容）；不做提前扫描，保持现有判定顺序。

## 10. 完成判据

- [x] 第 5 节的契约与需求回写完成，AC-25 示例改为三层 `..`，链接包含验收项落到 AC-42
- [x] 本规格通过评审并冻结
- [x] `pathsafety` 字面规则与 T1 通过
- [x] 清单生成拒绝非法路径（T2、T3）
- [x] 检出端到端覆盖清单、状态、链接三类逃逸（T4–T13、T18、T21；文件符号链接用例在无权限平台跳过）
- [x] 清理端到端覆盖链接逃逸与既有回归（T14、T15、T21）
- [x] 导出收紧规则与 T16 通过
- [x] 真实仓库 `checkout 1.20.1` 冒烟通过：首次 38.5 秒（5234 个新增），零差异重复检出立即返回；性能在 NFR-05 预算内
- [x] 结构门禁通过：`pathsafety` 已登记，全部文件不超过 250 行，无新增 `print`
- [x] S-09 结论写完并归档到 `docs/note/Archive/`
- [x] 本文件改「已实现」、勾完判据并归档到 `docs/spec/archive/`
- [ ] `check/gate.py commit` 与 `push` 通过
- [ ] `docs/STATUS.md` 收口，本任务全部改动已提交
