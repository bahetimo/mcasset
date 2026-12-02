# 任务状态

> 只保留**最新一次任务**的快照；每次任务结束时整体重写，不累积历史。
> **任务以「当前任务的改动全部提交」为结束标志**，因此「结束后」描述的是提交之后的状态。
> 历史变更看 `git log`，未解决的问题进 `docs/note/`。

## 任务

- 目标：落地第四类文档检查——校验文档对代码事实的断言（两份目录树 ↔ 真实文件、退出码表 ↔ `errors.py` 常量），并先按拍板消除 `AGENTS.md` 与 `docs/architecture.md` 在目录树、依赖方向上的重复
- 判据：两处目录树与退出码表对真实仓库零违规；每条规则都有构造样本证明会报错；结构文档分权后同类内容只有一处；push 门禁通过
- 方式：先分权（AGENTS 留摘要与依赖方向，architecture 留完整树），再把树格式统一成可解析（名字 ASCII、说明中文开头、目录不与子项同行），最后写 `check/docfacts.py` 与元测试并收口；不改产品代码、不改版本号
- 分支：`feat/doc-facts`
- 时间：2026-12-01 → 2026-12-02

## 开始前

- HEAD：`30caea8`
- 工作区：干净
- 测试：`uv run pytest -q` → 346 passed；`pytest -m gate -q` → 131 passed
- 现状：`AGENTS.md` 与 `architecture.md` 各维护一棵约 45 行的目录树，依赖方向两边都写且不等价（基础层不导入上层只在 architecture）；退出码表 12 行只靠评审对齐 `errors.py`；文档抄代码事实，重构后无人发现

## 变更说明

| 提交 | 变更 |
|---|---|
| `7390184` | 结构文档分权：AGENTS 树缩为摘要（五个包 + `materialize.py` + `tests/` `check/` `docs/` 各一行）并指向 architecture；architecture 树保留完整清单，依赖方向四条删除改为指针；AGENTS「约束」补「基础层不导入任何上层」；`docs/README` 的地图与维护规则同步 |
| `219c95c` | architecture 树的九处说明改为中文开头（`python -m mcasset`、`repo-scan.json`、`--only` 之类无法与名字区分）；`docs/README` 写明「名字 ASCII、说明中文开头、目录不与子项同行」 |
| `ff2c53b` | 新增 `check/docfacts.py`：解析两棵树（缩进还原路径、通配展开）与退出码表，列出的须存在、完整树须覆盖、码值集合双向一致；`test_docfacts.py` 对真实仓库零违规，`test_docfacts_self.py` 九条元测试逐规则验证；architecture 树补 `docfacts.py` 一行，检查说明同步 |
| 本文件 | 收口任务状态 |

## 结束后

- HEAD：`93634ce`
- 工作区：干净，任务改动全部提交（未推送）
- 测试：`uv run pytest -q` → 356 passed；`pytest -m gate -q` → 141 passed
- 核对：
  - 两棵树都被解析：AGENTS 摘要含五个包、`materialize.py` 与三个顶层目录；architecture 完整树覆盖 `src/mcasset` 的 37 个模块（`__init__` 文件除外）、`check/` 顶层 17 个与 `tests/` 顶层 13 个
  - 退出码表 0–11 与 `errors.py` 的 12 个 `EXIT_*` 常量一致
  - 元测试 `test_docfacts_self.py` 九条：列出不存在的文件、完整树漏模块、摘要树漏包、通配零命中、目录与文件同行、ASCII 说明、表有码无常量、常量无表行、合规样本不误报
  - 依赖方向只在 `AGENTS.md` 的「约束」成文，architecture 只留一句指针
  - `docs/` 在两棵树里都只到 `README.md`，文档内部结构以 `docs/README` 地图为唯一出处
  - 未改产品代码、未改版本号

## 与规格/计划的偏差

- 完整树的完整性不要求列出包内的 `__init__` 文件：五个空包只为样板加五行没有信息量；列出来的仍检查存在
- 树说明必须中文开头是检查逼出来的格式约定：解析器遇到 ASCII 说明一律报「无法解析」——名字后面再跟一个英文单词就算这种情形，宁可报错不猜，因此顺手把九处说明改写
- 依赖方向从 architecture 删除、只在 AGENTS 成文（拍板），检查器不校验这段散文，仍靠评审
- 第四类只落了目录树与退出码两项；`architecture.md` 的模块行数、AGENTS 的依赖方向长句都没有建模成检查
- STATUS 收口仍用两步提交：先提交占位版本，再提交一个只回填哈希的提交——写入文件时提交哈希尚不可知，`amend` 会丢弃占位提交
