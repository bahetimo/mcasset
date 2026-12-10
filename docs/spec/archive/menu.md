# menu 实现规格

- 轮次：2026-12-10
- 状态：已实现
- 归档说明：2026-12-10 完成并归档；按写作时点理解，现行行为以 [`docs/contract/commands/menu.md`](../../contract/commands/menu.md) 与 `docs/acceptance.md` 的 AC-45–AC-50 为准。
- 上位契约：[`menu.md`](../../contract/commands/menu.md) 全文；功能条目 FR-11，验收 AC-45–AC-50
- 定位：把 menu 契约细化到入口判定、启动状态机、工作区选择与 `e` 重设、菜单表、参数组装、异常边界、测试与提交顺序。不替代契约：行为以契约为准，这里只补实现取舍。

## 1. 范围

做：

- 无参数 `mcasset` 在终端进入菜单；`mcasset menu` 显式进入
- 启动时的配置、扫描结果、仓库路径检查；缺项引导执行 `cfg`
- 工作区选择、仓库与程序所在目录的风险提示、`e` 重设、退出恢复 cwd
- 八条命令的编号、主参数提示、附加选项与危险操作确认
- 子命令失败后回到菜单、最后一次子命令退出码、管道与非交互行为
- 共用异常边界抽取、菜单表、单元与端到端用例

不做（本轮只补实现，验收与文档回写随提交顺序进行）：

- 不改八条命令的 `app` / `render` 行为与 cwd 语义
- 不加全局 `--workspace` 参数
- 不做全屏 TUI、鼠标操作、颜色主题或后台常驻
- 不按工作区状态动态隐藏命令
- 不自动重新扫描仓库
- 不提供菜单级 `--json` / `--yes`
- 不升版本号

## 2. 数据来源与分层

| 数据 | 来源 | 说明 |
|---|---|---|
| 配置 | `settings.load_config` | 只读仓库路径；缺失、损坏、过新按契约处理 |
| 扫描结果 | `app.cfg.current` | 只用于判断「已配置」；不深校验仓库结构 |
| 仓库路径 | 配置里的 `repo` + `paths.is_dir` | 只判断存在且是目录 |
| 工作区 | 启动 cwd / 用户输入 | 会话内切换 cwd，退出恢复 |
| 程序所在目录 | 独立可执行文件运行时的 `sys.executable` 目录 | 非独立运行时为 `None` |
| 子命令 | `dispatch.run` | 菜单只组装 argv，不直接调 `app` |

分层：

- `cli` 新增菜单 UI 与菜单表；只依赖 `app.cfg`（启动检查）、`settings` / `paths`（基础层）、`console`、`boundary`、`errors`。不导入 `repo` / `manifest` / `workspace` / `materialize`。
- `app` 不新增 menu：菜单不编排领域动作，所有动作仍由现有 `commands → app` 完成。
- `boundary` 从 `cli/__init__` 抽出，`main` 与菜单共用；只依赖 `app.Aborted`、`errors`、`console`。
- `dispatch` 导入 menu；menu 不导入 dispatch，靠 `start(run_command)` 接收闭包，避免循环导入。ruff 禁止函数内 import，不能用延迟导入绕过。

## 3. 本轮决策

