# 任务状态

> 只保留**最新一次任务**的快照；每次任务结束时整体重写，不累积历史。
> **任务以「当前任务的改动全部提交」为结束标志**，因此「结束后」描述的是提交之后的状态。
> 历史变更看 `git log`，产品待决策进 `docs/decisions.md`，开发疑惑进 `docs/note/`。

## 任务

- 目标：落地 S-10 的 P5（发布 workflow）并把 P6（安装说明）一并带出——`release.yml` 由 tag 触发、复用 `exe.yml` 取独立可执行、生成 `SHA256SUMS`、draft 回查后转正；README 增「安装」小节，Release 正文给完整说明
- 判据：规格 `docs/spec/release-workflow.md` 的「完成判据」；commit / push 门禁通过
- 方式：先冻结规格与两条未定项，再落校验和模块、门禁复核、发布流程与安装说明；端到端判据留给首次推 tag
- 分支：`main`
- 时间：2026-12-12

## 开始前

- HEAD：`8e20fed`（`main`），比 `origin/main` 领先 30 个提交
- 工作区：干净；`dist/` 里留着上一轮的 wheel、sdist 与 exe
- 现状：`check/gate.py` 有 commit / push / ci / release / package / commit-msg 六个阶段，`release` 已能构建并判定产物但只由人本地手跑；仓库无 tag，`ci.yml` 只在 push 到 main 与 PR 时触发；`README.md` 只有「开发环境」，没有安装说明
- 实况：仓库是 private，Release 附件匿名不可下载；`exe.yml` 从未在远端跑过
- 测试：以 `main` 的 740 passed / 6 skipped、291 条 gate 用例为基线

## 变更说明

| 提交 | 变更 |
|---|---|
| `611faa7` | 新增 `docs/spec/release-workflow.md`（十二步编排、清单格式、附件集合、draft 语义），以及 S-11（构建来源证明的引入时机）与 S-12（tag 合规检查能否前置）；注册表补两行 |
| `c00c007` | 新增 `check/sums.py` 与 15 条元测试：每个模式恰好命中一个普通文件，清单为 `<摘要><两空格><文件名>`、UTF-8 无 BOM、LF，写文件自己完成不走 shell 重定向；architecture 的 `check/` 树同步 |
| `7baca59` | 发布门禁在构建后再复核一次工作树；实测 `uv build` 不改工作树，结论写进 S-10 的已知事实，对应待验证条目删除 |
| `6f87b89` | 新增 `release.yml` 与 `release-notes.md`：tag 触发、`workflow_call` 取 exe、draft 回查后转正；D-44 至 D-47、Q-03；AGENTS 命令表与版本管理同步 |
| `7043fb7` | README 的「快速开始」首位加「安装」小节，「开发环境」之后加「发布」小节 |
| 本文件 | 只改 STATUS：五节整体重写，「结束后」填本次任务的终点提交 |

## 结束后

- HEAD：`7043fb7`（本文件提交的父提交）
- 工作区：干净，任务改动全部提交；`dist/` 是构建产物与演练用的 `SHA256SUMS`，不进 git；本地演练用的 `v0.1.0` tag 已删除，尚未推送任何 tag
- 测试：`pytest -q` → 740 passed, 6 skipped；`pytest -m gate -q` → 291 passed, 1 skipped
- 核对：
  - `check/gate.py commit` 每笔提交前通过：lint、格式、语义检查
  - `check/gate.py release` 在本地临时 tag 上通过：两次构建同哈希、wheel 与 sdist 内容判定、干净环境安装、四条冒烟、tag 判定，末尾打印 `a88634ef…`
  - `check/sums.py` 对真实产物生成清单后 `sha256sum -c SHA256SUMS` 两项均 OK，首字节是摘要而非 BOM
  - 构建后的工作树复核通过：`uv build` 之后 `git status --porcelain` 为空
  - 未升版本号：发布节点再升
- 说明：`release.yml` 的端到端判据（`workflow_call` 取 exe、附件回查、draft 转正、重跑被拒）本地无法验证，要等首次推 tag 才见分晓，因此规格停在「部分实现」、不归档

## 与规格/计划的偏差

- 规格 §8 计划七笔提交，实际六笔：S-11 与 S-12 并入第一笔。分开提交会让规格所在的提交引用未定义的编号，`check/docs.py` 在那一版上必然报悬空——宁可合并，也不在历史里留一个过不了检查的提交。
- 规格 §4.4 只说「模板文件」，本轮把落点定成 `.github/release-notes.md`：与 workflow 放在一起，改文案不必动 YAML。
- 规格状态写「部分实现」而不是「已实现」：四条端到端判据要真跑流水线，未验就不勾，也不归档。
- 本地演练时 `git tag -a v0.1.0` 被执行了两次（第一次的产物未落到 HEAD），随后删除重打；演练结束已删除该 tag，远端从未收到它。
