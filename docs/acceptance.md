# mcasset 验收基线

> 本文定义 mcasset 的验收基线：从本地已安装的 Minecraft 版本中提取资源，检出到工作目录，并支持在同一目录内增量切换版本；全程只读游戏仓库。
> 行为契约见 [`docs/contract/`](contract/README.md)；本文只定义通过判据，不描述实现方式。

## 非功能判据

以下判据横跨全部命令；「规则所在」给出契约中的落点，判定方法见对应的 AC。

| 编号 | 判据 | 规则所在 | 验收 |
|---|---|---|---|
| NFR-01 | 只读仓库：执行任何命令都不得修改仓库内文件的内容或 mtime | `contract/concepts.md`、`contract/README.md` | AC-04 |
| NFR-02 | 离线可用：全部命令在断网环境下可完成（约束运行期；获取与升级不受此限） | —（无外部依赖） | AC-17 |
| NFR-03 | 幂等：同一版本连续检出的第二次不写入任何文件 | `contract/data-model.md`、`contract/checkout-model.md` | AC-09 |
| NFR-04 | 中断可续：检出被终止后不留下状态记录，重跑不产生错乱 | `contract/checkout-model.md`、`contract/commands/checkout.md` | AC-18 |
| NFR-05 | 性能：约 600 MB 的单版本首次检出与增量切换均不超过 60 秒，零差异重复检出不超过 10 秒（机械硬盘基准） | `contract/data-model.md`、`contract/checkout-model.md` | AC-21 |
| NFR-06 | 内存：复制单文件时流式处理，峰值内存不随文件体积增长 | —（实现约束，契约不管内部结构） | AC-19 |
| NFR-07 | 错误可读：每条错误含「发生了什么 + 下一步做什么」，无裸堆栈 | `contract/errors.md` | AC-05、AC-14 |
| NFR-08 | 可移植：支持 Windows 与 macOS（macOS 走 wheel 渠道，需 Python 3.10+），路径不硬编码分隔符，路径比较按平台大小写规则折叠，支持中文与空格路径，Python 3.10+ | `contract/compatibility.md` | AC-11、AC-20、AC-61 |
| NFR-09 | 路径包含：写入工作区的路径必须落在工作区内，不得因 `.`/`..` 或链接逃逸 | `contract/compatibility.md`、`contract/checkout-model.md`、`contract/commands/checkout.md`、`contract/commands/clean.md`、`contract/commands/export.md` | AC-25、AC-42 |
| NFR-10 | 输出编码确定：stdout/stderr 为终端时跟随终端编码，为管道或重定向时固定 UTF-8；编码失败不得中断命令 | `contract/README.md` 的「通用约定」 | AC-44 |
| NFR-11 | 进度隔离：实时进度只写 stderr，非终端默认不输出，进度流失败不改变命令结果；不改变既有 stdout/stderr 契约与流式复制行为 | `contract/progress.md` | AC-55、AC-56、AC-57、AC-58 |

**NFR-09 的边界**：只约束写入与删除；扫描按操作系统语义跟随目录链接。字面校验覆盖清单生成、检出目标、状态记录与导出；链接包含检查覆盖写入与删除，含 `.mcasset/state.json` 标记路径。

**NFR-11 的边界**：实时进度是辅助过程输出；不约束进度行的视觉效果，只约束流隔离、失败不改变结果与既有行为不回归。

## 验收标准

**本节是验收的唯一来源**，其他文档不重复定义通过判据。全部 AC 按编号升序排在一张表里；编号沿用历史顺序，删除的编号留空、不重排。