| 编号 | 决策 | 理由 |
|---|---|---|
| 1 | 工作区用 `chdir` 固定，不加全局 `--workspace` | 八条命令都按 cwd 取工作区；加参数要改全部命令的 `Request` 与契约，menu 只需要一个会话级目录 |
| 2 | 无参数按标准输入是否为终端分流；显式 `menu` 允许管道 | 保持脚本与 CI 的现有帮助行为；显式菜单可用预置输入做验收，不需要伪终端 |
| 3 | 启动检查只看配置、扫描结果、仓库目录是否存在；10 / 11 直接退出 | 不重新扫描，菜单要秒开；损坏或过新的文件不自动覆盖，保留可诊断证据 |
| 4 | 编号固定 `1`–`8`，`e` 是菜单级操作，不是第九条命令 | 菜单只调用现有八条命令；`e` 不组装 argv，也不进入参数表 |
| 5 | 启动时默认启动目录；`e` 默认当前工作区；相对路径分别按各自基准解析 | 启动时用户还没有工作区；`e` 时用户已经「站在」当前工作区里，按它解析更符合上下文 |
| 6 | 主参数逐项提示，其余统一走一行附加选项 | 保持轻量；不把几十个开关都做成问答，同时保留全部参数能力 |
| 7 | 正常退出返回最后一次执行的子命令退出码 | 菜单在脚本里也能表达「上一次失败」；取消的命令不计入 |
| 8 | `clean` 与 `--force` / `--adopt` 默认确认，`--dry-run` 豁免 | 菜单把破坏性操作缩短成一次回车，必须在执行前显示完整命令 |
| 9 | 程序所在目录检查只在独立可执行文件运行时生效 | 双击 exe 时 cwd 往往就是安装目录；wheel / `python -m` 的 `sys.executable` 是解释器，误判没有意义 |
| 10 | 异常边界抽成共用模块，menu 接收 runner 闭包 | 子命令失败不能掀掉整个菜单；闭包避免 dispatch 与 menu 的循环导入 |
| 11 | 不新增 `app/menu` 与 `render/menu` | 菜单只做 UI 与转发，没有领域编排；新增这两层会制造没有职责的空壳 |
| 12 | 字段校验调用 `app.steps` / `app.source` 的现有函数，不复制解析规则 | 版本与范围的判定只能有一份实现；菜单调同一函数，改规则时不会出现两套结论 |
| 13 | 命令失败后按退出码 1 / 4 / 7 / 9 / 12 提供重试，默认重试 | 这五个码的解法都是「改参数」；3 / 5 / 6 / 8 / 10 / 11 / 13 重跑只会重复同一次失败 |
| 14 | 每次校验版本或实例前重读扫描结果 | 用户可能在菜单里执行过 `cfg`，或在外部改了配置；长期缓存会误判「版本不存在」 |
| 15 | 重试时把上次输入作为默认值，回车沿用 | 失败往往只错一项（如缺 `--adopt`）；全部重打一遍等于让用户重做已经正确的部分 |

## 4. 行为规格

### 4.1 入口判定

`main` 在构建 parser 后、调用 dispatch 前判断是否进入菜单；实际判定放在 `dispatch.run` 也可以，但只能有一处。

```text
args = sys.argv[1:] if argv is None else argv
args == ["menu"]                      → 进入菜单
args == [] 且 stdin 是终端              → 进入菜单
args == [] 且 stdin 不是终端            → 维持现有帮助，退出 0
其他                                   → 正常 dispatch
```

- `menu --help` 由 argparse 处理，退出 0，不进入菜单；`menu` 子命令不接受任何参数。
- 显式 `menu` 不检查 stdin 是否为终端，但 `stdin is None` 时报退出码 1：菜单需要可读取的标准输入。
- `menu` 不出现在菜单编号里，防递归。
- 无参数、stdin 不是终端时，行为必须与现在逐字一致：打印顶层帮助并退出 0，不能尝试读输入。

### 4.2 启动状态机

```text
cfg = settings.load_config()
  缺失（2）                  → prompt_repo(default=None)
  损坏（11）/ 过新（10）      → 原样抛出，菜单退出
  成功                       → default = cfg.repo

current = app.cfg.current()
  扫描缺失（2）              → prompt_repo(default=default)
  损坏（11）/ 过新（10）      → 原样抛出，菜单退出
  成功且 repo 不是目录        → prompt_repo(default=default)
  成功且 repo 是目录          → 进入工作区提示

workspace = select_workspace(default=launch_cwd, base=launch_cwd, startup=True)
chdir(workspace)
进入菜单循环
```

`prompt_repo(default)`：

- 提示 `仓库路径（.minecraft 根目录，q 退出）：`；有默认值时在提示中显示。
- 空输入取默认值；没有默认值时空输入重新提示。
- `q` / Ctrl+C / EOF：返回该次 `cfg` 的失败退出码；还没有执行过 `cfg` 时为 2。
- 通过 runner 调用 `["cfg", path]`；`cfg` 自己输出结果与错误，菜单不重复渲染。
- `cfg` 返回 0 后重新读配置并继续；返回非 0 时保留错误输出，重新提示，不写任何文件。
- `cfg` 抛 `SystemExit`（例如路径被 argparse 当成开关）按失败处理，不让菜单退出。

