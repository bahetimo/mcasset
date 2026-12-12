# 发布 tag 的合规检查能否前置到推送前未定

- 编号：S-12
- 状态：Active
- 提出：2026-12-12
- 关联：S-10、S-11；`check/gate.py`、`check/release.py`、`.githooks/pre-push`、发布 workflow

## 已知事实

- 发布 tag 的判据只有一处：`check/gate.py` 的发布阶段调用 `check/release.py` 中的 tag 判据——HEAD 上恰好一个 tag、名字等于 `v<版本>`、且必须是 annotated tag。
- 该阶段只由打 tag 的人本地手跑，或由 tag 触发的发布 workflow 在 CI 上跑。不合规的 tag 要等到构建完成、装进干净环境跑完冒烟之后才被拒，一次白跑整条 Windows 构建。
- 更早的失败点已经存在：tag 落在 STATUS 未收口的提交上时，本地 pre-push 钩子的推送阶段就会挡下，根本推不出去。
- `check/gate.py` 的入口只认阶段名，不接收 ref 参数。
- `.githooks/pre-push` 现在只做 `exec uv run --quiet python check/gate.py push`，**没有读 stdin**。而 git 的 pre-push 钩子会把「本地 ref、本地 sha、远端 ref、远端 sha」按行写在 stdin 上——钩子本来就能看到这次要推哪些 ref，包括 tag。
- `ci.yml` 只在 push 到 main 与 PR 时触发，tag 不触发，因此 CI 在发布前不给出任何 tag 结论。
- `v*` 这种通配会把 `v0.1.0-rc.1` 也放进来，而版本判据不接受它。

## 当前猜想

- 两条可行路径。① **扩展 pre-push**：钩子把 stdin 透传给 gate，新增一层判断——本次推送里若含 `refs/tags/v*`，则要求该 tag 是 annotated、指向 HEAD、名字等于 `v<pyproject 版本>`；判 annotated 本地就够，`git cat-file -t` 一次调用。
- ② **加一条 tag 触发的轻量 workflow**：只跑 tag 判据，作为发布流程的前置 job。判据与 CI 一致，不依赖开发者装钩子；代价是多一次 checkout 与一分钟左右的 runner 时间，且仍然「推上去才知道」，只是提前到流水线开头。
- ① 的成本最低，钩子已经是 shell，能直接读到 ref 行。缺点有两个：本地未 fetch 的远端 tag 看不见；重打同名 tag 时钩子看到的世界与远端不一致。但判据本来就只针对「这次要推的那个 tag」，这两个缺点不致命。
- 两处重复同一个判据违反「判断落在一处」。无论走哪条路径，实现都应是**同一个函数被两处调用**，而不是各写一遍。
- 最可能的落地形态是 ① 加提示、② 兜底：本地挡住绝大多数不合规，CI 上仍由发布阶段兜住。
- 不做的代价可量化：一次不合规 tag 白跑三到五分钟的 Windows 构建，私有仓库还要计费。

## 待验证

- 把 stdin 透传给 gate 的实际改动量，以及 gate 的阶段表要不要跟着加参数解析。
- 钩子里的 ref 行在「一次推多个 ref（main + tag）」时的实际形态。
- 远端已有同名 tag 时的结论：钩子视图不全，判据是否该退化成「只判本地这个 tag」。
- 若走 ②，tag 触发的 run 与 PR 的 required check 语义会不会混。
- 要不要收紧触发通配（例如只匹配 `v[0-9]*`），让 `v` 开头的其它分支名不被误触发。

## 结论

（未解决）
