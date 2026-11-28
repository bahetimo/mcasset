# 任务状态

> 只保留**最新一次任务**的快照；每次任务结束时整体重写，不累积历史。
> **任务以「当前任务的改动全部提交」为结束标志**，因此「结束后」描述的是提交之后的状态。
> 历史变更看 `git log`，未解决的问题进 `docs/note/`。

## 任务

- 目标：把 841 行的 `specification.md` 拆成按主题组织的契约目录，建立文档地图；把设计取舍从需求文档移出
- 附带：新增 `docs/spec/README.md`；需求文档收窄并重编号；全仓引用从章节号改为文件路径
- 分支：`main`
- 时间：2026-11-28 20:14 → 20:56

## 开始前

- HEAD：`076b3c5 docs: 记录范围参数的任务状态`
- 工作区：干净，无未提交改动
- 测试：`uv run pytest -q` → 197 passed
- 文档现状：`specification.md` 841 行 / 12 章 / 39 节；全仓 218 处章节号引用

## 变更说明

| 提交 | 变更 |
|---|---|
| `docs: 新增契约目录、决策记录与文档地图` | 新增 `docs/contract/` 9 个契约文件 + 总览、`docs/decisions.md`（D-01..D-12、X-01..X-04）、`docs/README.md`（地图与权威层级）、`docs/spec/README.md`（任务规格写法）；本提交只新增，不删旧文件 |
| `docs: 删除旧规格并改写引用` | 删除 `specification.md`；`requirement.md` 移出两章并重编号、假设与风险加状态列、规格列与追溯矩阵改文件路径；`architecture.md`／`AGENTS.md`／`README.md`／`note/README.md` 改链接；两份任务规格加章节说明；`workspace.py` 的 docstring 去掉编号引用 |
| 本次提交 `docs: 记录文档重构的任务状态` | 重写本文件 |

拆分结果：

```
docs/
  README.md      地图、权威层级、阅读路径、变更影响表
  requirement.md 322 行（原 360），12 章
  decisions.md   35 行
  architecture.md
  contract/      10 个文件，1038 行
  spec/          README.md + list.md + checkout.md
  note/          README.md + Active/
```

契约内部的引用规则：不再出现 `6.3` 一类编号，一律「文件名 + 小节标题」；需求与验收侧用文件路径。

## 结束后

- HEAD：本文件所在提交，短哈希用 `git log -1 --format=%h -- docs/STATUS.md` 取得
- 工作区：干净，任务改动全部提交
- 测试：`uv run pytest -q` → 197 passed（只改了 `workspace.py` 的一句 docstring）
- 核对：
  - 标题覆盖：旧文件 41 个小节全部落在新契约内（4 个包装层标题合并、3 个命令标题改为文件名、1.x 并入契约总览）
  - 示例完整：5 个 JSON 代码块、各命令的输出示例均原样保留
  - 引用清零：`docs/contract/` 内已无章节号互引；除两份任务规格外，全仓无 `specification` 引用
- 遗留：
  - `docs/spec/list.md`、`docs/spec/checkout.md` 正文里的 181 处章节号保留为历史记录，已在文件头加说明；不改写。
  - 本地草稿 `ignore/` 仍引用旧文件名，不进 git，未处理。
  - `docs/README.md` 的「变更影响表」需要随契约文件增减维护，新增契约时同时更新 `contract/README.md` 的清单。
  - 版本：`0.1.0` 未变（按约定只在发布节点升）。