启动检查不做以下事情：

- 不校验 `versions/` 与 `assets/indexes/` 的结构；那是 `cfg` 的职责。
- 不比较配置与扫描结果中的仓库路径；两者不一致时由具体命令按现状处理。
- 不因为扫描结果过期而自动重扫；用户可选 `cfg`。

### 4.3 工作区选择与 `e`

统一的 `select_workspace(default, base, startup)`：

1. 提示：
   - 启动：`工作区目录（回车使用启动目录 <default>，q 退出）：`
   - `e`：`工作区目录（回车保留当前工作区 <default>，q 取消）：`
2. 空输入 → `default`。
3. 去掉首尾空白与一对匹配引号；`~` 展开；其余相对路径按 `base` 规范化。
4. 路径存在但不是目录 → 报错并重新提示。
5. 路径不存在 → 询问 `目录不存在，创建？(Y/n)：`，默认创建；创建失败报错并重新提示。
6. 风险目录检查，见下节；任一项被拒绝都回到第 1 步。
7. `os.chdir(paths.fs(path))`；失败报错并重新提示。
8. 返回规范化后的路径。

取消语义：

- 启动阶段：`q` / Ctrl+C / EOF → `MenuExit(1)`，不执行任何命令。
- `e`：`q` / Ctrl+C → 返回 `None`，保留原工作区；EOF → `MenuExit(last_code)`，退出菜单。
- `e` 成功或取消都不更新 `last_code`。

风险目录检查：

| 项 | 判定 | 处理 |
|---|---|---|
| 仓库重叠 | 工作区与 `cfg.repo` 相等、工作区在其内，或仓库在工作区内 | 输出原因，询问 `仍要使用？(y/N)：`，默认不使用 |
| 程序所在目录 | `program_dir()` 非 `None`，且工作区等于该目录或位于其内 | 输出安装目录，询问 `仍要使用？(y/N)：`，默认不使用 |

- 两项按表中顺序分别检查；命中多项时逐项提示。
- `program_dir()`：`sys.frozen` 为真时返回 `dirname(abspath(sys.executable))`；否则返回 `None`。`sys.executable` 为空也返回 `None`。
- 重叠比较：两侧先 `paths.normalize`，再用 `paths.match_key` 归一化；相等或以 `/` 结尾的前缀匹配算重叠。跨盘或无法比较时按不重叠处理。
- 允许 `program_dir` 作为 `start` 的可注入参数，测试不必真的打包。
- 程序所在目录命中时的提示示例见契约的「风险目录检查」，文案不在规格里重复。

cwd 恢复：

- `start` 进入时保存启动 cwd，`finally` 恢复；无论正常退出、异常退出、`e` 切换几次都恢复。
- 恢复失败不覆盖原退出码，但要输出一条警告；正常路径下不应发生。

### 4.4 菜单循环

表头与菜单按契约的「菜单与编号」输出，每轮重印；不做清屏。

选择解析：

- 先 `unicodedata.normalize("NFKC", text).strip()`，让全角数字与字母可用。
- `0`、`q`、`Q` → 返回 `last_code`。
- `e`、`E` → 调 `select_workspace(current, current, startup=False)`；返回新路径则更新表头，返回 `None` 则继续；不更新 `last_code`。
- `1`–`8` → 取对应 `Item`，进入参数收集。
- 其他 → 输出 `编号无效，请输入 0–8 或 e。`，重新提示；不执行任何命令。
- EOF / Ctrl+C 在菜单提示处 → 返回 `last_code`。

执行：

1. `collect(item)` 返回 argv 或取消；取消回菜单，不更新 `last_code`。
2. `needs_confirm(argv)` 为真时确认；拒绝回菜单，不更新。
3. `boundary.guard(lambda: run_command(argv))` 得到退出码；`SystemExit` 单独捕获，`KeyboardInterrupt` 单独捕获。
4. 更新 `last_code`；输出一个空行，重印表头、菜单与提示。

