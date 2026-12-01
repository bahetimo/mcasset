# 文档检查的文件集与引用形式过窄

- 编号：S-05
- 状态：Archived
- 提出：2026-11-30
- 关联：`check/docs.py`、`check/docformat.py`、`check/gate.py`、`check/test_docs.py`、`check/test_docformat.py`、`check/test_gate_status.py`；`AGENTS.md` 的「约束」

## 已知事实

- `DOC_FILES` 只含根目录 README、AGENTS、`docs/architecture.md`、`docs/STATUS.md`；`DOC_TREES` 只含 `docs/contract` 与 `docs/note/Active`。`docs/requirement.md`、`docs/decisions.md`、`docs/README.md` 不在扫描范围。
- `SRC_REF` 只认 `src/mcasset/` 下的 `.py`；符号引用只认「`.py` + 双冒号 + 名字」，且路径解析把所有带斜杠的 `.py` 都拼到 `src/mcasset/` 下——写成 `tests/` 或 `check/` 的路径加双冒号时，会被误判成 `src/mcasset/tests/...`。
- 因此 `tests/`、`check/`、`docs/` 下的 markdown、裸测试名、契约里的章节号都不受检查。本轮修掉的几处正是这样留下的：架构文档的旧检查路径、契约里的 `5.6` / `7.1` / `7.3`、note 里不存在的测试名、`check/test_version.py` 提到的 `mcasset --version`。
- `numbered_references` 只扫 `.py` 的注释与 docstring，正则只认「按/见/参见 + 数字」，不认「遵循 5.6」「即 7.1 的」「（7.3 阶段 0）」这类写法。

## 当前猜想

- 把 `requirement.md`、`decisions.md` 加进扫描集不会产生噪声：它们引用的都是仓库内文件。
- 章节号检查需要限定触发词（见/按/遵循/即），否则会把版本号（`1.20.1`）当成章节号。
- 带 `tests/` 或 `check/` 前缀的符号引用应先按仓库根解析，再退回 `src/mcasset/`；现在只有后者。

## 待验证

- 扩充 `DOC_FILES` 后跑一遍，确认零违规。
- 给路径解析加 `tests/`、`check/`、`docs/` 分支；给每条新规则各补一条元测试（喂违规样本必须报、喂合规样本不许报）。
- 统计 `docs/` 里「裸测试名」的写法，决定是否值得单独一条检查。

## 结论

已解决（2026-12-01）。文档检查从 `check/kit.py` 拆出 `check/docs.py`，扫描集由白名单改排除列表，`docs/` 下全部现行 markdown 与根目录 README、AGENTS 默认受检，实测零噪声。引用校验扩到七类：正文路径（仓库根 → 文档目录 → `src/mcasset/` 回退，裸名全仓库唯一匹配）、`路径::名字` 符号与 tests/check/ 裸测试名、链接 href 与锚点、小节标题、编号标签（定义对引用）、契约内章节号互引负规则、编号章节正规则。格式侧另建 `check/docformat.py`：note/spec 骨架与状态、S 编号注册表、STATUS 五节与提交哈希存在性、契约清单与文档地图双向一致；STATUS 收口核对放 push 门禁（`check/gate.py`）。每条检查都有元测试（`test_docs_self.py` 11 条、`test_docformat_self.py` 13 条、`test_gate_status.py` 4 条）。

遗留：模块树、锚点跳转这类「第四类」检查按约定留到下一轮；清单类只做了契约清单与文档地图两项。
