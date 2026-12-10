# 任务状态

> 只保留**最新一次任务**的快照；每次任务结束时整体重写，不累积历史。
> **任务以「当前任务的改动全部提交」为结束标志**，因此「结束后」描述的是提交之后的状态。
> 历史变更看 `git log`，产品待决策进 `docs/decisions.md`，开发疑惑进 `docs/note/`。

## 任务

- 目标：新增 `menu` 子命令——无参数在终端进入引导菜单，先检查配置与仓库、确认工作区，再按编号执行八条命令；字段就地校验，失败可按退出码重试
- 判据：AC-45–AC-50 全部可复现；契约、规格、验收、代码与文档一致；commit / push 门禁通过
- 方式：契约与验收先行并同次提交，其次规格，再抽共用异常边界，最后落地菜单与测试；测试按「功能」与「边界」两次提交
- 分支：`main`
- 时间：2026-12-10

## 开始前

- HEAD：`3c07144`（`main`）
- 工作区：干净；八条命令可用；menu 的契约草案、规格草案、验收与决策已改在本地但未提交
- 现状：无参数 `mcasset` 一律打印帮助；异常处理内联在 `cli/__init__.py`，菜单无法复用；`console` 没有 `ask`
- 测试：以 `main` 的 620 passed / 5 skipped、208 条 gate 用例为基线

## 变更说明

| 提交 | 变更 |
|---|---|
| `1bb8fd6` | 新增 `contract/commands/menu.md` 并登记清单；验收补 AC-45–AC-50 与 FR-11 追溯行；决策补 D-35–D-38 |
| `c1126b7` | 新增 `docs/spec/menu.md`：启动状态机、工作区与 `e`、菜单表与 argv 组装、字段校验、失败重试、T1–T28 与提交拆分 |
| `a3cc2fd` | 抽出 `cli/boundary.py` 的 `guard` / `report`，`console` 增加 `error()`；现有输出、退出码与事件顺序不变 |
| `880eb55` | 落地菜单：六个 `menu_*` 模块、`console.ask()`、parser 注册与 dispatch 的 TTY 分流；同步 README、AGENTS、architecture、distribution-form note |
| `8f6fd9e` | 补 7 条用例：配置损坏、仓库失效重配、工作区创建、`--dry-run` 免确认、`--help` 回菜单、英文逗号范围、重试中 `q` 取消 |
| `dfff601` | 补 2 条用例：Ctrl+C 中断以 1 退出并恢复 cwd；超过 260 字符的工作区仍能 `chdir` |
| `50d642f` | `Session.scan` 标注 `Any`：push 门禁的 mypy 报初值 `None` 与扫描结果不兼容 |
| `797105c` | 门禁的 vulture 忽略清单加 `whitespace_split` / `escape`：`shlex` 的开关属性只赋值不读取 |
| 本文件 | 收口任务状态，规格改「已实现」并归档 |

## 结束后

- HEAD：`797105c`（本文件提交的父提交）
- 工作区：干净，任务改动全部提交；`uv.lock` 已恢复，未进入版本
- 测试：`pytest -q` → 660 passed, 5 skipped；`pytest -m gate -q` → 222 passed
- 核对：
  - `check/gate.py commit` 通过：lint、格式、语义检查
  - `check/gate.py push` 通过：再加类型、死代码、全量测试、STATUS 收口与逐提交 import
  - 管道冒烟：`mcasset menu` 完成一次配置引导、一次 `list`、一次 `e`、退出 0；`mcasset` 经管道仍打印帮助
  - 未升版本号：不是发布节点
- 说明：真实终端连续冒烟与真实仓库的 `cfg → checkout --dry-run → clean` 未在本机执行，留给本地按验收基线补做

## 与规格/计划的偏差

- 规格 §8 的六个提交最终是八个：契约与验收必须同次提交——契约正文引用 FR-11 与 AC-45–AC-50，只提交契约会被文档检查判为未定义编号；测试按「功能」与「边界」拆成两笔，便于回滚。
- `architecture` 的 `boundary.py` 目录树行提前到重构提交：`docfacts` 要求目录树与代码同一次提交，否则该提交的 CI 会判「列了不存在的文件」或「缺少源文件」。
- `menu.py` 首版 377 行超出单文件上限，按职责拆成 `menu_spec` / `menu_check` / `menu_model` / `menu_workspace` / `menu_item` 五个模块，规格的「实现落点」已按拆分记录。
- 字段校验没有另立规则：版本、实例、范围与仓库路径直接调用 `app.steps`、`app.source` 与 `paths` 的既有函数；重试只看退出码 1/4/7/9/12，判断逻辑不复制。
- 收口走了「占位 + 只回填」两步：push 门禁在收口提交之后才暴露两处问题（mypy 的类型标注、vulture 的忽略清单），各自单独提交，再用只改 STATUS 的提交回填「结束后」的 HEAD。