`last_code` 初始为 0；只有真正执行过的子命令才更新。`menu --help`、被取消的命令、`e`、非法编号都不更新。

### 4.5 参数收集与组装

菜单表用静态数据描述，不把每条命令的提示写成一串 `if`：

```text
Field(label, flag=None, required=False, kind="text")
Item(number, command, title, fields)
```

- `flag` 为 `None` 表示位置参数；否则按 `[flag, value]` 追加。
- `required` 只约束菜单内输入；命令自己的参数校验仍是唯一权威。
- `kind` 决定就地校验：`text` 不校验；`version` / `instance` / `scope` / `dir` 走 `menu_check`。
- `cfg` 的路径默认值由循环注入（当前配置仓库），不写死在静态表里。
- `checkout` 的版本提示可带 `可先选编号 2 查看版本列表`，不自动执行 `list`。

收集规则：

1. 按字段顺序提示；必填空时输出 `该项必填，请重新输入。`，重新提示。
2. 可空且输入为空 → 省略该参数；不传空字符串，也不做校验。
3. 任意字段输入 `q` → 放弃当前命令，返回 `None`。
4. 任意字段 EOF / Ctrl+C → `MenuExit(last_code)`，退出菜单。
5. `kind` 非 `text` 的字段先过 `menu_check`：失败时打印该错误的完整两段式消息，重问同一字段，不执行命令。
6. 所有字段完成后提示 `附加选项（可留空，如 --dry-run；q 取消）：`。
7. 附加选项为空 → 不追加；`q` → 取消当前命令。
8. 最终 argv 顺序：命令 → 位置参数 → 带值参数 → 附加选项。

### 4.6 就地校验

`menu_check` 只做三件事，规则一律来自现有用例层：

| `kind` | 调用 | 成功时的产物 |
|---|---|---|
| `version` | `app.steps.resolve_version(value, False, scan)` | 解析出的版本号与版本记录，写入本次收集的上下文 |
| `instance` | `app.steps.pick_instance(value, version, record)` | 原值；版本为空时跳过 |
| `scope` | `app.source.parse_scope_arg([value], flag)` | 原值 |
| `dir` | `paths.is_dir` | 原值 |

- 校验失败返回 `McassetError`，菜单原样渲染后重问；文本与命令报错完全一致。
- `version` 用 `show_all=False`：菜单里没有 `--all` 的位置，候选超过 20 条时按通用截断提示。
- 上下文含 `version` 与 `record`，`instance` 字段依赖它们；`export` / `diff` 的可空版本留空时没有记录，实例校验自动跳过。
- 收集版本或实例之前调用 `menu_check.refresh()` 重读扫描结果；读失败（配置被删等）就沿用旧结果，让命令在执行时报真正的错误。

### 4.7 执行后的重试

- `RETRY_CODES = {1, 4, 7, 9, 12}`。执行返回其中之一时提示 `参数可调整后重试？(Y/n)：`。
- 默认重试：空输入、`y`、`Y` 都回到 `_collect`；`n` 回菜单；`q` / Ctrl+C / EOF 取消当前命令。
- 回到收集时按字段位置传上次的原始输入作为默认值，输入为空即沿用；`附加选项` 同样保留。
- 重试前重新判断 `needs_confirm`：改出 `--dry-run` 后不再确认，去掉 `--dry-run` 后照常确认。
- 每次执行都更新 `last_code`；放弃重试保留失败码，重试成功记 0。

附加选项切分：

```text
lexer = shlex.shlex(text, posix=True)
lexer.whitespace_split = True
lexer.escape = ""
tokens = list(lexer)
```

- `escape = ""` 让反斜杠按字面保留，Windows 路径不必写双反斜杠。
- 单引号、双引号内的空白不切分，引号去掉；`|`、`>`、`&` 等只是普通字符。
- 引号不配对抛 `ValueError` → 输出 `附加选项无法解析：<原因>。`，重新提示。
- 不做变量展开、通配符展开、命令替换、管道或重定向。
- 不白名单、不改写、不去重；未知选项交给 argparse，退出码 1 由子命令报告。
- 附加选项里的 `--help` 交给子命令；帮助显示后按成功处理，回菜单。

