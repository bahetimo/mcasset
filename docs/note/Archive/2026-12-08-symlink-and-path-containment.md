# 清单路径可以逃出工作区，符号链接会被跟随

- 编号：S-09
- 状态：Archived
- 提出：2026-11-30
- 归档：2026-12-08
- 关联：`docs/contract/compatibility.md` 的「路径包含」；AC-25、AC-42；`src/mcasset/pathsafety.py`、`src/mcasset/manifest/build.py::build`、`src/mcasset/materialize.py::check_containment`

## 已知事实

- 索引键与 jar 条目只要以 `assets/minecraft/` 开头就会进清单，`..` 不被过滤。
- `paths.join` 用 `abspath` 归一化，`assets/minecraft/../../evil.txt` 实测落到 `C:/ws/evil.txt`，多退几层可到 `C:/x`。也就是说，仓库提供的路径可以把文件写到工作区之外。
- 扫描与读写都用 `os.stat` / `open`，指向目录的链接会被当作普通目录展开（`paths.is_dir` 跟随）；工具不创建链接。
- 契约现在已要求路径包含：清单路径与状态路径先做字面校验，写入/删除前再做链接包含；AC-25 与 AC-42 已实现。

## 当前猜想

- 本地仓库通常被视为可信输入，但整合包可能替换 jar；这是「写坏工作区之外」的风险，不只是数据正确性问题。
- 在清单生成时一次性校验路径（拒绝 `..`、绝对路径、盘符、控制字符）比每个文件写入前 realpath 更便宜，能挡住绝大多数情况；工作区内已存在的目录链接仍需写入时检查。
- 写入前 realpath 会增加上万次系统调用，需要对照 NFR-05 评估。

## 待验证

- ~~用合成仓库造 `..` 条目，确认当前确实会写出工作区。~~ 已由 T2–T4 与端到端用例证实。
- ~~评估两种实现：清单阶段拒绝非法路径，或写入前做 realpath 包含校验；也可以两者都做。~~ 两层都做了：字面规则 + 链接包含。
- ~~决定是否跳过指向目录的链接（会改变启动器用 junction 组织实例时的扫描结果）。~~ 不跳过；扫描保持跟随，包含校验只约束写入与删除。

## 结论

已实现并归档。根因有三类：清单条目带 `..`、工作区目录 junction/符号链接被跟随、状态记录指向工作区外。处理分两层：

- **字面规则**：`pathsafety.is_safe_relative` 拒绝空串、控制字符、反斜杠、冒号、前导 `/`、空段与 `.`/`..`；`is_safe_manifest_path` 另要求 `assets/minecraft/` 前缀。清单生成、检出目标、状态记录与导出复用同一规则。
- **链接包含**：`pathsafety.Guard` 用 `realpath` 的父目录缓存判断真实落点；写入跟随目标文件链接，删除只查父目录；`.mcasset/state.json` 标记路径也检查。检出失败退 8，清理失败退 11，均在一个文件都不写/不删之前中止。

扫描仍跟随目录链接（D-34），因此启动器用 junction 组织实例时实例发现不变；硬链接与 TOCTOU 明确不防。真实仓库 `checkout 1.20.1` 首次 38.5 秒、零差异重复检出立即返回，NFR-05 预算内。契约、需求、决策与架构已回写；实现规格见 [`docs/spec/archive/path-containment.md`](../../spec/archive/path-containment.md)。
