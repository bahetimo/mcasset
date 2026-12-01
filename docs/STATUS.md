# 任务状态

> 只保留**最新一次任务**的快照；每次任务结束时整体重写，不累积历史。
> **任务以「当前任务的改动全部提交」为结束标志**，因此「结束后」描述的是提交之后的状态。
> 历史变更看 `git log`，未解决的问题进 `docs/note/`。

## 任务

- 目标：把 `docs/note/doc-check-coverage.md` 记录的检查覆盖缺口落地为文档检查与规范，并扩展到整个文档体系——引用校验增强、note/spec/STATUS 格式校验、S 编号与状态、引用写法规范、命令契约小节升格
- 判据：doc-check-coverage 闭环归档；新增检查对真实仓库零违规且每条都有元测试；STATUS 收口通过 push 门禁
- 方式：先规范后检查——note 编号/状态、引用写法、契约小节三类规范先落地，再拆检查脚本、改扫描集、扩引用校验、加格式校验与收口核对，最后归档收口；不改产品代码、不改版本号
- 分支：`feat/doc-checks`
- 时间：2026-11-30 → 2026-12-01

## 开始前

- HEAD：`1847950`
- 工作区：干净
- 测试：`uv run pytest -q` → 322 passed；`pytest -m gate -q` → 107 passed
- 现状：文档检查只扫 5 份文件，引用只认 `src/mcasset/` 路径与符号；`tests/`、`check/`、`docs/` 下的 markdown、裸测试名、契约章节号不受检；note 无编号与状态约定；三份命令契约用加粗小节充当标题；STATUS 无收口核对

## 变更说明

| 提交 | 变更 |
|---|---|
| `0293853` | note 引入 S 编号与状态取值：三状态与目录映射、S 编号注册表，9 条存量 note 补编号 |
| `a6811f5` | AGENTS 增「引用写法」一条；structural-check-gaps 改引 AGENTS「约束」并概括关联五条 |
| `8a375c5` | cfg/list/checkout 三份命令契约的加粗小节升格为 `##` 标题 |
| `d6d1694` | 文档检查从 `kit.py` 拆出 `docs.py`，判据不变；元测试移入 `test_docs_self.py` |
| `09442c5` | 扫描集改排除列表，纳入全部现行文档；`docs/README` 写明扫描范围维护规则 |
| `6f56579` | 引用校验扩到七类：路径回退解析、符号与测试名、href/锚点、小节标题、编号标签、契约章节号负规则、编号章节正规则；扫描改剪枝遍历 |
| `4b60e10` | 新建 `docformat.py`：note/spec 骨架与状态、S 注册表、STATUS 五节与哈希存在性、契约清单与文档地图双向一致 |
| `b8cfce0` | push 门禁核对 STATUS 收口状态：占位、哈希不存在、哈希过期都挡 |
| `fdd2455` | 收口判据修正：amend 回填下结束后 HEAD 是最后触碰提交的父，严格相等永远不成立 |
| `d076e0e` | doc-check-coverage 填结论并移入 `Archive/2026-12-01-doc-check-coverage.md` |
| `0966bf9` | 收口核对改为两步提交流程：amend 会丢弃占位提交，回填值失去父提交身份 |
| 本文件 | 收口任务状态 |

## 结束后

- HEAD：`af8fa0c`（本文件所在提交的前一提交）
- 工作区：干净，任务改动全部提交（未推送）
- 测试：`uv run pytest -q` → 346 passed；`pytest -m gate -q` → 131 passed
- 核对：
  - doc-check-coverage 已归档，S-05 状态 Archived，结论写明落地内容与遗留
  - `check/docs.py` 七类引用检查、`check/docformat.py` 九类格式检查对真实仓库零违规
  - 元测试逐条覆盖：`test_docs_self.py` 11 条、`test_docformat_self.py` 13 条、`test_gate_status.py` 4 条
  - note 全部条目编号 S-01～S-09 登记一致；Active/ 8 条、Archive/ 1 条
  - cfg/list/checkout 契约引用均按小节标题解析，无误判
  - push 门禁的 STATUS 收口核对就位，占位说明会被挡下
  - 未改产品代码、未改版本号

## 与规格/计划的偏差

- 检查范围按拍板先做前三类（指向存在、清单一致、骨架）：模块树等第四类检查留待下一轮，已在归档 note 的结论注明
- STATUS 收口核对放 push 门禁而非 commit 门禁：收口前 push 会被挡下（已确认接受）
- AGENTS 的「结构约束」不升格为 `##` 标题，改由 structural-check-gaps 引用「约束」小节并加方括号概括
- 收口用两步提交而非 amend：先提交占位 STATUS，再提交一个只回填哈希的提交——提交哈希在写入文件前无法预知，且 amend 会丢弃占位提交、使回填值失去父提交身份。判据允许「结束后 HEAD = 最后触碰提交或其父」，祖父再往前仍视为未收口
- 扩大扫描集实测零噪声，requirement/decisions 等五份文档无需任何修正
