# 验收补测：verify 与引导菜单 实现规格（FR-08、FR-11）

- 轮次：2026-12-13
- 状态：已实现
- 上位契约：`docs/contract/commands/verify.md` 的「判定顺序」「校验内容」「输出」「只读保证」「退出码」；`docs/contract/commands/menu.md` 的「启动检查」「工作区」「参数校验与重试」「危险操作确认」「输出与退出码」「非交互与管道」；`docs/acceptance.md` 的「验收标准」AC-34–AC-36、AC-45–AC-50
- 定位：把台账里剩下 9 条 `auto` 条目的验收方法落成可执行用例，并回填台账。不改产品行为，不新增判据；算不算通过仍只看 `docs/acceptance.md`，行为细节仍只看 `docs/contract/`。
- 归档说明：2026-12-13 起本文件归入 `archive/`，正文按写作时点理解；现行契约见 `docs/contract/commands/verify.md` 与 `docs/contract/commands/menu.md`。未勾项：`gate.py push` 校验与 STATUS 收口在本规格归档之后完成。

## 1. 范围

**做**

- 新增 verify 验收用例文件（`tests/acceptance/` 下）：AC-34 一条、AC-35 五条、AC-36 四条。
- 新增引导菜单验收用例文件（`tests/acceptance/` 下）：AC-45～AC-50 共十二条。
- 台账九行（AC-34、35、36、45～50）从「未验证」改为「通过」，填引用与复核提交。
- 归档 S-13，结论回答 note 里的三个待验证点；归档本规格。

**不做**

- 不改 `src/`：探针已证明现有实现覆盖判据。
- 不碰 real 的 AC-42、AC-51；完成后 `gate.py release` 仍会因这两条被挡。
- 不新增或修改 AC、FR 与契约条文。
- 不跑 `gate.py release`；本轮只要求 `gate.py commit` 与 `gate.py push` 绿。
- 不把 AC 编号写入用例名、docstring 或断言消息；映射只留在台账。

## 2. 数据来源与分层

| 层 | 载体 | 本轮的用法 |
|---|---|---|
| 判据 | `docs/acceptance.md` 的「验收标准」 | 只读；按 AC 的方法与通过判据写断言 |
| 行为 | `docs/contract/commands/verify.md`、`menu.md` | 只读；断言的消息与退出码以契约为准 |
| 合成仓库 | `tests/helpers/repo_factory.py`、`tests/helpers/acceptance_repo.py` | 复用固定两版本仓库、`build_many(21)` 与 `OBJECTS_V1` / `JAR_V1` |
| 调用 | `tests/helpers/acceptance_cli.py` | 进程内调 `cli.main`，把 `SystemExit` 收成退出码 |
| 全局状态 | `MCASSET_HOME` | 依赖验收用例包内自动生效的 conftest 夹具，每个用例一份临时目录 |
| 工作区 | 验收用例包的 `ws` 夹具 | verify 批直接复用；菜单批自建目录并控制启动目录 |
| 记录 | `docs/acceptance-ledger.md` | 九行改为通过 |

## 3. 本轮决策

