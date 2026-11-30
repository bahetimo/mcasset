# 任务状态

> 只保留**最新一次任务**的快照；每次任务结束时整体重写，不累积历史。
> **任务以「当前任务的改动全部提交」为结束标志**，因此「结束后」描述的是提交之后的状态。
> 历史变更看 `git log`，未解决的问题进 `docs/note/`。

## 任务

- 目标：给提交与推送加自动化门禁，覆盖格式、lint、类型、死代码、分层边界、注释规范与文档关联
- 判据：上一轮审查发现的 15 类问题逐条能由某个检查拦住；重复实现与「注释与实现矛盾」两类明确不可靠自动化
- 方式：先让基线全绿再开门禁——否则钩子一开就红，只会被 `--no-verify` 绕过
- 分支：`main`
- 时间：2026-11-29 16:11 → 17:20

## 开始前

- HEAD：`4209444 style: 清掉注释里的契约编号与失效路径`
- 工作区：干净
- 测试：`uv run pytest -q` → 306 passed
- 现状：唯一的自动化检查是 `tests/test_architecture.py` 与 306 条断言，都要等全量 `pytest` 才跑；没有 lint、类型、死代码检查，也没有任何钩子或 CI

## 变更说明

| 提交 | 变更 |
|---|---|
| `chore(deps): 引入 ruff、mypy、vulture 与检查配置` | 三者进 dev 依赖并锁次版本；规则集显式排除全角标点与 magic value；`ignore/` 不进检查 |
| `style: 统一代码格式` | `ruff format` 一次，19 文件 276 行，只动换行与括号 |
| `style: 修掉 ruff 报出的其余基线问题` | 23 处：自动修 13 处，手工 12 处（长行、嵌套 if、函数内 import、zip strict） |
| `refactor(paths): 删掉未使用的 read_bytes` | vulture 报出后逐个引用点确认，测试用的是 pathlib 的同名方法 |
| `fix: 修 mypy 报出的 5 处类型问题` | `NoReturn`、`IO[bytes]`、Protocol 只读属性 |
| `test: 结构约束迁入 check/ 并补封装规则` | 新增「不导入私有名字」（同包也算）与「命令层不 print」；当场抓到 `repo/scan` 从 `index` 导入两个私有函数，改为公开名 |
| `test: 新增注释、常量、文档引用与版本号检查` | 编号引用、路径字面量重复、文档代码路径/符号/链接、版本号镜像 |
| `test: 新增门禁元测试` | 每条检查喂违规样本必须报错、喂合规样本必须不报；另断言 `docs/spec/` 不被扫描 |
| `chore: 新增门禁脚本与 git 钩子` | `check/gate.py` 四个阶段；`.githooks/` 三个钩子；逐提交 import 用 `git archive` 解到临时目录 |
| `ci: 新增 GitHub Actions 工作流` | 矩阵 py3.10/3.13 × ubuntu/windows；判据直接调 `gate.py ci`，不在 YAML 里重抄命令 |
| `docs: 补门禁说明并去掉写死的测试数` | AGENTS.md 命令表、目录树、约束；README 快速开始与技术约束；`architecture.md` 的项数改为按需统计 |
| `fix: 门禁脚本在 Windows 控制台按 UTF-8 输出` | windows runner 的 cp1252 让收尾打印中文崩掉；启动时重设两条流，workflow 加 `PYTHONIOENCODING` 兜底 |
| `test: 大小写不敏感的路径判定只在 Windows 上成立` | ubuntu runner 抓到的平台假设，加 `skipif` |
| 本次提交 `docs: 记录 CI 首跑的两次失败` | 本文件补上两次环境差异的核对项 |

## 结束后

- HEAD：本文件所在提交，短哈希用 `git log -1 --format=%h -- docs/STATUS.md` 取得
- 工作区：干净，任务改动全部提交
- 测试：`uv run pytest -q` → 322 passed；其中 `pytest -m gate` 107 项（约 2 秒），供提交前使用
- 门禁：`gate.py commit` 约 5 秒，`gate.py push` 约 21 秒；提交与推送各实测被拦下与放行一次
- 核对：
  - `ruff check`、`ruff format --check`、`mypy`、`vulture` 对 `src/`、`tests/`、`check/` 全绿
  - 逐提交 import 对本次的提交逐个验证通过
  - 元测试覆盖六个检查函数的正反两面
  - CI 首跑两次失败都出在环境差异上：windows runner 的 cp1252 让脚本收尾打印中文崩掉，ubuntu runner 抓到一条只在 Windows 成立的路径大小写断言。两处都本地全绿、CI 才暴露

## 与规格/计划的偏差

- **格式化先于 lint 修复**：原计划先修 lint 再统一格式，实测 73 处违规里 54 处是超长行，`ruff format` 能解决 50 处。改成先格式化再修剩余 12 处，避免手工改完又被格式化覆盖。
- **检查函数全部收进 `check/kit.py`**：原计划每个检查自带工具函数，写元测试时发现需要「输入根目录、返回违规列表」的统一形态，否则无法对检查本身做断言。
- **`docs/spec/` 排除在文档检查之外**：那是当时实现计划的快照，保留旧路径是刻意的；元测试里专门断言它不被扫描。
- **提交信息校验的 merge 例外**：`Merge` 与 `Revert` 开头的信息跳过校验，否则 rebase 与合并会产生误报。
