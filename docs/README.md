# mcasset 文档

mcasset 是一个命令行工具：从本地已安装的 Minecraft 版本中提取资源（纹理、模型、音效、语言文件），检出到工作目录，并支持在同一目录内增量切换版本；全程只读游戏仓库。

本文件是文档地图。**先看这里，再决定读哪几份。**

## 文档地图

| 文件 | 内容 | 性质 |
|---|---|---|
| [`acceptance.md`](acceptance.md) | 非功能判据、**验收标准**、追溯矩阵 | 契约：验收的唯一来源 |
| [`acceptance-ledger.md`](acceptance-ledger.md) | 逐条 AC 的通过记录：结论、证据类型、引用、复核提交、环境 | 记录：验收证据，不是判据 |
| [`contract/`](contract/README.md) | 行为契约：术语、解析规则、数据模型、检出模型、命令规格、错误码、兼容性 | 契约：实现的唯一来源 |
| [`decisions.md`](decisions.md) | 产品边界（NG）、外部约束（C）、已验证的前提（A）、设计决策（D）、被否决方案（X）、待决策（Q）与风险（R） | 说明 |
| [`architecture.md`](architecture.md) | 模块分层、数据流、数据落点 | 说明 |
| [`spec/`](spec/README.md) | 任务级实现规格：现行规格在根目录，已完成的归档在 `spec/archive/`（按当时记录理解） | 过程记录 |
| [`note/`](note/README.md) | 未解决的问题、疑惑、待验证的想法 | 过程记录 |
| [`STATUS.md`](STATUS.md) | 最新一次任务的状态快照 | 临时快照 |

## 权威层级

按下面的顺序判定，冲突时上位覆盖下位：

1. **`acceptance.md` 的「验收标准」** —— 验收的唯一来源。任何"算不算通过"的问题只在这里回答。
2. **`contract/`** —— 行为实现的唯一来源。代码里不出现契约未定义的行为。
3. **`spec/`（`archive/` 除外）** —— 把契约细化到可实现、可测试的程度，并记录当轮的决策。**不替代契约**：涉及契约变化时先回写 `contract/`，再按规格实现。归档的规格是历史记录，不参与判定。
4. **`acceptance-ledger.md`、`architecture.md`、`decisions.md`、`note/`、`STATUS.md`** —— 说明与过程记录，不是契约。台账记的是「跑过没有、怎么跑过的」，它不定义通过判据，也不参与判定谁对。

两个契约冲突时：验收判据以 `acceptance.md` 为准，行为细节以 `contract/` 为准，并把另一侧改到一致——不允许两边都"差不多对"。

## 三条阅读路径

- **想用工具**：根目录 [`README.md`](../README.md) 的快速开始 → `contract/commands/` 里对应命令。
- **想改代码**：[`architecture.md`](architecture.md) 的分层 → 相关契约文件 → [`spec/`](spec/README.md) 里同主题的历史规格。
- **想验收**：[`acceptance.md`](acceptance.md) 的「验收标准」AC 表 → 按 AC 指向的契约文件确认行为 → 执行"方法"列的手工步骤。

## 改什么要同步改哪里

| 改动 | 必须同步 |
|---|---|
| 验收判据 | `acceptance.md` 的「验收标准」+「追溯矩阵」 |
| 命令参数或输出 | `contract/commands/<命令>.md` + `acceptance.md` 里对应的 AC |
| 数据文件格式 | `contract/data-model.md`；不兼容时同步 `schema` 与兼容规则 |
| 退出码或消息 | `contract/errors.md` + 受影响的 AC |
| 检出算法或范围语义 | `contract/checkout-model.md` + AC-06 一类的判据 |
| 设计取舍 | `decisions.md`（编号只增不重排） |
| 分层、数据流、数据落点 | `architecture.md` |
| 依赖方向 | `AGENTS.md` 的「约束」 |

## 维护规则

- **契约范围以清单为准**：`contract/README.md` 列出全部契约文件；新增或删除不同步清单，视为未完成。
- **不引用章节号**：契约之间用「文件名 + 小节标题」互引。拆分后编号会漂，标题不会。
- **编号不复用**：FR / NFR / AC / D / NG / C / G / X / Q / R / A / S 的编号只增不重排，删除的编号留空。
- **任务规格不替代契约**：`spec/` 记录"当时怎么定的"，契约记录"现在必须怎样"。
- **`STATUS.md` 只留最新一次任务**：历史交给 `git log`，产品待决策进 `decisions.md`，开发疑惑进 `note/`。
- **结构树分两级**：`AGENTS.md` 的「目录结构」只列包与关键文件，完整清单在 `architecture.md` 的「目录布局」；两处都只到 `docs/` 顶层，文档内部结构以本文档地图为准。树里的名字一律是 ASCII（目录以 `/` 结尾），说明以中文开头，目录与子项不写在同一行；包内的 `__init__` 文件属于样板，不要求列出。
- **文档检查扫描范围**：`check/docs.py` 扫描仓库根与 `docs/` 下全部现行 markdown 的引用；`check/docformat.py` 校验 note（含归档目录）、现行 spec 的骨架、状态、完成判据与归档位置、归档 spec 的归档说明（归档内容作为历史快照，不校验完成判据，未勾项需在说明中标注）、`STATUS.md` 的骨架与状态、契约清单与本文档地图的一致性；`check/docfacts.py` 校验两份目录树与退出码表是否与代码事实一致。`docs/spec/archive/` 与 `docs/note/Archive|Rejected/` 的内容是历史记录，不参与引用检查。