1. **先 verify、后菜单**。verify 批无交互，失败点只在「破坏造得对不对」；菜单批要先立输入驱动。两批分开提交，排查时能分清是行为错还是驱动错。
2. **AC-35 拆成五条独立用例**。判据是一条退出码序列（10 → 11 → 8 → 13 → 0），每次前提不同；一条用例里连做五步会让「哪一步红了」难定位。五条各自新建仓库与 home，不共享清单缓存，直接消除 note 里「五步之间怎么清场」的疑问。
3. **AC-36 拆成四条**。三条一致性警告各自从干净仓库出发，避免前一步改过的版本 json 或索引影响后一步；截断单独一条，用 `build_many(21)` 造 21 条缺失。
4. **jar mtime 漂移用 `os.utime` 改 jar 本体**，不在清单 JSON 里改 `jar_mtime_ns`。判据描述的是「清单记录的 jar mtime 变了」，真实场景是仓库侧 jar 被重新打包；改清单文件反而在伪造缓存。偏移取 +5 秒，超过失效判定使用的 2 秒容差。
5. **AC-50 的「标准输入为管道」用 `StringIO` 模拟**，不启子进程。测的是 `isatty()` 为假的分支；`StringIO` 的 `isatty()` 本来就是 `False`，与真管道走同一分支，且与现有用例风格一致。
6. **AC-45 用 `StringIO` 子类把 `isatty()` 覆写为 `True`** 模拟终端。菜单只读 `sys.stdin.isatty()`，这个替身足以覆盖「无参数进菜单」的分支；不伪造终端设备。
7. **AC-47 只做非独立可执行文件的一半**。`python -m` 与 wheel 入口不触发安装目录提示，在测试进程里就是 `sys.frozen` 不存在、程序目录为 `None`；独立可执行文件命中安装目录的部分留给 real 的 AC-51。
8. **菜单用例按 AC 重写断言，不复用既有用例的函数**。可以沿用 `tests/test_cli_menu.py` 的输入驱动方式，但断言按 AC 的方法组织；台账只引用新用例。
9. **用例名只描述行为**，不写 AC 编号；每个 AC 的映射留在台账。一个 AC 有多条用例时，台账引用列用逗号分隔多个 node id。
10. **字符串断言用契约里的关键句，不比对完整输出**。菜单会重复渲染表头，完整快照会把无关的排版变化也变成红灯；只断言契约规定的消息、计数与退出码。

## 4. 行为规格

### 4.1 公共约定

- verify 批用 `tests/acceptance/conftest.py` 的 `repo`、`ws`、`home`；菜单批用 `tmp_path` 自建启动目录与第二工作区，并通过 `monkeypatch.chdir` 固定启动目录。
- 调用统一走 `helpers.acceptance_cli.run(capsys, *argv)`（verify 批）或 `cli.main(["menu"])` / `cli.main([])`（菜单批）；菜单批在调用前用 `monkeypatch.setattr("sys.stdin", ...)` 装入脚本。
- 只读断言用「路径 → (体积, mtime_ns, 字节)」的快照函数；比较前先快照、比较后整表相等。
- 菜单批使用一个本地终端替身：

```python
class _Terminal(io.StringIO):
    def isatty(self) -> bool:
        return True
```

- 菜单脚本按「每次提示一行」书写；`input()` 会去掉行尾换行。

### 4.2 引用校验批

#### AC-34 三类破坏与只读

步骤：

1. `cfg` 合成仓库，`checkout 1.20.1`。
2. 删除 `stone.png` 对应的 object；把 `dirt.png` 对应 object 截断为 1 字节；重写 `Vanilla.jar`，保留 `pack.mcmeta`、去掉 `assets/minecraft/sounds.json`。
3. 快照仓库、`MCASSET_HOME` 与 `ws/.mcasset/state.json`。
4. `verify 1.20.1`。

断言：

- 退出码 13。
- 标题为 `校验清单：1.20.1（索引 5，来源 Vanilla，6 条）`。
- `缺失 2 条：`，列表含 `assets/minecraft/sounds.json` 与 `assets/minecraft/textures/block/stone.png`。
- `体积不符 1 条：`，列表含 `assets/minecraft/textures/block/dirt.png`。
- stderr 含「清单可能已过期」（重写 jar 改变了体积）。
- 仓库、全局目录与状态文件的快照与步骤 3 完全一致。

随后：

5. 删除 `MCASSET_HOME/manifests/1.20.1.json`，再快照一次。
6. 再执行 `verify 1.20.1`。

断言：退出码 1；stderr 含「没有清单缓存」；缓存文件仍不存在；仓库、全局目录与状态文件的快照不变。

#### AC-35 `--total` 的五种状态

公共基线：`cfg`、`checkout 1.20.1`、`checkout 1.21.8`，删除 1.20.1 索引里 `stone` 的 object。此时 1.20.1「有问题」、1.21.8「引用完好」。