示例见契约的「示例」，规格不重复整段提示文本。

### 4.8 危险操作确认

`needs_confirm(argv)` 的判定：

| 条件 | 结果 |
|---|---|
| `argv[0] == "clean"` 且不含 `--dry-run` | 需要确认 |
| argv 含 `--force` 且不含 `--dry-run` | 需要确认 |
| argv 含 `--adopt` 且不含 `--dry-run` | 需要确认 |
| 其他 | 不确认 |

- 显示 `将执行：mcasset <可读命令>`；含空格的取值加引号，保证用户能看出实际参数。
- 询问 `确认执行？(y/N)：`；只有 `y` / `Y` 执行，其他输入（空、`n`、`q`）取消。
- 取消不更新 `last_code`；确认后正常执行并更新。
- `--dry-run` 与 `--force` / `--adopt` 组合不确认：预演不写、不删。

### 4.9 异常边界与退出码

`boundary.guard(action)`：

```text
try:
    return action()
except Aborted as aborted:
    console.replay_all(aborted.events)
    return report(aborted.error)
except McassetError as error:
    return report(error)
except Exception as exc:
    输出两段式「执行命令时发生未预期的错误」+ 下一步
    return 1
```

- `guard` 不捕获 `SystemExit` 与 `KeyboardInterrupt`；这两个由 `main` 或菜单按上下文处理。
- `main` 改为 `boundary.guard(lambda: dispatch.run(parser, argv))`，行为与现在逐字一致。
- 菜单对每条子命令调用 `guard`；`SystemExit` 捕获后把 `code` 转成整数（非整数按成功），`KeyboardInterrupt` 记 1 并回菜单。
- 退出码映射：

| 场景 | 码 |
|---|---|
| 正常退出（`0`、`q`、菜单提示 EOF / Ctrl+C） | `last_code`；没执行过为 0 |
| 启动配置阶段取消 / EOF / Ctrl+C | 最后一次 `cfg` 的失败码；没执行过为 2 |
| 配置 / 扫描损坏或过新 | 10 / 11 |
| 启动阶段工作区取消 / EOF / Ctrl+C | 1 |
| `e` 取消（`q` / Ctrl+C） | 保留原工作区，`last_code` 不变 |
| `e` 时 EOF | 退出菜单，返回 `last_code` |
| 显式 `menu` 且 stdin 不可用 | 1 |
| 子命令失败 | 菜单继续；退出时返回 `last_code` |
| 子命令执行中 Ctrl+C | 回菜单，`last_code` 记 1 |
| 参数提示 Ctrl+C | 放弃当前命令，`last_code` 不变 |
| 命令返回 1 / 4 / 7 / 9 / 12 后放弃重试 | 保留该次失败码 |
| 命令返回 1 / 4 / 7 / 9 / 12 后重试并成功 | 记为 0 |
| 重试过程中 Ctrl+C / EOF | 放弃当前命令，`last_code` 保持该次失败码 |

- 不把子命令失败改成 1，不做多次执行汇总。
- 菜单自身抛出的 `McassetError`（stdin 不可用等）由 `main` 的 `guard` 渲染，走 stderr。

### 4.10 输出

- `console.ask(prompt)` 新增：`print(prompt, end="", flush=True)` + `input()`，返回原串；`EOFError` / `KeyboardInterrupt` 原样抛出，由菜单按上下文处理。
- 表头、菜单、提示、编号无效提示走 `console.info` / `console.ask`，全部 stdout，无前缀。
- 子命令的正常结果、进度、错误、警告仍由各命令的渲染与 `console` 分流，菜单不改写。
- 菜单自身不做 `print`；`cli/commands/` 下不出现直接 `print` 的检查继续成立。
- 退出菜单不输出额外消息；每条命令或 `e` 操作后的空行是唯一分隔。

### 4.11 非交互与管道

- 无参数、stdin 不是终端 → 顶层帮助，退出 0；不尝试读输入。
- 显式 `menu` → 允许 stdin 是管道；逐行读取，EOF 按正常退出处理。
- `menu --help` → argparse 帮助，退出 0，不进入菜单。
- 管道下提示仍走 stdout；非控制台输出编码沿用入口的 UTF-8 规则。
- 不新增菜单级开关；`--json`、`--all`、`--workspace`、`--yes` 都不在 `menu` 上。

