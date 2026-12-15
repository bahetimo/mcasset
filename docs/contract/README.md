# mcasset 行为契约

> 本目录是 mcasset 的**行为契约**：实现必须与这里的每一条一致，验收以
> [`docs/acceptance.md`](../acceptance.md) 的验收标准为准。
> 本文件是契约的总览与清单——新增或删除契约文件时，必须同步更新下面的清单。

## 契约管什么

| 契约覆盖 | 契约不管 |
|---|---|
| 输入、输出、判定规则、数据格式、错误与消息 | 内部结构、函数划分、执行顺序、并发模型 |

只约束**外部可观察的行为**。任何符合契约的实现都应通过验收，实现方式不受限制。

## 命令与需求

| 文件 | 覆盖需求 | 用途 |
|---|---|---|
| [`commands/cfg.md`](commands/cfg.md) | FR-01、FR-02 | 配置仓库路径，扫描版本，检查实例一致性 |
| [`commands/list.md`](commands/list.md) | FR-03 | 列出可检出的游戏版本 |
| [`commands/checkout.md`](commands/checkout.md) | FR-04、FR-05 | 检出版本资源到当前目录（全量 / 增量） |
| [`commands/export.md`](commands/export.md) | FR-06 | 导出版本资源为压缩包；省略版本时导出当前工作区快照 |
| [`commands/diff.md`](commands/diff.md) | FR-07 | 比较两个版本，或当前工作区与一个版本的资源差异 |
| [`commands/verify.md`](commands/verify.md) | FR-08 | 校验清单引用的内容是否仍存在于仓库 |
| [`commands/status.md`](commands/status.md) | FR-09 | 报告工作区快照的版本、文件数、已修改与缺失文件数 |
| [`commands/clean.md`](commands/clean.md) | FR-10 | 删除快照文件，保留用户改动与自建文件 |
| [`commands/menu.md`](commands/menu.md) | FR-11 | 检查配置、选择工作区、按编号执行子命令 |
| [`progress.md`](progress.md) | FR-12 | 四个耗时命令的默认进度条与 `--progress` 明细 |

## 通用约定

| 项 | 约定 |
|---|---|
| 帮助 | 所有命令支持 `--help` |
| 版本 | 支持 `mcasset --version`：向 stdout 输出 `mcasset <版本>` 并退出 0；版本号与 `pyproject.toml` 的 `version` 一致，由门禁保证 |
| 输出流 | 正常输出走 stdout，错误与警告走 stderr |
| 路径参数 | 支持正反斜杠，内部统一为正斜杠 |
| 编码 | 配置文件、扫描结果、清单、状态文件一律 UTF-8 无 BOM；控制台输出跟随终端编码，不做强制转换；非控制台（管道、重定向）固定 UTF-8。文案只用中文与 ASCII，不依赖扩展字符 |
| 退出码 | 见 [`errors.md`](errors.md) 的「错误码」 |
| 消息格式 | 见 [`errors.md`](errors.md) 的「消息规范」 |
| 退出等待 | 以单文件可执行形式运行、且进程独占控制台（控制台里每个进程都是本程序）时，退出前向 stdout 输出 `按回车退出……` 并等待一行输入；在终端、管道与重定向中运行时不等待，退出码不变 |
| 实时进度 | `checkout` / `export` / `clean` / `verify` 支持默认进度条与 `--progress` 明细，两种进度都写 stderr，stdout 与退出码不变；默认进度条仅在 stderr 是终端时出现，`--progress` 不受终端限制；规则见 [progress.md](progress.md) |
| 输出截断 | 以条目为主体的列表视图（`list` 的版本表、`checkout` 的跳过与候选列表、`export` 的候选与改动/缺失列表、`diff` 的三类差异列表、`verify` 的缺失与体积不符列表、`status` 的已修改与缺失列表、`clean` 的跳过与强制删除列表）超过 20 行时，显示前 20 行并追加 `…（共 N 项，用 --all 显示全部）`。`--all` 只在提供该开关的命令上生效（当前 `list`、`checkout`、`export`、`diff`、`verify`、`status`、`clean`）；带 `--json` 的命令不截断，`--all` 被忽略且不报错。`cfg` 的实例一致性摘要是聚合视图，不截断，也不提供 `--all` |
| 冲突参数 | `--only` 与 `--exclude` 同时给出时，先按 `--only` 取，再按 `--exclude` 剔除 |
| 排序 | 版本列表见 [`resolution.md`](resolution.md) 的「展示排序」；资源路径列表按路径的 Unicode 码位升序。任何「列出」类输出都按对应规则，不随文件系统枚举顺序变化 |
| 参数错误 | 未知参数、缺必需参数、参数取值非法 → 退出码 **1**，消息走 stderr 并带 `错误：` 前缀。**不得**沿用命令行框架的默认退出码 2，因为 2 在本工具中表示「未配置 / 路径无效」，二者混淆会让脚本无法区分 |

## 契约文件清单

| 文件 | 内容 |
|---|---|
| [`concepts.md`](concepts.md) | 契约层术语、模块职责、边界 |
| [`resolution.md`](resolution.md) | 版本号来源、索引回退、输入歧义、实例一致性、展示排序 |
| [`commands/cfg.md`](commands/cfg.md) | `cfg` 的参数、输出、退出码 |
| [`commands/list.md`](commands/list.md) | `list` 的参数、输出、退出码 |
| [`commands/checkout.md`](commands/checkout.md) | `checkout` 的参数、目录判定、输出、退出码 |
| [`commands/export.md`](commands/export.md) | `export` 的参数、两种导出源、产物结构、输出与空间判定、退出码 |
| [`commands/diff.md`](commands/diff.md) | `diff` 的两种比较模式、分类、输出、退出码 |
| [`commands/verify.md`](commands/verify.md) | `verify` 的三种校验对象、校验内容、输出与退出码 |
| [`commands/status.md`](commands/status.md) | `status` 的参数、统计口径、输出与退出码 |
| [`commands/clean.md`](commands/clean.md) | `clean` 的参数、清理口径、删除顺序、输出与退出码 |
| [`commands/menu.md`](commands/menu.md) | `menu` 的入口、启动检查、工作区、编号与参数提示、退出码 |
| [`data-model.md`](data-model.md) | 四个文件（配置 / 扫描 / 清单 / 状态）、schema 兼容、损坏处理、目录布局 |
| [`checkout-model.md`](checkout-model.md) | 范围限定、八类计划、目录状态、写入顺序、清单生成 |
| [`errors.md`](errors.md) | 退出码表与优先级、错误/警告/提示的措辞规范 |
| [`compatibility.md`](compatibility.md) | 平台、长路径、大小写、符号链接、接口预留 |
| [`progress.md`](progress.md) | 实时进度的开关、阶段、格式、失败清理与编码平台规则 |

## 维护规则

- **清单即契约范围**：`docs/contract/` 下的文件都是契约；本文件未列出的文件不属于契约。
- **不引用章节号**：契约内部互引用「文件名 + 小节标题」，不用 `6.3` 这类编号——文件拆开后编号会漂。需求与验收侧的引用用文件路径。
- **改行为先改契约**：行为变化先改这里的对应文件，再改代码；验收标准的变化改 `docs/acceptance.md`。
- **说明性内容不进契约**：为什么这么设计进 [`docs/decisions.md`](../decisions.md)，分层与数据流进 [`docs/architecture.md`](../architecture.md)。