| 用例 | 前提 | 退出码 | 汇总 |
|---|---|---|---|
| `test_verify_total_schema_too_new_is_unreadable` | 在清单目录写 `future.json` = `{"schema": 99}` | 10 | 3 份，1 完好 / 1 有问题 / 1 无法读取 |
| `test_verify_total_corrupt_cache_is_unreadable` | 写 `broken.json` = `{}` | 11 | 同上 |
| `test_verify_total_unopenable_jar_is_unreadable` | 把 `Vanilla.jar` 写成非 zip 字节 | 8 | 2 份，1 完好 / 0 有问题 / 1 无法读取 |
| `test_verify_total_mixed_refs_reports_both` | 只保留两份正常缓存 | 13 | 2 份，1 完好 / 1 有问题 / 0 无法读取 |
| `test_verify_total_without_cache_exits_zero` | 删除清单目录下全部 `.json` | 0 | 只输出 `没有清单缓存。` |

每条用例的附加断言：

- 10 / 11 / 8 三种情况：stdout 逐份出现结论；无法读取的行以 `<标签>：无法读取：` 开头；其余清单的结论仍在；stderr 含 `错误：1 份清单无法读取。`。
- 8 的情况：`1.20.1：无法读取：版本 jar 无法打开`，`1.21.8：引用完好`。
- 13 的情况：`1.20.1：缺失 1 条`，`1.21.8：引用完好`。
- 0 的情况：stdout 恰为 `没有清单缓存。\n`，stderr 为空。

#### AC-36 警告与截断

| 用例 | 操作 | 断言 |
|---|---|---|
| `test_verify_jar_mtime_drift_is_warning_only` | `cfg`、`checkout 1.20.1`；用 `os.utime` 把 jar 的 mtime 推后 5 秒 | 退出 0；stdout 含「引用完好」；stderr 含「mtime 已变化」 |
| `test_verify_index_drift_is_warning_only` | 把 `Vanilla.json` 的 `assetIndex.id` 改成 `26` | 退出 0；stderr 含「索引与清单不一致（清单 5，当前 26）」 |
| `test_verify_missing_index_is_warning_only` | 删除 `assets/indexes/5.json` | 退出 0；stderr 含「无法解析当前索引」 |
| `test_verify_truncates_missing_lists_by_default` | `build_many(21)`、`cfg`、`checkout 1.20.1`，删除全部 21 个 object | 默认：退出 13，`缺失 21 条：`，路径行恰 20 行，另有截断提示；`--all`：退出 13，路径行 21 行，无截断提示 |

路径行按「两个空格 + `assets/minecraft/`」计数；截断提示断言含 `共 21 项` 与 `--all`。

### 4.3 引导菜单批

#### 驱动

- `_menu(script)`：把 `sys.stdin` 换成 `_Terminal(script)`，返回 `cli.main(["menu"])`。
- 无参数入口用 `cli.main([])`；管道用 `io.StringIO(script)`。
- 每轮调用前用 `capsys.readouterr()` 清掉准备阶段的输出。

#### AC-45 首跑

准备：不写 `MCASSET_HOME` 下任何文件；启动目录为 `work`。

脚本：仓库路径、空行（接受默认工作区）、`0`。

断言：

- 退出 0；标准输入被识别为终端（进入菜单，输出含「mcasset 引导菜单」）。
- `config.json` 与 `repo-scan.json` 生成。
- stdout 含「配置已保存」「扫描完成」。
- 工作区提示含「回车使用启动目录」与启动目录的显示路径。

#### AC-46 工作区切换与恢复

准备：`cfg`；在 A 目录 `checkout 1.20.1`；B 目录为空；启动目录为 A。

脚本（每次提示一行）：