### 4.12 模块规模与导入

- 菜单主模块约 230 行以内；菜单表模块约 90 行；校验模块约 60 行；边界模块约 25 行；均低于 250 行上限。
- 菜单主模块与校验模块只导入 `app` 与基础层，不导入 `repo` / `manifest` / `workspace` / `materialize`。
- `dispatch` 与 menu 的依赖是单向的：dispatch 导入 menu，menu 不导入 dispatch。
- 不新增 `app/menu` 或 `render/menu`；理由见决策 11。

## 5. 需要回写的权威文档

| 文档 | 回写内容 |
|---|---|
| `docs/acceptance.md` | 新增交互引导的功能条目（编号按现有 FR 顺延）；新增验收项覆盖首次配置、工作区默认与切换、`e` 重设、仓库 / 安装目录提示、非交互与管道、危险确认、最后一次退出码；补追溯矩阵 |
| `docs/decisions.md` | 新增决策：chdir 固定工作区、无参数按 TTY 分流、主参数 + 附加选项、最后一次退出码、安装目录检查只对独立可执行文件、`e` 的基准与取消语义、字段校验复用用例层、失败重试只看退出码 |
| `docs/architecture.md` | 「数据流」补 menu 一节；「目录布局」列新增文件；「现状」补 menu 行；说明 menu 不新增 app 层 |
| `README.md` | 命令列表加 menu；说明无参数在终端进入菜单、非终端保持帮助；「八条命令」改成「八条业务命令 + menu 引导」 |
| `AGENTS.md` | 「命令」表加 menu；进度句同步；如新增模块影响分层说明则补一句「menu 属命令层 UI」 |
| `docs/note/Active/distribution-form.md` | P3 标注启动器方案已由 menu 落地；独立可执行构建与体积仍待验证 |
| `docs/contract/README.md` | 已登记 menu 契约，无需再次修改；若要补「menu 是默认入口」的通用约定，先改契约再改 README |
| `docs/STATUS.md` | 任务收口时整体重写，引用已存在的提交 |
| 本文件 | 实现完成后状态改「已实现」，勾选完成判据，移入 `docs/spec/archive/` |

## 6. 实现落点

```text
src/mcasset/cli/menu.py（新） — 入口判定、启动状态机、工作区选择、菜单循环、e 重设、危险确认、重试
src/mcasset/cli/menu_spec.py（新） — Field/Item、八条命令的静态表、argv 组装、附加选项切分
src/mcasset/cli/menu_check.py（新） — 字段校验：版本、实例、范围、目录；按需重读扫描结果
src/mcasset/cli/boundary.py（新） — Aborted / McassetError / 未预期异常的共用边界
src/mcasset/cli/__init__.py（改） — main 改用 boundary.guard，保持现有行为
src/mcasset/cli/console.py（改） — ask(prompt)：print(prompt, end="", flush=True) + input()
src/mcasset/cli/parser.py（改） — 注册 menu 子命令；epilog 加 menu
src/mcasset/cli/dispatch.py（改） — command is None 时按 TTY 判断；command == "menu" 时调 menu；把 run 闭包传给 menu
tests/test_cli_menu.py（新） — 入口、启动、工作区、e、编号、参数、校验、重试、确认、退出码、cwd 恢复；argv 组装与附加选项切分并入此文件
```

- 菜单主模块不导入 `dispatch`；`dispatch` 通过 `menu.start(lambda argv: run(parser, argv))` 注入 runner。
- 菜单主模块的启动检查经 `app.cfg.current`，不直接导入 `repo`。
- 菜单表模块只依赖标准库与 `dataclasses`，不碰文件系统。
- 边界模块不导入 `dispatch`，避免 `cli/__init__`、`dispatch`、`menu` 三者循环。
- `console.ask` 是唯一读输入的出口；不要在菜单里直接 `input()` 或 `print()`。

## 7. 测试清单

