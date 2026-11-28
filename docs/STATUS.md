# 任务状态

> 只保留**最新一次任务**的快照；每次任务结束时整体重写，不累积历史。
> **任务以「当前任务的改动全部提交」为结束标志**，因此「结束后」描述的是提交之后的状态。
> 历史变更看 `git log`，未解决的问题进 `docs/note/`。

## 任务

- 目标：修 `--only` / `--exclude` 的多值写法在 Windows shell 下的分词问题；`dev.cmd` 不再重建参数
- 附带：支持重复传参、全角逗号与顿号改为参数错误、多余位置参数补提示
- 分支：`main`
- 时间：2026-11-28 19:46 → 20:02

## 开始前

- HEAD：`80afa34 docs: 记录声明式范围的任务状态`
- 工作区：干净，无未提交改动
- 测试：`uv run pytest -q` → 194 passed
- 开发期配置：`MCASSET_HOME=.var/mcasset`；仓库 `D:/BHTM/game/SCC/.minecraft`

## 变更说明

| 提交 | 变更 |
|---|---|
| `docs: 明确范围参数的分隔符与重复给出` | 6.3 参数表标注「英文逗号、可重复」；4.1 / 4.6 补分隔符与合并语义；决策 12 记录只认英文逗号的理由；4.12 补两种参数错误；T55–T57 |
| `fix(deps): dev.cmd 按原始参数转发` | 改用 `%*`，只在 `-at` 前缀处做剥离；根因是 cmd 对批处理把 `,`、`;`、`=` 都当分隔符，原来用 `%~1` 重建参数时逗号已丢失 |
| `feat(cli): 范围参数可重复给出，全角逗号报错` | `--only` / `--exclude` 改为 `append`，按序合并去重；全角 `，` 与顿号 `、` 退出 1；「无法识别的参数」补一句提示；T55–T57 三项测试；README 同步 |
| 本次提交 `docs: 记录范围参数的任务状态` | 重写本文件 |

诊断结论（实测六种调用方式）：

| 调用方式 | 实际参数 | 结果 |
|---|---|---|
| Git Bash + `dev.sh` | `--only` `textures,lang` | 正常 |
| cmd + `dev.cmd`（修复前） | `--only` `textures` `lang` | 无法识别的参数 |
| PS + `dev.cmd`（修复前） | 同上 | 同上 |
| cmd 直接调 exe | `--only` `textures,lang` | 正常 |
| 全角逗号（任意 shell） | `--only` `textures，lang` | 修复前静默成空范围 |

## 结束后

- HEAD：本文件所在提交，短哈希用 `git log -1 --format=%h -- docs/STATUS.md` 取得
- 工作区：干净，任务改动全部提交
- 测试：`uv run pytest -q` → 197 passed
- 冒烟：
  - Git Bash：`--only textures,lang`、`--only textures --only lang` 均正常；`--only textures lang` 报错并附带提示；`--only "textures，lang"` 退出 1
  - cmd：`dev.cmd checkout 1.20.1 --only textures,lang --dry-run` 正常；`-at default` 前缀也能正确剥离
  - PS：`dev.cmd checkout 1.20.1 --only "textures，lang"` 退出 1，文案正确
  - `--dry-run` 复核：不写 `state.json`（前后 mtime 与体积一致）
- 遗留：
  - **全角逗号仍不支持**：按决策 12 只认英文逗号，但已从「静默空范围」改为显式报错。
  - 声明式范围的遗留不变：空目录不清理；空间检查偏保守、清单按版本不按实例缓存、无并发锁（见 `docs/spec/checkout.md` 第 9 节）。
  - 三份 Active note 仍在。
  - 版本：`0.1.0` 未变（按约定只在发布节点升）。