| 提示 | 输入 |
|---|---|
| 启动工作区 | 空（接受 A） |
| 选择命令 | `3` |
| 版本 / 实例 / `--only` / `--exclude` / 附加选项 | `1.21.8` / `Modern` / 空 / 空 / `--dry-run` |
| 选择命令 | `e` |
| 工作区 | B 的绝对路径 |
| 选择命令 | `3` |
| 版本 / 实例 / `--only` / `--exclude` / 附加选项 | `1.21.8` / `Modern` / 空 / 空 / `--dry-run` |
| 选择命令 | `e` |
| 工作区 | `q`（取消） |
| 选择命令 | `0` |

断言：

- A 的 dry-run 输出含「当前版本：1.20.1 → 1.21.8」（A 有快照）；B 的 dry-run 输出含「已检出」（B 无快照）；两次都含「预演，未写入任何文件」。
- 取消后表头里的工作区仍是 B。
- A 的文件集合与快照不变；B 仍为空目录。
- 退出后 `Path.cwd()` 回到 A。

#### AC-47 风险目录

三条用例分别覆盖「工作区 = 仓库」「工作区在仓库内」「工作区包含仓库」。每条脚本：

1. 启动工作区输入风险路径；
2. `仍要使用？(y/N)：` 输入空行（默认否）；
3. 再次输入同一风险路径，确认提示输入 `y`；
4. 选择命令输入 `0`。

断言：风险说明出现（「工作区与仓库是同一目录」「工作区位于仓库内」「工作区包含仓库」三选一）、`仍要使用？(y/N)：` 出现两次、确认前的表头不是风险目录、确认后的表头是风险目录、退出后 cwd 回到启动目录。

第四条 `test_menu_does_not_warn_about_program_dir`：在安全目录进菜单后直接 `0`；断言 stdout 不含「工作区位于 mcasset 所在目录」。测试进程没有 `sys.frozen`，等同于 `python -m` / wheel 入口。

#### AC-48 字段就地校验

准备：`cfg`；启动目录为空的 `work`；快照全局目录。

脚本（每次提示一行）：

| 提示 | 输入 | 预期 |
|---|---|---|
| 启动工作区 | 空 | 进入 `work` |
| 选择命令 | `3` | checkout |
| 版本 | `9.9.9` | 报未找到并重问 |
| 版本 | `1.20.1` | 通过 |
| 实例 | `Nope` | 报实例不存在并重问 |
| 实例 | `Vanilla` | 通过 |
| `--only` | `textures，lang` | 报全角逗号并重问 |
| `--only` | 空 | 跳过 |
| `--exclude` | 空 | 跳过 |
| 附加选项 | `q` | 放弃 checkout |
| 选择命令 | `1` | cfg |
| 仓库路径 | 不存在的目录 | 报目录不存在并重问 |
| 仓库路径 | `q` | 放弃 cfg |
| 选择命令 | `0` | 退出 |

断言：四类错误消息都出现；四个字段的提示各出现两次；退出 0；全局目录快照不变；`work` 仍为空（没有资产、没有 `.mcasset/`）；stdout 没有第二次「配置已保存」，也没有「已检出」。

#### AC-49 失败后重试

第一条 `test_menu_retry_reuses_inputs_and_succeeds_with_adopt`：

准备：`cfg`；`work` 内放 `notes.txt`（非空、无快照）。

脚本：启动工作区空行；`3`；版本 `1.20.1`；实例 `Vanilla`；两个范围空行；附加选项空行 → checkout 退出 7；重试提示空行（默认重试）；版本空行（沿用）、实例空行（沿用）、两个范围空行；附加选项 `--adopt`；危险确认 `y`；菜单 `0`。

断言：退出 0；stdout 含「参数可调整后重试？(Y/n)：」「回车沿用 1.20.1」「回车沿用 Vanilla」「将执行：mcasset checkout 1.20.1 --instance Vanilla --adopt」「确认执行？(y/N)：」；`notes.txt` 原样保留；目标资源已写入 `work`。

第二条 `test_menu_declining_retry_keeps_failure_code`：

同样的准备与第一轮输入；重试提示输入 `n`；菜单 `0`。

断言：退出 7；`work` 里没有 `assets/`，`notes.txt` 不变。