| 编号 | 用例 | 对应 |
|---|---|---|
| T1 | 无参数、stdin 非终端：顶层帮助，退出 0，不读输入 | 契约「入口」「非交互与管道」 |
| T2 | 无参数、stdin 终端：进入菜单；`menu` 显式进入；`menu --help` 不进入 | 契约「入口」 |
| T3 | 配置缺失：提示仓库路径，执行 `cfg`，生成配置与扫描结果，再提示工作区 | 契约「启动检查」 |
| T4 | 配置损坏 / schema 过新：退出 10 / 11，不覆盖文件 | 契约「启动检查」 |
| T5 | 扫描结果缺失：提示默认当前仓库，执行 `cfg` | 契约「启动检查」 |
| T6 | 仓库路径失效：提示默认原路径，执行 `cfg` | 契约「启动检查」 |
| T7 | 启动工作区：空输入使用启动目录；相对路径按启动目录解析 | 契约「工作区」 |
| T8 | 工作区不存在：创建确认默认 Y；拒绝后重新提示；路径是文件时报错 | 契约「工作区」 |
| T9 | 仓库重叠：默认 `仍要使用？` 为 N；输入 y 后继续；拒绝后重新提示 | 契约「风险目录检查」 |
| T10 | 程序所在目录：注入独立可执行目录，命中时提示；非独立运行时跳过 | 契约「风险目录检查」 |
| T11 | `e` 重设：成功切换、取消保留、EOF 退出、相对路径按当前工作区 | 契约「重新设置工作区」 |
| T12 | 编号：1–8 全部列出；非法编号提示；`0` / `q` 退出；`e` 是菜单操作 | 契约「菜单与编号」 |
| T13 | 参数组装：checkout 的必填 / 可空字段、export / diff / verify 的空版本、`cfg` 默认路径 | 契约「参数提示」 |
| T14 | 附加选项：引号、反斜杠、竖线与大于号按字面、坏引号重提示 | 契约「附加选项」 |
| T15 | 危险确认：clean 默认 N、y 执行、`--dry-run` 豁免、`--force` / `--adopt` 确认 | 契约「危险操作确认」 |
| T16 | 子命令失败：错误后回菜单，退出取最后一次；`SystemExit`（如 `--help`）按成功回菜单 | 契约「输出与退出码」 |
| T17 | Ctrl+C：菜单提示退出、字段提示取消、子命令中断记 1 | 契约「输出与退出码」 |
| T18 | cwd 恢复：正常退出、`e` 切换、取消、异常路径都恢复启动目录 | 契约「工作区」 |
| T19 | 输出流：菜单与提示在 stdout；子命令错误在 stderr；不输出堆栈 | 契约「输出与退出码」 |
| T20 | 结构门禁：menu 不导入 `repo` / `manifest` / `workspace`；文件不超 250 行；命令层不直接 `print` | `AGENTS.md` 的「约束」 |
| T21 | 长路径工作区：在 Windows 上构造超过 260 字符的目录，验证 `chdir`；失败时回写契约并记录 note | 契约「工作区」与兼容性 |
| T22 | 端到端管道：用预置输入跑 `menu`，完成一次配置、一次 `list`、一次 `e`、退出 0 | 契约「非交互与管道」 |
| T23 | 版本校验：错误版本就地报错并重问，不产生任何执行；解析成功时 `v1.20.1` 与索引 id 都落到同一版本 | 契约「字段校验」 |
| T24 | 实例校验：不存在的实例列出可用实例；多实例不一致且留空时提示必须指定 | 契约「字段校验」 |
| T25 | 范围校验：全角逗号与空值就地拒绝；英文逗号正常通过 | 契约「字段校验」 |
| T26 | 重试：`checkout` 在非空目录退出 7 后回车重试，加 `--adopt` 成功；退出码记 0 | 契约「执行后的重试」 |
| T27 | 重试取消：失败后输入 `n` 回菜单，退出码保留失败值；重试中 `q` 不更新 | 契约「执行后的重试」 |
| T28 | 扫描刷新：菜单内先执行 `cfg` 指向新仓库，再校验版本时按新扫描判断 | 决策 14 |

手工冒烟：

