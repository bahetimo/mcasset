# 清单路径可以逃出工作区，符号链接会被跟随

- 编号：S-09
- 状态：Active
- 提出：2026-11-30
- 关联：`docs/contract/compatibility.md` 的「兼容性」「路径来源」；AC-25；`src/mcasset/manifest/build.py::build`、`src/mcasset/paths.py::join`、`src/mcasset/materialize.py::apply`

## 已知事实

- 索引键与 jar 条目只要以 `assets/minecraft/` 开头就会进清单，`..` 不被过滤。
- `paths.join` 用 `abspath` 归一化，`assets/minecraft/../../evil.txt` 实测落到 `C:/ws/evil.txt`，多退几层可到 `C:/x`。也就是说，仓库提供的路径可以把文件写到工作区之外。
- 扫描与读写都用 `os.stat` / `open`，指向目录的链接会被当作普通目录展开（`paths.is_dir` 跟随）；工具不创建链接。
- 契约目前只要求「清单路径必须落在 `assets/minecraft/` 下」，并注明未做包含校验；AC-25 是未实现项。

## 当前猜想

- 本地仓库通常被视为可信输入，但整合包可能替换 jar；这是「写坏工作区之外」的风险，不只是数据正确性问题。
- 在清单生成时一次性校验路径（拒绝 `..`、绝对路径、盘符、控制字符）比每个文件写入前 realpath 更便宜，能挡住绝大多数情况；工作区内已存在的目录链接仍需写入时检查。
- 写入前 realpath 会增加上万次系统调用，需要对照 NFR-05 评估。

## 待验证

- 用合成仓库造 `..` 条目，确认当前确实会写出工作区。
- 评估两种实现：清单阶段拒绝非法路径，或写入前做 realpath 包含校验；也可以两者都做。
- 决定是否跳过指向目录的链接（会改变启动器用 junction 组织实例时的扫描结果）。

## 结论

（未解决；AC-25 待实现）
