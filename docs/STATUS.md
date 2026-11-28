# 任务状态

> 只保留**最新一次任务**的快照；每次任务结束时整体重写，不累积历史。
> **任务以「当前任务的改动全部提交」为结束标志**，因此「结束后」描述的是提交之后的状态。
> 历史变更看 `git log`，未解决的问题进 `docs/note/`。

## 任务

- 目标：实现 `mcasset checkout`（FR-04、FR-05）：版本与实例解析、清单生成与缓存、范围裁剪、八类计划、空间检查、三阶段落盘与工作区状态
- 附带：`.mcasset/` 作为中断占用标记（契约回写）；索引重解析与扫描结果的对比告警；dev 脚本把配置与冒烟工作区固定在 `.var`
- 分支：`main`
- 时间：2026-11-28 13:13 → 18:45

## 开始前

- HEAD：`c748c1f docs: 约定提交正文并记录 list 任务状态`
- 工作区：干净，无未提交改动
- 测试：`uv run pytest -q` → 80 passed
- 开发期配置：`MCASSET_HOME=.var/mcasset`；仓库 `D:/BHTM/game/SCC/.minecraft`（15 个版本、12 个索引、331769 个文件）

## 变更说明

| 提交 | 变更 |
|---|---|
| `docs: 新增 checkout 本轮实现规格` | 新增 `docs/spec/checkout.md`：10 条决策、判定顺序、清单与失效、范围、8 类计划、三阶段落盘、输出与消息、T1–T51、提交拆分；并补 4.4.1 索引对比 |
| `docs: 明确中断续跑、接管判定与索引提示` | `specification.md` 四处回写：`.mcasset/` 作为占用标记（6.3 / 7.2 / 7.3）、7.1 行序优先级、5.2 索引不一致的告警 |
| `feat(paths): 补充流式写入与磁盘空间原语` | `write_stream`（写后取 `size`/`mtime_ns`）、`stat_ns`、`sha1_stream`、`makedirs`、`remove`、`free_bytes`、`open_binary` |
| `feat(repo): 按实例读索引、objects 与 jar 条目` | `instance_paths`、`resolve_index_of`、`iter_index_entries`、`object_path`、`open_jar`、`member_name`；索引损坏与 jar 不可读统一退出 8 |
| `feat(manifest): 清单生成、缓存与失效判定` | `Entry`/`Manifest`、`resolve`（5.3 六步）、`Scope`、`build`（两种来源、重叠以 jar 为准、缺对象与大小写冲突告警）、`is_stale`、`load`/`save` |
| `feat(workspace): 状态读写与增量计划` | `State`/`Record`/`Plan`、`classify`（目录判定）、`_physical`（stat 短路 + 按需哈希 + 元数据回写）、`plan`（八类 + `--force` 重分类）、`next_state` |
| `feat(sync): 空间检查与两阶段物化` | `check_space`、`apply`（写后删、单文件失败退出 8）、`touch_marker` |
| `fix(deps): dev 脚本不再切换工作目录` | 原脚本 `cd` 到仓库根，`checkout` 会把资源写进源码仓库；改用 `uv run --project` |
| `fix(manifest): 范围前缀以 assets/minecraft 为基准匹配` | `Scope` 原先拿前缀比完整路径，`--only textures` 一条也命中不了 |
| `fix(workspace): 保留跳过记录，读取失败按部分失败报出` | 跳过路径的记录被丢掉导致保护只生效一次；读失败被当成「已改动」静默吞下 |
| `feat(cli): 实现 checkout 命令` | 子命令与全部渲染；28 项端到端测试；README / AGENTS / architecture / 规格同步 |
| `feat(deps): dev 脚本把配置与冒烟工作区固定在 .var` | 工作目录切到 `.var/workspace/<名字>`，`-at` 指定且必须已存在；修 `dev.cmd` 的 `--env-file` 反斜杠回归 |
| 本次提交 `docs: 记录 checkout 任务状态` | 重写本文件 |

行为结果：

- 首次检出按清单写入全部文件，增量按 8 类处理；`--force` 只改「跳过」类，`--adopt` 只放开陌生目录，两者不可互替。
- 状态最后写、且只在有变化时重写；`.mcasset/` 在写第一个文件前创建，中断后重跑不会被判成陌生目录。
- 跳过保护跨次生效：被改动的文件既不被覆盖也不被删除，记录留在状态里。
- 范围限定时只处理范围内路径，范围外的既有文件与状态记录原样保留。
- 输出固定为四种进度行 + 四类计数 + 跳过警告（覆盖/删除分开）+ 共用索引提示；`--dry-run` 不写清单、不建 `.mcasset/`。
- 扫描结果过期不影响检出内容：索引按实例重新解析，与缓存不一致只告警。

## 结束后

- HEAD：本文件所在提交，短哈希用 `git log -1 --format=%h -- docs/STATUS.md` 取得
- 工作区：干净，任务改动全部提交
- 测试：`uv run pytest -q` → 189 passed
- 冒烟（真实仓库 `D:/BHTM/game/SCC/.minecraft`，工作区在 `.var/workspace/default`）：
  - 首次检出 `1.20.1`：11154 个文件 / 616.3 MB / 24.7 秒（E: 卷）
  - 增量 `1.20.1 → 1.21.8`：新增 3937、更新 5901、移除 1132、跳过 0
  - 幂等：四类计数全 0，`state.json` 的 mtime 与体积不变
  - AC-02：jar 20/20、objects 20/20 抽样哈希一致
  - AC-03：增量目录与直接检出的路径集合相同（13959 条），200 条抽样哈希一致
  - AC-11：工作区前缀 219 字符 + 最长资源路径 97 字符，写入成功且哈希一致
  - NFR-01：本次读取过的 23 个仓库文件（两个 jar、版本 json、全部索引）大小与 mtime 未变
- 环境观察：E: 卷上删除「刚写完的文件」约 180–500 ms/个（`rm -rf` 删旧文件仅 1.3 ms），删除密集的增量因此耗时数百秒；同样操作在 C: 上为 48 秒。NFR-05 的耗时必须在正常卷上测。
- 遗留：
  - `docs/spec/checkout.md` 第 9 节：空间检查偏保守（更新按目标体积全额计入）、清单按版本不按实例缓存、无并发锁
  - AC-04 的全命令清单式复核、AC-12 / AC-13 的手工复核未单独执行，目前由测试覆盖
  - 三份 Active note 仍在：`single-instance-missing-jar.md`、`scan-repo-mismatch.md`、`index-field-when-instances-disagree.md`
  - 版本：`0.1.0` 未变（按约定只在发布节点升）