#### AC-50 非交互与退出码

- `test_no_args_with_piped_stdin_prints_help`：`sys.stdin = io.StringIO("")`，`cli.main([])` → 0；stdout 含 `usage:` 与 `menu`；不含「mcasset 引导菜单」。
- `test_menu_pipe_reads_to_end_and_keeps_last_code`：准备 `cfg`，启动目录为空 `work`。脚本：空行；`2` + 附加选项空行；`7` + 附加选项空行 → status 退出 1；重试提示 `n`；`8` + 附加选项空行 + 危险确认 `n`；输入结束。断言：退出 1（最后一次执行的是 status，clean 被取消不更新）；stdout 含 list 的表头与「将执行：mcasset clean」；stderr 含「当前目录不是已检出的工作区」；`work` 仍为空。
- `test_menu_help_does_not_enter_menu`：`run(capsys, "menu", "--help")` → 0；stdout 含 `usage: mcasset menu`；不含「mcasset 引导菜单」。

## 5. 需要回写的权威文档

| 文档 | 回写内容 |
|---|---|
| `docs/acceptance-ledger.md` | AC-34、35、36、45～50 九行：结论改「通过」，填 node id 引用与用例提交，环境列沿用「Windows 11 / Python 3.10 / 2026-12-13」 |
| `docs/note/Active/acceptance-remaining-batches.md` | 按 note 维护规则移入 `docs/note/Archive/2026-12-13-acceptance-remaining-batches.md`，状态改 `Archived`，结论写清 verify 批、菜单批与三个待验证点的答案 |
| `docs/spec/acceptance-verify-menu.md` | 实现完成后状态改「已实现」、勾完完成判据，移入 `docs/spec/archive/`，加归档说明 |
| `docs/STATUS.md` | 任务收口时按五节整体重写 |

不改 `docs/contract/` 与 `docs/acceptance.md`：本轮没有行为变化，也没有判据变化。若用例与契约冲突，先停下来，按「改行为先改文档」回写契约或判据，再决定是实现修复还是用例修正。

## 6. 实现落点

| 文件 | 内容 |
|---|---|
| `tests/acceptance/` 下的 verify 验收文件 | AC-34 一条、AC-35 五条、AC-36 四条；复用 `repo` / `ws` / `home` 与 `helpers.acceptance_cli` |
| `tests/acceptance/` 下的菜单验收文件 | AC-45～AC-50 十二条；本地 `_Terminal` 替身与 `_menu` 驱动；自建启动目录与第二工作区 |
| `docs/acceptance-ledger.md` | 只改九行，行序不变 |
| `docs/note/Archive/2026-12-13-acceptance-remaining-batches.md` | 移动后补归档日期与结论 |

不新增 `tests/helpers/` 共享件：终端替身只被菜单批使用，放在该测试文件里比提升成共享件更局部。

## 7. 测试清单