| 编号 | 验收项 | 方法（可复现） | 通过判据 |
|---|---|---|---|
| AC-01 | 配置与列举一致 | 执行 `cfg`、`list --all`、`list --json`，三方比对版本数与索引数 | 三方数字相同；版本数等于 `list --all` 的数据行数，也等于 `--json` 的 `count` 与 `versions` 长度；索引数等于 `list --all` 输出中索引项去重后的数量（`-` 不计入）。**不比对具体数字** |
| AC-02 | 检出内容正确 | 清单按路径字典序排序后，对 `jar` 与 `objects` 两种来源**各取 20 条等距样本**（取第 `floor(i·(n−1)/19)` 条，`i = 0…19`；去重后不足则按序顺延补足），逐条比对工作区文件与仓库源文件的 SHA-1 | 40/40 一致 |
| AC-03 | 增量结果等价 | 在目录 A 用增量方式从版本 X 切到 Y；在目录 B 直接检出 Y | A 与 B 的**路径集合**相同，且**每条路径的内容 SHA-1** 相同 |
| AC-04 | 只读保证 | 记录仓库全部文件的（路径, size, mtime），执行全部 MVP 命令后重新记录 | 两份清单完全一致；文件数不变 |
| AC-05 | 版本解析报错 | 输入一个不存在的版本号 | 退出码为「版本未找到」；stderr 含候选列表；无堆栈 |
| AC-06 | 范围限定正确 | 全量检出后执行 `--only textures`，遍历产出路径并核对范围外的既有文件 | 100% 的产出路径以 `assets/minecraft/textures/` 开头；范围外未改动的既有文件已被删除；被改动过的保留并计入跳过 |
| AC-07 | 实例一致性检查有效 | 在 `cfg` 输出中查看多实例版本 | 每个多实例版本都有明确的一致性结论；不一致时列出各实例的 jar 体积 |
| AC-08 | 同索引提示 | 检出与另一版本共用索引的版本 | 输出中含共享索引的提示行 |
| AC-09 | 幂等 | 连续两次检出同一版本 | 第二次报告的新增=0、更新=0、移除=0（对应 NFR-03） |
| AC-10 | 目录冲突拒绝 | 在非空且无状态记录的目录执行检出 | 退出码为「目录冲突」；目录内容未被修改 |
| AC-11 | 长路径可用 | 把工作区置于足够深层的目录，使清单中最长路径的绝对路径超过 260 字符，执行检出 | 退出码 0；按清单抽查 5 条最长路径，文件存在且 SHA-1 一致；**不要求修改任何系统设置** |
| AC-12 | 用户改动保护 | 检出 X 后修改 3 个文件的内容（改变体积），执行 `checkout Y`；再对同一目录加 `--force` 重跑 | 第一次：3 个文件内容与修改后相同（未被覆盖也未删除），报告「跳过 3 个」；第二次：内容等于 Y 的清单内容，跳过数为 0 |
| AC-13 | 清单失效重建 | 检出 X 后改动清单所记录 jar 的 mtime（或体积），再次 `checkout X` | 输出含「清单已过期」；抽查 5 条 jar 来源文件，SHA-1 与改动后的 jar 一致；状态记录与磁盘一致 |
| AC-14 | 参数错误码不混淆 | 已配置环境下执行 `mcasset checkout --not-a-flag` 与 `mcasset checkout`（缺版本）；再删配置执行 `mcasset list` | 前两条退出码均为 1 且 stderr 含 `错误：` 与用法提示；第三条为 2 |
| AC-15 | 导出一致 | 在同一范围下分别执行导出与检出，逐条比对产物 | 路径集合与内容 SHA-1 均一致 |
| AC-16 | 差异准确 | 对已知版本对（如 1.18.1 / 1.18.2）查询差异；再对同索引且 jar 相同的版本对查询 | 输出与已知 jar 差异一致：1.18.2 仅多 1 条、73 条同名不同；后者的三类计数均为 0；同索引本身不导致短路 |
| AC-17 | 离线可用 | 在已配置环境断网，依次执行 `cfg`（重扫）、`list --all`、`checkout <版本> --dry-run`，再在空目录执行一次真实 `checkout` | 全部退出码 0；stderr 无连接、超时或代理相关消息；耗时与联网时无数量级差异 |
| AC-18 | 中断可续 | 在空目录首次检出（约 600 MB，耗时超过 5 秒），开始 5 秒后强制终止进程；检查 `.mcasset/state.json`；重新执行同一命令 | 终止后 `state.json` 不存在；重跑退出码 0；紧接着再执行一次，四类计数全 0（同 AC-09） |
| AC-19 | 流式复制 | 合成仓库放一个 256 MB 的单文件 object，检出时用 PowerShell `(Get-Process python).PeakWorkingSet64` 取峰值工作集 | 峰值低于 128 MB，远小于文件体积；若实现把整个文件读入内存，峰值会接近 256 MB |
| AC-20 | 中文与空格路径 | 仓库根、实例目录名、工作区路径各含中文与空格，执行 `cfg`、`list`、`checkout`、`checkout --only textures` | 全部退出码 0；抽查 5 条路径与源文件 SHA-1 一致；输出中的路径无乱码 |
| AC-21 | 性能 | 真实仓库（约 600 MB，机械硬盘）：① 空目录首次检出计时；② 同目录重复检出计时；③ `--only textures` 后切换全量计时 | ① ≤60 秒；② ≤10 秒（零差异，不重算内容哈希）；③ ≤60 秒 |
| AC-22 | 接管目录 | 在含 `a.txt`（与目标同路径）与 `b.txt`（不同路径）的目录执行 `checkout <版本> --adopt` | 退出码 0；`a.txt` 内容等于目标内容；`b.txt` 原样保留；输出含「接管目录，1 个既有文件已被目标内容覆盖」；目录内没有文件被删除 |
| AC-23 | 预演不落盘 | 空目录执行 `checkout <版本> --dry-run`；已检出目录记录 `state.json` 与清单的 mtime 后执行 `checkout <另一版本> --dry-run` | 退出码 0；输出与真实检出同格式并含「（预演，未写入任何文件）」；空目录未创建 `.mcasset/`、无资源文件；已检出目录的状态与清单 mtime 不变 |
| AC-24 | 强制重建清单 | 同一版本连续检出两次（第二次输出「复用清单」），第三次加 `--rebuild` | 第三次输出「清单已过期，正在重建」；清单文件 mtime 变化；路径集合与内容 SHA-1 与前一次一致 |
| AC-25 | 路径包含 | 构造索引条目与 jar 条目，路径含三层 `..`（如 `assets/minecraft/../../../evil.png`），在空目录检出；再用两层 `..`（`assets/minecraft/../../evil.png`）执行一次 | 两次均退出 8 并指出非法路径；工作区之外没有产生任何文件；两层同样拒绝，证明只退到工作区根也拒绝 |
| AC-26 | 工作区导出以状态为源 | 在已检出目录执行 `export`（省略版本） | 产物条目集合等于 `state.json` 的 `files` 键与范围的交集；状态之外新建的文件不出现在产物中；输出中的版本号与索引与 `state.json` 一致 |
| AC-27 | 工作区导出的改动与缺失 | 改 2 个文件后省略版本导出；删 1 个文件后再次导出 | 前次产物中这 2 条为改动后内容，stderr 列出 2 条改动警告；后次产物不含该路径，「N 条」比「已导出 M 个文件」多 1，stderr 列出缺失警告 |
| AC-28 | 无状态记录拒绝 | 空目录、以及只有 `.mcasset/` 没有 `state.json` 的目录，执行 `export`（省略版本） | 退出码 1，stderr 提示给出版本或在已检出的工作区中执行；目录未被修改 |
| AC-29 | 导出输出冲突与路径安全 | 输出文件已存在且未加 `--force`，再加 `--force` 重跑；构造目标条目含 `..` 段或 `.`/空段的清单，执行导出；输出路径与目标条目重合时执行一次 | 前者退出 12、原文件不变，加 `--force` 后覆盖为完整 ZIP；路径非法时退出 8，输出文件不存在，解压目录之外没有产生文件；路径重合时退出码 1 |
| AC-30 | 同索引不短路 | 两个版本共用索引、但 jar 内某路径内容不同，执行 `diff` | 退出 0，该路径出现在「同名但内容不同」，并输出同索引提示；不得因同索引把三类计数报成全 0 |
| AC-31 | 工作区分类与只读 | 检出后修改、删除、新增文件（含与目标同路径的新增），执行 `diff <版本>` | 三类计数与 N/M/K/R/U 提示符合契约分类表；`state.json` 与资源文件的内容和 mtime 不变 |
| AC-32 | 子包推断与顶层文件 | 只检出 `textures/block`（或 `textures` 与 `sounds`）后执行 `diff <版本>` 且不给范围；再显式 `--only textures/block` 执行一次 | 前次目标侧只比较推断出的子包，`sounds.json` 这类顶层文件按精确路径保留；后次可深于子包 |
| AC-33 | 跨 1.13 提示 | 比较 1.12.2 与 1.20.1（或合成旧 / 新目录），使差异集合同时出现 `textures/blocks` 与 `textures/block`、`textures/items` 与 `textures/item`；再构造只有一侧的场景 | 前者按 blocks、items 顺序输出两行提示；后者不输出 |
| AC-34 | 引用校验单份 | 合成仓库检出后，删除一个 object、截断另一个 object、删除一个 jar 条目，执行 `verify <版本>`；再删除清单缓存执行一次 | 退出 13，缺失、体积不符与缺失条目分别列出对应路径；无缓存时退出 1，且不生成新缓存；执行前后仓库、清单缓存与状态文件的内容、mtime 不变 |
| AC-35 | `verify --total` 汇总 | 两份清单缓存，一份引用缺失、一份完好；再加入损坏的清单缓存与无法打开的 jar，分别执行 `--total`；最后清空缓存执行一次 | 每份清单都报告结论，汇总行的完好 / 有问题 / 无法读取计数正确；损坏与坏 jar 记「无法读取」且其余继续；退出码依次为 10 → 11 → 8 → 13 → 0；空缓存只输出「没有清单缓存。」并退出 0 |
| AC-36 | 引用校验警告与截断 | 改动清单记录的 jar mtime、改动版本 json 的索引、删除索引文件后执行 `verify`；构造 21 条缺失后分别执行默认与 `--all` | 三种情况都只警告并退出 0；默认显示 20 行 + 截断提示，`--all` 显示全部 21 行 |
| AC-37 | 状态查询统计 | 检出后分别改一个文件的内容、删一个文件、只 `touch` 一个文件，执行 `status` | 已修改 1、缺失 1、`touch` 的文件仍计未改动；两个列表按路径升序、缩进两个空格；均退出 0 |
| AC-38 | 状态查询边界与只读 | 在无 `.mcasset/`、有 `.mcasset/` 无 `state.json`、状态损坏、schema 过新、21 条已修改的场景执行 `status`；再删除配置与仓库后执行一次 | 前两者退出 1 且消息不同；损坏 11、过新 10；默认 20 行 + 截断提示，`--all` 全量；`state.json` 与资源文件的内容、mtime 不变；不读配置、不访问仓库 |
| AC-39 | 清理与保留 | 检出后分三种场景执行 `clean`：① 全量未改动；② 改动 1 个文件；③ 同场景加 `--force`。目录里预置 `notes.txt` 与一个用户空目录 | ① 资源文件与 `.mcasset/` 全部消失、退出 0、计数为「已删除 N 个，强制删除 0 个，跳过 0 个，缺失 0 个」，因删除而变空的目录被删除；② 改动文件保留、`跳过 1 个`、`.mcasset/` 仍被删除、stderr 列出该路径与「加 --force」提示；③ 文件被删除、`强制删除 1 个`；用户自建文件与空目录原样保留 |
| AC-40 | 清理边界与拒绝 | 无 `.mcasset/`、有目录无 `state.json`、状态损坏、schema 过新、记录含 `..` 路径、删掉一个已检出文件，分别执行 `clean` | 无目录退出 1；残留标记删标记后退出 0、资源文件不动；损坏 11、过新 10；非法路径退出 11 且一个文件都没删；已缺失条目计入 `缺失` 并退出 0 |
| AC-41 | 清理预演与输出 | 记录 `state.json` 与资源文件的内容、mtime 后执行 `clean --dry-run`；21 个改动文件分别执行默认与 `--all`；在 `.mcasset/` 放入额外文件后执行 | 预演输出「将删除」与「（预演，未删除任何文件）」，状态与文件内容、mtime 不变；21 条默认 20 行 + 截断提示，`--all` 全量；`.mcasset/` 非空时状态记录被删、目录保留并输出「目录标记保留」 |
| AC-42 | 链接包含 | 工作区 `assets/minecraft/textures` 为指向外部目录的 junction/符号链接，执行检出；状态记录位于外部 junction 下，执行 `clean` 与 `clean --dry-run`；`.mcasset` 为指向外部目录的 junction | 检出退出 8、外部无新文件、未创建 `.mcasset`；清理均退出 11、外部文件不变；`.mcasset/state.json` 标记路径同样按检出 8 / 清理 11 拒绝 |
| AC-43 | 版本可见 | 执行 `mcasset --version`，与 `pyproject.toml` 的 `version` 比对 | stdout 单行 `mcasset <版本>`，退出 0，stderr 为空；版本号与 `pyproject.toml` 一致 |
| AC-44 | 非控制台输出编码 | 在代码页 936 的控制台，用 Python 以 UTF-8 解码捕获 `mcasset --help` 的输出；再把 `--help` 重定向到文件后按字节检查 | 解码成功、无替换字符、含中文；重定向文件为 UTF-8 无 BOM；同一环境下的 `--version` 与错误消息同样可解码 |
| AC-45 | 引导菜单首次配置 | 清空 `MCASSET_HOME` 后在终端执行无参数 `mcasset`；输入仓库路径、回车接受默认工作区，再输入 `0` | 进入菜单；`cfg` 执行并输出配置与扫描结果；`config.json` 与 `repo-scan.json` 生成；工作区提示的默认值是启动目录；退出 0 |
| AC-46 | 菜单工作区与 `e` | 在两个目录间用 `e` 切换，分别执行 `checkout --dry-run`；再测取消（`q`）与退出 | 命令落在切换后的目录，原目录未被写入；`e` 取消保留原工作区；退出后进程当前目录恢复为启动目录 |
| AC-47 | 风险目录提示 | 把工作区设为仓库本身、仓库内子目录、仓库父目录；再用独立可执行文件运行，把工作区设为该文件所在目录 | 三种重叠都输出说明并询问 `仍要使用？`，默认不进入；确认后才继续；`python -m` 与 wheel 入口不触发安装目录提示 |
| AC-48 | 字段就地校验 | 输入不存在的版本、不存在的实例、带全角逗号的 `--only`、不存在的仓库路径 | 每项都输出与命令一致的错误并重新提示同一字段；期间不执行任何命令、不写文件 |
| AC-49 | 失败后重试 | 在非空且无快照的目录执行 `checkout`，退出 7 后回车重试并在附加选项补 `--adopt`；另一轮在重试提示输入 `n` | 前者重新收集参数、上次输入作为默认值、补开关后成功且退出码记 0；后者回菜单，退出码保留 7 |
| AC-50 | 菜单非交互与退出码 | 无参数且标准输入为管道执行一次；`menu` 用预置输入执行 `list`、`status`（空目录）、`clean` 并取消确认；再执行 `menu --help` | 无参数输出顶层帮助并退出 0；`menu` 可读管道，读到结束按正常退出；退出码取最后一次子命令；`clean` 取消后目录不变；`menu --help` 退出 0 且不进入菜单 |
| AC-51 | 独立可执行文件退出等待 | 用独立可执行文件在新建控制台（等效双击）中于空目录执行 `status`，回车关闭；再在 cmd 窗口执行同一文件，并以管道执行 `--version` | 前者输出 `按回车退出……`、窗口停留，回车后关闭且退出码仍为 1；cmd 中不出现提示、不阻塞；管道下不等待，`--version` 立即输出 |
| AC-52 | 检出空目录清理与保护 | 合成仓库全量检出后改掉范围外一个文件并预置用户空目录，执行 `checkout <版本> --only textures`；另对同版本执行 `--dry-run`、加 `--force` 的收窄与零匹配范围 | 范围收窄后因移除变空的目录被删除，范围内目录保留；被改动文件仍在且计入跳过；用户文件或非空子目录保留祖先；零匹配时资源目录全部消失、只剩 `.mcasset/`；`--dry-run` 目录与状态不变；`--force` 删除改动文件并清理其空目录；输出计数与提示不变 |
| AC-53 | 遗留空目录一次性扫描 | 构造缺少 `empty_dirs_pruned` 的旧状态，在 `assets/minecraft/` 下放状态未记录的空目录与指向工作区外的 junction，执行检出；再在检出后新建用户空目录并再次检出同版本 | 首次检出清理 `assets/minecraft/` 下的空目录且不进入、不删除 junction 外目录；新状态含 `empty_dirs_pruned: true`；第二次检出不删除新建的用户空目录，且不重写状态 |
| AC-54 | 空目录清理失败分类 | 对非空目录执行清理；再让目录删除抛出权限或占用错误后执行检出 | 非空目录保留且退出码 0；真实删除失败退出码 8，消息给出目录路径、原因与状态未更新的提示，`state.json` 内容不变 |
| AC-55 | 默认进度条与流隔离 | 用可交互 stderr 替身与管道捕获分别执行四个命令的写入、删除、打包与校验；再执行 `checkout` / `export` / `clean --dry-run` 与 `--rebuild` | 终端替身收到带 `\r` 刷新的单行进度，含阶段提示、计数、百分比、字节与 ASCII 填充，结束与失败后清行无残留；管道下无任何进度字符；stdout 与不带进度时逐字一致；预演与纯计算阶段无进度 |
| AC-56 | `--progress` 明细 | 在管道捕获下对四个命令加 `--progress` 执行（含 `verify --total` 与工作区导出），核对 stderr 明细行 | 每阶段有开始行、逐成功项目行与完成行，含阶段提示、计数、百分比、字节、动作与相对路径；顺序稳定、无 `\r`、无跳过/未改动项目；stdout 与摘要不变 |
| AC-57 | 进度失败清理与流保护 | 在写入、删除或 ZIP 写入中途制造失败后运行；再让 stderr 替身写入时抛出 `OSError` 或编码错误 | 业务退出码与错误消息不变，不出现完成行与失败项目行，当前进度行已清除；流错误被静默吞掉，命令结果与文件副作用不变 |
| AC-58 | 进度范围与 verify 阶段 | 对 `checkout` / `export` / `clean` 的预演与重建清单加 `--progress`；对 `verify --total` 混合可读与不可读清单加 `--progress`；对其他命令给出 `--progress` | 预演与纯计算阶段无进度输出；`verify --total` 只为可读清单输出阶段且退出码不变；其他命令按未知参数退出 1 且 stdout 为空 |
| AC-59 | 检出范围记录 | 分别以全量、`--only textures,sounds`、`--exclude sounds`、两者、嵌套 `--only textures/block`、顶层 `sounds.json`、零匹配 `--only nope` 检出并读取 `state.json`；再在 `--dry-run`、一次失败检出后检查；旧状态检出一次 | 各情形的 `scope.only` / `scope.exclude` 为规范化去重排序后的数组且两键都在（全量两个空数组，零匹配保留前缀）；`--dry-run` 与失败检出不改状态；跳过文件与 `--adopt` 不改写声明范围；旧状态首次成功后补写 |
| AC-60 | 状态展示检出范围 | 对全量、仅 `--only`、仅 `--exclude`、两者、旧状态（手工删除 `scope` 字段）的工作区执行 `status`；再令 `scope` 为非法类型执行一次 | 分别输出「检出范围：全部」「检出范围：仅 a、b」「检出范围：全部，排除 a、b」「检出范围：仅 a、b，排除 c、d」「检出范围：未记录」；非法类型退出 11；范围行不截断且 `--all` 不影响；执行前后状态与资源内容、mtime 不变 |
| AC-61 | 大小写不敏感路径匹配 | 在 Windows 或 macOS 默认卷上，检出后把 `assets/minecraft/textures` 改为仅大小写不同的 `Textures`，执行 `diff <版本>` 与再次 `checkout <版本>`；再以仅大小写不同的输出路径、仓库路径与工作区路径验证导出保护与菜单重叠；对照在区分大小写的 Linux 上保持区分 | `diff` 仅工作区有、仅版本有、同名不同均为 0 且不列出差异路径，再次检出新增、更新、移除均为 0，文件与状态 mtime 不变；导出输出路径与目标条目、状态记录、清单缓存或仓库目录仅大小写不同时按重合或仓库内拒绝；菜单对仅大小写不同的工作区与仓库提示重叠；Linux 上大小写不同仍视为不同路径 |