- 真实终端连续执行无参数 `mcasset`、`mcasset menu`、`e` 切换工作区、`0` 退出。
- 用独立可执行文件（或注入 `program_dir`）验证安装目录提示；wheel / `python -m` 验证不触发。
- 在真实仓库上走一次 `cfg` → `checkout --dry-run` → `clean` 确认，核对无写入与取消行为。

本轮未在真实终端执行上述三条：前两条由 `tests/test_cli_menu.py` 的 `program_dir` 注入与管道输入复现，第三条（真实仓库）留给本地按验收基线补做。

## 8. 提交拆分

| 顺序 | 提交 | 内容 |
|---|---|---|
| 1 | `docs: 定义 menu 命令契约` | `commands/menu.md` 与 `contract/README.md` 的清单（当前未提交） |
| 2 | `docs: 记录 menu 实现规格` | 本文件 |
| 3 | `docs: 登记 menu 的功能条目与验收` | `acceptance.md` 的功能条目、验收项、追溯矩阵；`decisions.md`、`architecture.md` 的行为定义部分 |
| 4 | `refactor(cli): 提取命令异常边界` | `boundary` 与 `cli/__init__`；不改变现有输出与退出码，跑全量用例 |
| 5 | `feat(cli): 增加 menu 引导菜单` | `menu`、`menu_spec`、`console.ask`、parser、dispatch、测试；同步 README / AGENTS / architecture 的「已实现」状态 |
| 6 | `docs: 收口 menu 任务状态` | `STATUS.md`；本文件状态改「已实现」并归档；按 STATUS 收口规则回填哈希 |

- 第 1 个提交只含契约与清单，不混代码；第 2 个提交只含规格。
- 第 3 个提交是「改行为先改文档」，验收与决策先于实现落地。
- 第 4 个提交是纯重构，单独可回滚；第 5 个提交不混边界重构。
- 版本号不动；发布节点再按语义化版本规则升。

## 9. 非目标与遗留

- **长路径 chdir**：`paths.fs` 的扩展前缀能否用于 `os.chdir` 需要实测。若 Windows 拒绝，菜单只能报错并回写契约的兼容性边界；不为此给八条命令加 root 参数。记录到 new note。
- **程序所在目录只对独立可执行文件生效**：wheel 的 `mcasset` 入口与 `python -m` 不检查；否则 `sys.executable` 指向解释器，误判为安装目录。
- **仓库包含的全局缺口**：菜单默认拒绝工作区与仓库重叠，但直接执行 `checkout --adopt` 仍可能写入仓库；这是独立问题，不在 menu 里修。
- **管道中文输入**：显式 menu 允许管道后，PowerShell 管道中的中文路径可能按 OEM 编码传递；ASCII 输入无碍，中文路径验收用真实终端。
- **不动态隐藏命令**：工作区不是快照时 `status` / `clean` 会报错；菜单不预判，避免复制各命令的判定。
- **不自动扫描**：启动只读已保存的扫描结果；仓库变了由 `cfg` 刷新。
- **不提供菜单级开关**：`--json`、`--all`、`--workspace`、`--yes` 都交给子命令或明确不支持。

## 10. 完成判据

- [x] 契约与规格通过评审并落盘
- [x] `acceptance.md` 的功能条目、验收项、追溯矩阵与契约一致
- [x] T1–T28 覆盖到位（T4 只覆盖配置损坏分支，schema 过新与真实终端冒烟另行手工执行），`uv run pytest -q` 全绿
- [x] 无参数非终端行为与改动前逐字一致；显式 `menu` 可用管道复现
- [x] `e` 重设、安装目录提示、危险确认由端到端用例覆盖（安装目录用注入 `program_dir` 模拟独立可执行文件）；真实终端冒烟留待本地手动执行
- [x] 结构门禁通过：分层、封装边界、250 行上限、命令层不直接 `print`
- [x] `check/gate.py commit` 与 `check/gate.py push` 通过
- [x] README、AGENTS、architecture、decisions、distribution-form note 与实现一致
- [x] `docs/STATUS.md` 收口，本任务改动全部提交
- [x] 本文件状态改「已实现」并归档到 `docs/spec/archive/`
- [x] 版本号未变（发布节点再升）
