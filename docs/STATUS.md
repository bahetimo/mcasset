# 任务状态

> 只保留**最新一次任务**的快照；每次任务结束时整体重写，不累积历史。
> **任务以「当前任务的改动全部提交」为结束标志**，因此「结束后」描述的是提交之后的状态。
> 历史变更看 `git log`，产品待决策进 `docs/decisions.md`，开发疑惑进 `docs/note/`。

## 任务

- 目标：新增发布门禁 `check/gate.py release`——在推送前的全部检查之上，构建两次比对一致性、判定 wheel 与 sdist 内容、校验 tag、装进干净环境跑四条冒烟
- 判据：规格 `docs/spec/archive/release-gate.md` 的「完成判据」；判据全部可复现，commit / push 门禁通过
- 方式：先写规格并冻结判据，再落纯判定与自检，最后接阶段与文档回写；规格随收口归档
- 分支：`main`
- 时间：2026-12-11

## 开始前

- HEAD：`924c4e4`（`main`），note S-10 已记录 P4 的四层判据与五条取舍
- 工作区：干净；`dist/` 已在 `.gitignore`；仓库无 tag、无发布 workflow
- 现状：`check/gate.py` 只有 commit / push / ci / commit-msg 四个阶段，没有任何「产物是否正确」的判据
- 测试：以 `main` 的 660 passed / 5 skipped、222 条 gate 用例为基线
- 实测前提：`uv pip install --no-index` 能离线装本地 wheel；装好后 `--version`、裸调用+管道、空目录 `status`、`--help` 重定向四条都符合契约

## 变更说明

| 提交 | 变更 |
|---|---|
| `64b85ba` | 新增 `check/release.py` 与 37 条元测试：wheel 白名单、sdist 黑名单、tag、两次构建、冒烟断言；`kit` 抽出 `declared_version` 复用版本正则；`architecture` 目录树补一行 |
| `2afe35c` | 新增 `docs/spec/release-gate.md`：四层判据、九步顺序、纯判定规则、四条冒烟、T1–T11 与提交拆分 |
| `016c63c` | `gate.py` 新增 `release` 阶段与编排；联调修正三处判据（空管道代替 DEVNULL、菜单提示语判定、`--no-sync` 调用）；AGENTS、README、architecture 同步 |
| `2a387a5` | 规格改「已实现」并归档；note S-10 的 P4 标为已完成，补两条实测事实 |
| 本文件 | 收口任务状态 |

## 结束后

- HEAD：`2a387a5`（本文件提交的父提交）
- 工作区：干净，任务改动全部提交；`uv.lock` 已恢复，未进入版本；`dist/` 是构建产物，不进 git
- 测试：`pytest -q` → 697 passed, 5 skipped；`pytest -m gate -q` → 259 passed
- 核对：
  - `check/gate.py commit` 通过：lint、格式、语义检查
  - `check/gate.py push` 通过：再加类型、死代码、全量测试、STATUS 收口与逐提交 import（19 个）
  - `check/gate.py release`：未打 tag 时在 tag 判定处失败；临时打 annotated tag `v0.1.0` 后全绿，输出 `mcasset-0.1.0-py3-none-any.whl` 与 SHA-256，退出 0；验证后已删除该 tag
  - 工作树有不干净改动时，release 第一步即失败，不进入构建
  - 未升版本号：不是发布节点
- 说明：`release` 一次全绿约 160 秒，其中 push 全量约 100 秒，构建、装环境与冒烟约 20 秒

## 与规格/计划的偏差

- 规格 §8 计划三笔提交，实际四笔：规格单独一笔先落盘，联调修复折进阶段提交（未推送前 amend），归档与 note 一笔，STATUS 最后一笔。
- 冒烟的 stdin 从 `DEVNULL` 改为空管道：Windows 的 NUL 是字符设备，`isatty()` 返回真，裸调用会误进菜单、退出码变成 2。
- 无参数用例的禁止标记从「引导菜单」改为「请选择命令」：顶层帮助正文本来就会提到「引导菜单」，原判据会误报。
- 调用方式加了 `--no-sync`：普通 `uv run` 会把 `uv.lock` 的包源改写成镜像，工作树当场变脏，而 release 第一步就是工作树检查。已同步 AGENTS、README 与规格。
- 完成判据里「六个判定函数」改为「六类判定」：版本镜像复用 `kit.version_mismatch`，没有另写一份。
- 归档时 STATUS 尚未收口，该判据保持未勾，并在归档说明里标注「未勾项」。
- `architecture` 的目录树行与 `release.py` 同一次提交：`docfacts` 要求目录树与代码一致，否则该提交自己的门禁就过不去。