| 编号 | 用例（不含 AC 编号） | 证明什么 |
|---|---|---|
| T1 | `test_verify_reports_three_kinds_of_damage_and_stays_read_only` | 删除 object、截断 object、删除 jar 条目都被分类报告；两次校验只读；无缓存时退出 1 且不重建 |
| T2 | `test_verify_total_schema_too_new_is_unreadable` | schema 过新的清单记无法读取，其余清单继续，退出 10 |
| T3 | `test_verify_total_corrupt_cache_is_unreadable` | 损坏清单记无法读取，退出 11 |
| T4 | `test_verify_total_unopenable_jar_is_unreadable` | 无法打开的 jar 记无法读取并继续，退出 8 |
| T5 | `test_verify_total_mixed_refs_reports_both` | 一份缺失、一份完好时逐份结论与汇总计数正确，退出 13 |
| T6 | `test_verify_total_without_cache_exits_zero` | 空缓存只输出固定一句并退出 0 |
| T7 | `test_verify_jar_mtime_drift_is_warning_only` | jar mtime 漂移只警告，不改变退出码 |
| T8 | `test_verify_index_drift_is_warning_only` | 版本 json 的索引漂移只警告 |
| T9 | `test_verify_missing_index_is_warning_only` | 索引文件缺失只警告 |
| T10 | `test_verify_truncates_missing_lists_by_default` | 默认 20 行截断，`--all` 显示全部 21 行 |
| T11 | `test_menu_first_run_configures_and_accepts_launch_dir` | 终端入口、首跑 cfg、全局文件生成、默认工作区是启动目录 |
| T12 | `test_menu_e_switches_workspace_and_restores_launch_dir` | `e` 切换后命令落在新目录，取消保留，退出恢复启动目录 |
| T13 | `test_menu_refuses_workspace_equal_to_repo` | 工作区等于仓库的风险提示与默认拒绝 |
| T14 | `test_menu_refuses_workspace_inside_repo` | 工作区在仓库内同上 |
| T15 | `test_menu_refuses_workspace_containing_repo` | 工作区包含仓库同上 |
| T16 | `test_menu_does_not_warn_about_program_dir` | 非独立可执行文件入口不触发安装目录提示 |
| T17 | `test_menu_validates_fields_in_place_without_running_commands` | 四类字段错误就地重问，期间不执行命令、不写文件 |
| T18 | `test_menu_retry_reuses_inputs_and_succeeds_with_adopt` | 7 后重试沿用输入，补 `--adopt` 并确认后成功，最终退出 0 |
| T19 | `test_menu_declining_retry_keeps_failure_code` | 拒绝重试回菜单，退出码保留 7 |
| T20 | `test_no_args_with_piped_stdin_prints_help` | 无参数 + 非终端输出帮助并退出 0 |
| T21 | `test_menu_pipe_reads_to_end_and_keeps_last_code` | `menu` 可读管道，输入结束正常退出，退出码取最后一次执行 |
| T22 | `test_menu_help_does_not_enter_menu` | `menu --help` 不进入菜单，退出 0 |

## 8. 提交拆分

1. `docs(spec)`：本规格。先于实现进入历史，后续提交对照它。
2. `test(acceptance)`：verify 批十个用例。
3. `test(acceptance)`：菜单批十二个用例。
4. `docs`：台账九行转通过 + 归档 S-13。
5. `docs`：本规格标「已实现」、勾完完成判据、移入 `docs/spec/archive/` 并加归档说明。
6. `docs`：重写 `STATUS.md` 收口；「结束后」指向第 5 笔提交。

## 9. 非目标与遗留

- AC-42、AC-51 仍是 real「未验证」；`gate.py release` 会因此继续被挡，属预期。
- 不验证独立可执行文件的安装目录提示，也不模拟 `sys.frozen`；那是 AC-51 的判据。
- 不测真正的操作系统管道：AC-50 只覆盖 `isatty()` 为假的分支；真管道的编码与缓冲由现有流处理与发布冒烟覆盖。
- 不清理既有 `tests/test_cli_verify.py` 与 `tests/test_cli_menu.py` 的重叠用例：它们覆盖实现细节，验收用例覆盖 AC 方法，职责不同。

## 10. 完成判据

- [x] 本规格先提交，后续实现按第 8 节的顺序拆分。
- [x] verify 批十个用例与菜单批十二个用例在本机（Windows 11 / Python 3.10）全部通过。
- [x] 台账 AC-34、35、36、45～50 九行结论为「通过」，引用可被 `pytest --collect-only` 收集，复核提交是真实用例提交。
- [x] S-13 已移入 `docs/note/Archive/2026-12-13-acceptance-remaining-batches.md`，结论写完三个待验证点的答案。
- [x] 本规格状态改「已实现」并移入 `docs/spec/archive/`，归档说明写明日期、按写作时点理解、现行契约位置与未勾项（无则写「无未勾项」）。
- [ ] `gate.py commit` 与 `gate.py push` 通过；`STATUS.md` 五节齐全并收口。
- [x] `src/` 没有任何改动。
