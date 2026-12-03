# 任务状态

> 只保留**最新一次任务**的快照；每次任务结束时整体重写，不累积历史。
> **任务以「当前任务的改动全部提交」为结束标志**，因此「结束后」描述的是提交之后的状态。
> 历史变更看 `git log`，未解决的问题进 `docs/note/`。

## 任务

- 目标：实现 FR-06 导出压缩包，新增 `export` 命令：给出版本时从仓库导出，省略版本时以当前已检出工作区为源
- 判据：契约与规格落盘；`export` 可仓库/工作区两源导出；默认 `ZIP_STORED`、`--compress` 切 DEFLATE；输出已存在默认拒绝（12）、`--force` 覆盖；导出侧路径字面校验（8）；验收对齐 FR-04
- 方式：先写契约与规格，再按共用逻辑、执行函数、用例、命令层、文档、归档、状态收口的顺序提交
- 分支：`main`（直接提交）
- 时间：2026-12-03

## 开始前

- HEAD：`e5ed0ce`
- 工作区：干净
- 测试：`uv run pytest -q` 全量通过；`pytest -m gate -q` 通过
- 现状：`cfg` / `list` / `checkout` 三条命令可用；FR-06 只有需求条目与 AC-15，契约与实现为空

## 变更说明

| 提交 | 变更 |
|---|---|
| `3666f16` | 定义 export 契约与退出码 12；同步契约清单、错误码表、FR-06 与 AC-26～AC-29 |
| `876ec06` | 记录 export 实现规格（待实现） |
| `72d09db` | 提取清单获取与范围参数解析到 `app.source`，检出与导出共用 |
| `0706e7d` | 提取共用索引提示到 `cli.render.common` |
| `bb7a2d1` | `manifest.Scope` 的裁剪与未匹配查询泛型化，接受工作区记录 |
| `f07c80c` | 新增 `materialize.export_zip`：排序、固定时间戳、`.part` 原子替换、失败清理 |
| `3dcf89e` | 新增 export 用例：仓库源与工作区源、输出判定、路径安全、空间检查、预演 |
| `f0e93a8` | 注册 export 子命令与渲染；端到端测试 14 个、快照 2 份 |
| `18a74da` | 同步 README、AGENTS、architecture、decisions 与 requirement 的说明 |
| `966df7d` | 规格状态改「已实现」并移入 `docs/spec/archive/` |
| `9734492` | 收口任务状态（第一版） |
| `40aa2ed` | 推送前门禁发现 `unmatched` 入参类型过窄，放宽为 `Mapping[str, object]`；mypy 通过 |
| `d532942` | push 门禁的 vulture 把 ZipInfo.compress_type 误报为未使用属性，按名字忽略 |
| 本文件 | 回填门禁修正与「结束后」HEAD |

## 结束后

- HEAD：`d532942`
- 工作区：干净，任务改动全部提交；`uv.lock` 已恢复，未进入版本
- 测试：`uv run pytest -q` → 413 passed；`pytest -m gate -q` → 156 passed
- 核对：
  - `uv run python check/gate.py commit` 通过：lint、格式、语义检查
  - 手工冒烟：合成仓库上 `export 1.20.1` 产出 617 B 的 ZIP，条目排序、固定时间戳、`ZIP_STORED`；`checkout` 后省略版本导出，ZIP 条目集合等于 `state.json` 的 `files`
  - 快照 `export_repo` 与 `export_workspace` 的 ZIP 哈希相同，证明两种源导出字节一致
  - 未改版本号；仓库始终保持只读

## 与规格/计划的偏差

- 提交拆分从 10 个调整为 11 个：STATUS 收口单独成提交，避免「结束后」引用尚未发生的提交；规格第 8 节已同步
- 规格原计划同步 `docs/spec/README.md` 的现行列表，实际该文件只有规则、没有列表，归档时无需改动；规格第 8 节已注明
- 第 7 个提交最初直接持有 `repo.open_jar` 的返回值，端到端测试发现它没有 `infolist`；改为 `ExitStack.enter_context` 后 amend 进同一提交，修正未单独成提交
- `MCASSET_UPDATE_GOLDEN=1` 会把既有 13 份快照重写为 CRLF；已 `git restore`，只有新增两份进入版本
- 推送前门禁的 mypy 发现 `Scope.unmatched` 只接受 `dict[str, object]`，`dict[str, Entry]` / `dict[str, Record]` 因不变性无法传入；补一个 `fix(manifest)` 提交，入参放宽为 `Mapping[str, object]`
- push 门禁的 vulture 把 `ZipInfo.compress_type` 的赋值报成未使用属性（读取发生在 `ZipFile.open` 内部）；门禁按名字忽略该属性，产品代码不变
- `uv run` 每次改写 `uv.lock` 的源，提交前逐次恢复；这是开发环境的镜像配置，不属于本任务改动