**AC-16 用已知版本对与同索引不短路两条判据**，既不依赖单一「同索引必然零差异」假设，也不依赖外部对照表。

逐条通过记录见 `acceptance-ledger.md`。

## 追溯矩阵

FR 是功能条目索引；NFR 已在「非功能判据」定义，这里只补契约与验收。

| 条目 | 名称 | 契约 | 验收 |
|---|---|---|---|
| FR-01 | 配置仓库 | `contract/commands/cfg.md`、`contract/resolution.md` | AC-01、AC-07 |
| FR-02 | 查询配置 | `contract/commands/cfg.md` | AC-01 |
| FR-03 | 列出可检出对象 | `contract/commands/list.md`、`contract/resolution.md` | AC-01、AC-08 |
| FR-04 | 检出到工作区 | `contract/commands/checkout.md`、`contract/checkout-model.md`、`contract/compatibility.md` | AC-02、AC-06、AC-10、AC-11、AC-52、AC-53、AC-54、AC-59 |
| FR-05 | 增量切换 | `contract/commands/checkout.md`、`contract/checkout-model.md`、`contract/data-model.md` | AC-03、AC-09、AC-12、AC-13、AC-52、AC-53、AC-59 |
| FR-06 | 导出压缩包 | `contract/commands/export.md` | AC-15、AC-26、AC-27、AC-28、AC-29 |
| FR-07 | 差异查询 | `contract/commands/diff.md` | AC-16、AC-30、AC-31、AC-32、AC-33 |
| FR-08 | 引用校验 | `contract/commands/verify.md` | AC-34–AC-36 |
| FR-09 | 状态查询 | `contract/commands/status.md` | AC-37、AC-38、AC-59、AC-60 |
| FR-10 | 清理快照 | `contract/commands/clean.md` | AC-39–AC-41 |
| FR-11 | 交互引导 | `contract/commands/menu.md` | AC-45–AC-50 |
| FR-12 | 实时进度 | `contract/progress.md`、`contract/commands/checkout.md`、`contract/commands/export.md`、`contract/commands/clean.md`、`contract/commands/verify.md` | AC-55–AC-58 |
| NFR-01 | 只读 | `contract/concepts.md`、`contract/README.md` | AC-04 |
| NFR-02 | 离线 | —（无外部依赖） | AC-17 |
| NFR-03 | 幂等 | `contract/data-model.md`、`contract/checkout-model.md` | AC-09、AC-13 |
| NFR-04 | 中断可续 | `contract/checkout-model.md`、`contract/commands/checkout.md` | AC-18 |
| NFR-05 | 性能 | `contract/data-model.md`、`contract/checkout-model.md` | AC-21 |
| NFR-06 | 内存 | —（实现约束，契约不管内部结构） | AC-19 |
| NFR-07 | 错误可读 | `contract/errors.md` | AC-05、AC-14 |
| NFR-08 | 可移植 | `contract/compatibility.md` | AC-11、AC-20、AC-61 |
| NFR-09 | 路径包含 | `contract/compatibility.md`、`contract/checkout-model.md`、`contract/commands/checkout.md`、`contract/commands/clean.md`、`contract/commands/export.md` | AC-25、AC-42 |
| NFR-10 | 输出编码 | `contract/README.md` 的「通用约定」 | AC-44 |
| NFR-11 | 进度隔离 | `contract/progress.md` | AC-55、AC-56、AC-57、AC-58 |
