# 文档检查的文件集与引用形式过窄

- 编号：S-05
- 状态：Active
- 提出：2026-11-30
- 关联：`check/kit.py`、`check/test_docs.py`、`check/test_comments.py`；`AGENTS.md` 的「文档记录规范」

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

（未解决；本轮只修文档，没动检查脚本）
