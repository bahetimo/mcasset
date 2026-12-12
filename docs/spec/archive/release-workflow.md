# 发布流程 实现规格（S-10 的 P5）

- 轮次：2026-12-12
- 状态：已实现
- 归档说明：2026-12-12 实现并归档；按写作时点理解，现行规则以 [`AGENTS.md`](../../../AGENTS.md) 的「版本管理」、`check/` 下的实现与 `.github/workflows/` 为准。未勾项：T9（published 之后重跑被拒）没有实测——要在已发布版本上重跑一次才能验证，留作归档后的手工核对。
- 上位契约：[`AGENTS.md`](../../../AGENTS.md) 的「版本管理」；[`distribution-form.md`](../../note/Active/distribution-form.md) 的「P8 的 CI 形态（已定）」；发布判据的正式落点是 `check/` 下的实现与本文件，不涉及 `docs/contract/` 与 `acceptance.md`
- 定位：把 S-10 的 P5 细化成一条可执行、可复核的 tag 发布流程——触发、编排、校验和清单、附件集合、安装说明、重跑与失败语义。不定义产品行为，也不重复 P4 的产物判据；构建来源证明与 tag 前置检查不入本任务，分别记在 S-11 与 S-12。

## 1. 范围

做：

- `.github/workflows/release.yml`：`push: tags v*` 触发，调用 `exe.yml` 取独立可执行，跑发布门禁，生成校验和清单，建 Release
- 校验和清单的生成模块与自检：格式、编码、条目选择判据
- 发布编排的失败与重跑语义：draft 阶段可覆盖，published 之后不可变
- 发布门禁补一次构建后的工作树复核
- 安装说明随本任务落地：[`README.md`](../../../README.md) 的「快速开始」首位新增 `### 安装` 小节，Release 正文给出完整说明（S-10 的 P6）
- 回写 `AGENTS.md`、`docs/architecture.md`、`docs/decisions.md`、`README.md`、note

不做：

- 不做 provenance、不签名、不生成 SBOM：来源证明的引入时机见 S-11；签名与 SBOM 仍按 R-06 处理
- 不做 tag 的推送前检查：见 S-12。本任务只保证不合规的 tag 在发布阶段被拒
- 不写卸载、升级与故障排查的完整流程，不建验收台账（P7）
- 不评估 PyPI、conda、Scoop、WinGet 等其它渠道
- 不改 `check/gate.py` 的任何既有判据，不新增 `release` 的子阶段
- 不改版本号、不改八条命令与菜单的行为、不动 `docs/contract/` 与 `acceptance.md`

## 2. 数据来源与分层

| 数据 | 来源 | 说明 |
|---|---|---|
| 触发 | `push` 的 tag ref，匹配 `v*` | 只有一种触发；重跑用 GitHub 的 re-run |
| tag 与版本 | `git tag --points-at HEAD`、`git for-each-ref`、`pyproject.toml` | 判据在 `check/release.py`，workflow 不重写 |
| wheel / sdist | `check/gate.py release` 的 `uv build` | 产物落 `dist/`，路径已确定 |
| 独立可执行 | `exe.yml` 的 `workflow_call` 与 `upload-artifact` | 同一 run 内跨 job 取，不重建第二条路径 |
| 校验和 | 本文件新增的生成模块读 `dist/` | 只覆盖真正上传的附件 |
| Release 正文 | tag 的 annotated message 与 workflow 内的一小段固定文本 | 不打 tag 就没法触发，正文因此总有素材 |

分层：

- **workflow 只编排**：认环境、跑命令、串顺序、报错退出。它不判断「这个提交能不能发布」——那由 `check/gate.py release` 一处回答，YAML 里不拼第二套。
- **校验和生成**是纯函数加薄封装：`render(entries)` 由「文件名 + 十六进制」产生文本，`collect(root, patterns)` 返回「每个模式恰好命中一个文件」的结果，两者都可单测。写文件、编码、换行都在这一层定死，不交给 shell。
- **发布后回查**读 GitHub 的附件元数据，只核名字与体积，不下载重算。
- 与 P4、P8 的关系：`release` 负责「产物对不对 + tag 对不对」，`package` 负责「这个提交能不能打包」，本文件只负责「把两者接起来并按顺序发布」。三者不互相调用对方的判据。

## 3. 本轮决策

| 编号 | 决策 | 理由 |
|---|---|---|
| 1 | 只留 `push: tags v*` 一种触发，不加 `workflow_dispatch` | 发布门禁的前置是「HEAD 上恰好一个 `v<版本>` tag」，在 main 上手动触发必然失败；重跑用 re-run 就够了，不需要第二条入口 |
| 2 | `checkout` 同时写 `fetch-depth: 0` 与 `fetch-tags: true` | 两个都要：`fetch-tags` 缺了 `git tag --points-at HEAD` 是空的，tag 判定必假红；`fetch-depth: 0` 缺了 STATUS 收口核对与逐提交 import 都没有历史可查。`fetch-depth: 0` **不能**替代 `fetch-tags`，checkout 的 fetch 带 `--no-tags` |
| 3 | `publish` 跑在 `windows-latest` | 发布冒烟测的是「用户装 wheel 能不能跑」，而目标平台是 Windows；`gate.py release` 在 Linux 上从未运行过，不把未验证路径塞进发布流程 |
| 4 | 校验和清单由 Python 写文件，不用 shell 重定向 | PowerShell 5.1 与 7 的 `>` 编码不同（UTF-16LE / UTF-8NoBOM），runner 升级会静默换编码，`sha256sum -c` 当场失效。编码由生成模块定死才是确定的 |
| 5 | 清单只覆盖真正上传的附件：wheel 与 exe | 清单里出现下载不到的条目等于噪音；sdist 不发，所以不进清单 |
| 6 | 附件不发 sdist | GitHub 已自动提供 Source code 归档；再挂一份 358 KB 的 tar.gz 只会让人在两个"源码"之间选 |
| 7 | 发布走 `draft → 回查 → 转正` 三步 | draft 对普通用户不可见，失败重跑可以覆盖；转正之后不再改动，已下载用户手里的哈希因此稳定 |
| 8 | 重跑语义：draft 存在则删掉重建；Release 已转正则失败 | exe 不可复现（同机重跑哈希就变），因而不可能靠重跑得到同一份附件；把可变窗口限死在 draft 阶段是唯一自洽的做法 |
| 9 | 显式声明 `permissions: contents: write` | 仓库设置的默认令牌权限可能是只读，建 Release 会 403；权限写在工作流上，不依赖仓库设置 |
| 10 | 不做 provenance | 私有仓库在 Free/Pro/Team 计划下不支持 artifact attestations，需要 Enterprise Cloud；引入时机与适用条件记进 S-11，转 public 时再定 |
| 11 | 发布门禁在构建后复核一次工作树 | 现有顺序只在构建前查 `git status`；若 `uv build` 改写 `uv.lock`，脏状态无人发现。一次 `git status` 换掉一个盲点 |
| 12 | 安装说明进本任务：README 一段简短，Release 正文完整 | README 要能让拿到附件的人知道下一步，而 Release 正文是用户唯一会读的分发说明——两轨安装、校验方法与已知限制都写在里面。正文可事后修订，附件不可，所以文档不阻塞发布 |
| 13 | tag 的前置检查不在本任务 | 现状已由发布阶段兜住；前置到推送门禁的形态与成本记进 S-12，落地前不重复实现判据 |

其中 3、6、7、10 属产品取舍，回写 `docs/decisions.md`；12 改动 P6 的范围、13 涉及与 S-12 的分工，只留本文件与 note。

## 4. 行为规格

### 4.1 触发与前提

```text
on: push: tags: ["v*"]
```

- tag 名必须是 `v<pyproject 的 version>`，且是 annotated tag，且 HEAD 上没有第二个 tag——三条都由 `check/release.py` 中的 tag 判据回答，workflow 不预检。代价是 tag 不合规时要跑完构建才失败；换来的是一条命令只有一处判断。
- tag 必须打在「STATUS 已收口」的提交上：`status_closure()` 要求 `docs/STATUS.md` 的「结束后」等于最后触碰 STATUS 的提交或其父提交。落在别的提交上，`gate.py release` 第 2 步就会被挡下。
- 手动触发不留口子：要重跑就 re-run 同一个 tag 的 run。
- `exe` job 通过 `workflow_call` 复用 `exe.yml`；被调用时 `github.sha` 与 `github.ref` 继承调用方，因此构建的是同一个 tag 提交。

### 4.2 执行顺序

| 序 | 步骤 | 失败时 |
|---|---|---|
| 1 | `exe` job：调 `exe.yml`，产出 `mcasset-<版本>-windows-x64.exe` 并上传 artifact | `publish` 不运行，整条流水线红 |
| 2 | `publish`：`checkout`（`fetch-depth: 0` 与 `fetch-tags: true`），再 `git fetch --tags --force` 取回 annotated tag 对象 | 退出 |
| 3 | `setup-uv` 固定 Python 3.10，`uv sync --locked` | 退出 |
| 4 | `uv run --no-sync python check/gate.py release`：工作树、push 全套、两次构建、产物判定、安装冒烟、tag 判定 | 透传退出码，不建 Release |
| 5 | `actions/download-artifact` 取 `mcasset-windows-x64` 到 `dist` | 退出 |
| 6 | 生成校验和清单到 `dist/SHA256SUMS` | 退出，不建 Release |
| 7 | 查 `gh release view <tag>`：draft 则删掉，已转正则失败 | 退出 |
| 8 | `gh release create <tag> --draft --verify-tag --title … --notes-file …` | 退出 |
| 9 | `gh release upload <tag> <wheel> <exe> SHA256SUMS --clobber` | 退出；draft 留着，重跑覆盖 |
| 10 | 回查：附件名集合恰为三项，体积与 `dist/` 里的一致 | 退出；draft 留着 |
| 11 | `gh release edit <tag> --draft=false` | 退出；draft 留着 |
| 12 | 打印版本、附件名、各附件 SHA-256 | 退出 0 |

- 第 4 步在第 5 步之前：`gate.py release` 的 `clean_dist()` 只清 `mcasset-*.whl` 与 `mcasset-*.tar.gz`，现在不匹配 exe，但顺序固定下来，将来清理模式扩了也不会误删已下载的产物。
- 第 2 步的第二次 fetch 不是冗余：`checkout` 在检出确切 SHA 时会用 `+<sha>:refs/tags/<tag>` 补取一次，把本地同名 tag ref 覆盖成直接指向提交的轻量 ref，annotated 对象被甩掉。不补这一步，tag 判据会误报「轻量 tag」，Release 的「变更」段也会退化成提交信息。补取之后判据依然有效——真正的轻量 tag 在远端就是提交，取回来还是提交。
- `exe` 与 `publish` 是 `needs` 关系，不是同 job：独立可执行在 Windows 上构建，发布判定自己也需要 Windows，串行两次 checkout 是刻意接受的成本。
- 第 7 步的删除要带 `--cleanup-tag=false`：draft 重建不能动 tag，tag 是这次发布的身份。
- 第 9 步的 `--clobber` 只对 draft 有意义；第 11 步之后重跑会在第 7 步就被拒，不会走到覆盖。

### 4.3 校验和清单

**条目选择** —— `collect` 的判据：

- 输入是目录与若干 glob 模式；每个模式**必须恰好命中一个文件**，零个或两个都算失败并说明是哪个模式。
- 命中结果按文件名升序排列；同名重复视为失败。
- 只认普通文件；命中目录、符号链接一律失败。

**文本格式** —— `render` 的判据：

```text
<64 位小写十六进制><两个空格><文件名>
```

- 行分隔符固定 `\n`，末行也带一个换行。
- UTF-8 无 BOM。
- 文件名只写基名，不带目录——`sha256sum -c` 在附件所在的目录执行。
- 格式必须能被 GNU `sha256sum -c` 与 `shasum -a 256 -c` 直接解析；这两者口径相同，只是拒绝一个空格，所以用两个空格。

**写文件**：

- 目标路径由参数给出，先写同目录临时文件再替换，避免半份清单被上传。
- 门禁不调用它：P4 的「`SHA256SUMS` 属于 P5」分工不变，门禁只打印 wheel 的 SHA-256 供人核对。

### 4.4 附件集合与正文

- 附件恰好三项：`mcasset-<版本>-py3-none-any.whl`、`mcasset-<版本>-windows-x64.exe`、`SHA256SUMS`。
- 标题 `mcasset <版本>`；`--verify-tag` 保证不会凭空造 tag。
- 正文四段，固定文案由 workflow 里的模板文件提供，末尾拼上 tag 的 annotated message：

```text
## 安装
有 Python 3.10+：pip install mcasset-<版本>-py3-none-any.whl
没有 Python：把 mcasset-<版本>-windows-x64.exe 放进任意目录，双击即用，终端里可直接调用。
装完执行 mcasset --version，输出与文件名里的版本一致即成功。

## 校验
把 SHA256SUMS 与两个附件放在同一目录：Linux 与 Git Bash 执行 sha256sum -c SHA256SUMS；
Windows PowerShell 用 Get-FileHash -Algorithm SHA256 逐个比对，或用 certutil -hashfile。

## 已知限制
exe 未签名，SmartScreen 可能拦下，选「更多信息 → 仍要运行」。
资源全部来自本机已安装的游戏版本，工具不联网、不下载、不写入游戏目录。

## 变更
（tag 的 annotated message）
```

- 「安装」段必须能独立成立：只说前提、步骤与自证，不引用仓库以外的文档。这是 P6 的主体。
- README 的「安装」小节是同一套说法的摘要：放在「快速开始」的第一个子小节，两条路径各一句并注明 Python 前提，细节指回本文后面的命令说明。
- 不写卸载与升级的完整流程：本轮只要「装上能跑」。
- 「已知限制」照 R-06 的口径写，不承诺「不会被拦」。
- 正文不写「已验证全部验收」一类的断言：那是 P7 的事。

### 4.5 发布后回查

- 读 `gh release view <tag> --json assets`，断言：附件名集合恰为三项、每项 `size` 与 `dist/` 里同名文件一致。
- 不下载回来重算哈希：上传链路本身有长度校验，重算 6 MB 换不到新信号；真要验完整性，用带 token 的 `gh release download` 手工做一次（见 4.7）。
- 回查失败就把 draft 留在原地并失败退出：下一次重跑会删掉重建，不会留下半个 Release 给用户。

### 4.6 失败与重跑

| 场景 | 结果 |
|---|---|
| `exe` 失败 | 不进入 `publish`，没有 Release |
| 门禁失败（构建、冒烟、tag、STATUS 收口） | 没有 Release |
| draft 建好后上传或回查失败 | draft 留着；re-run 时第 7 步删掉重建 |
| 已转正之后重跑 | 第 7 步失败并提示「该版本已发布」；不覆盖任何附件 |
| tag 名与版本不符 | 门禁的 tag 判据挡下，没有 Release |

- 允许 re-run 的前提是「同一 tag 提交重新构建」：wheel 字节一致，exe 每次不同。因此清单会随重跑变化，转正后不再重跑正是为了这一点。
- 不提供「删掉 Release 重发」的自动化：那等于改写已发布的东西，要人手动做，且必须先删 Release 再删 tag。

### 4.7 私有期的验收边界

- 仓库当前是 private，Release 附件匿名不可下载。P5 的验收因此只到「带 token 能下、内容与清单一致」。
- 「匿名可下载」与「国内可达性」不进 P5 的完成判据，留到转 public 的节点验证，记在 note 的「待验证」。
- 公开化之前要单独做一次历史与文档的敏感内容扫描：本轮粗扫（`.env`、`.var/`、本机绝对路径、密钥串）零命中，但一次扫描不构成凭据。

## 5. 需要回写的权威文档

| 文档 | 回写内容 |
|---|---|
| `AGENTS.md` | 「命令」表加一行 `git tag -a v<版本> && git push origin v<版本>`；「版本管理」补一句：推 tag 后由 `release.yml` 复核并建 Release，门禁失败则没有 Release |
| `docs/architecture.md` | 「目录布局」的 `check/` 补校验和模块一行；workflow 不进目录树（树里本来就没有 `.github/`） |
| `docs/decisions.md` | 新增四条决策（平台、附件集合、draft 发布、不做 provenance）与一条待决策（转 public 时是否做 attestation、是否启用 immutable releases），编号回写时分配 |
| `docs/note/Active/distribution-form.md` | P5 标为已完成并写提交哈希；P6 标为已完成——安装说明落在 README 新增的安装小节与 Release 正文；「待验证」里删掉已闭合的 `uv build` 与私有状态两条，补「匿名下载」与「国内可达」；结论补一段 P5 的实测值 |
| `docs/note/Active/build-provenance.md` | 新增条目 S-11；登记进 S 编号注册表 |
| `docs/note/Active/tag-check-before-push.md` | 新增条目 S-12；登记进 S 编号注册表 |
| `docs/note/README.md` | 注册表补 S-11、S-12 两行 |
| `README.md` | 「快速开始」首位插入「### 安装」小节（两条路径各一句，注明 Python 前提）；「开发环境」之后补一小段「发布」：两条命令 + 产物在哪 |
| `docs/STATUS.md` | 任务收口时整体重写 |

`docs/contract/` 与 `docs/acceptance.md` 不动：发布流程约束的是构建与分发机制，不是产品行为，没有对应的 FR / AC。

## 6. 实现落点

```text
.github/workflows/release.yml（新）  — push tags v* 触发；exe 走 workflow_call；publish 编排 4.2 的十二步
check/sums.py（新）                  — collect() 与 render() 纯函数、写文件、命令行入口
check/test_sums_self.py（新）         — 格式、编码、条目选择与「恰好一个」的失败样本
check/gate.py（改）                   — 发布阶段末尾补一次工作树复核
README.md（改）                       — 「快速开始」首位加「安装」小节；「开发环境」后加「发布」两条命令
AGENTS.md / docs/architecture.md / docs/decisions.md（改） — 文档回写
docs/note/Active/distribution-form.md（改） — P5、P6 打勾与实测结论
docs/note/Active/build-provenance.md（新） — S-11
docs/note/Active/tag-check-before-push.md（新） — S-12
docs/note/README.md（改）             — 注册表补两行
```

- 生成模块不导入 `src/mcasset`，也不导入 `gate.py`；`check/` 的脚本按目录运行，与 `gate.py` 一致。
- `collect` / `render` 一律「输入 → 结果或违规列表」，空列表表示通过；自检用构造样本，不依赖真实产物。
- workflow 里不出现判据的复写：tag、版本、工作树、产物内容全部交给 `gate.py release`。
- 新增的校验和模块必须在 `docs/architecture.md` 的目录树里加一行，否则 `check/docfacts.py` 会报「目录树缺少」。

## 7. 测试清单

| 编号 | 用例 | 对应 |
|---|---|---|
| T1 | `render`：两个条目的输出按名升序、64 位小写十六进制、两项之间两个空格、行尾 `\n`、末行带换行 | 4.3 文本格式 |
| T2 | `render`：输出编码是 UTF-8 且无 BOM；不含 `\r` | 4.3 文本格式 |
| T3 | `collect`：模式命中一个文件通过；零个报违规并指明模式；两个报违规；命中目录报违规 | 4.3 条目选择 |
| T4 | `collect`：同一文件被两个模式命中时报重复 | 4.3 条目选择 |
| T5 | 写文件：目标路径的父目录不存在时报错；写入不留下临时文件 | 4.3 写文件 |
| T6 | 手测：私有仓库上打 `v0.1.0` 并推 tag，`release.yml` 全绿，Release 为 published，附件恰三项 | 4.2、4.4 |
| T7 | 手测：`gh release download <tag>` 带 token 取三个附件，本地 `sha256sum -c SHA256SUMS` 通过 | 4.3、4.7 |
| T8 | 手测：draft 阶段中断（临时把第 9 步的附件名改错），re-run 后 draft 被删掉重建，最终只有一份 Release | 4.6 |
| T9 | 手测：published 之后 re-run，第 7 步失败并提示已发布，附件未被替换 | 4.6 |
| T10 | 手测：把 tag 打在未收口的提交上推上去，`gate.py release` 在 STATUS 收口处失败，没有 Release | 4.1 |
| T11 | 手测：`gate.py release` 通过后 `git status --porcelain` 为空，说明构建没改写工作树 | 决策 11 |
| T12 | 结构门禁：`check/docfacts.py` 绿（目录树含新模块）；`gate.py commit` 与 `push` 全绿 | `AGENTS.md` 的「约束」 |
| T13 | [`README.md`](../../../README.md) 的「快速开始」里，第一个子小节是 `### 安装`：含 wheel 与 exe 两条路径、Python 3.10+ 前提、`--version` 自证；不在此重复完整校验步骤 | 4.4 |
| T14 | 手测：Release 正文四段齐全，「安装」段能独立照做——按它装一次 wheel 与一次 exe，两条路径都跑出 `mcasset --version` | 4.4 |

## 8. 提交拆分

| 顺序 | 提交 | 内容 |
|---|---|---|
| 1 | `docs: 增加发布流程规格` | 本文件；把触发、顺序、清单格式与重跑语义冻结成可执行条款 |
| 2 | `feat(release): 生成发布校验和清单` | 生成模块与自检；纯函数，`pytest` 可独立验证 |
| 3 | `fix(release): 发布门禁在构建后复核工作树` | 发布阶段末尾补一次复核；实测 `uv build` 的行为记进 note |
| 4 | `ci: 增加 tag 发布流程` | `release.yml`；`AGENTS.md`、`architecture.md`、`decisions.md` 同步 |
| 5 | `docs: 记录发布流程的两处未定项` | 新增 S-11 与 S-12 两条 note，注册表补两行 |
| 6 | `docs: 在 README 补安装说明` | 「快速开始」首位加「安装」小节；「开发环境」后加「发布」两条命令 |
| 7 | `docs: 收口发布流程任务` | `STATUS.md`、本文件归档、note 的 P5 与 P6 打勾 |

- 第 1 个提交只有本文件：方案先落地可追溯，后面每个提交都以冻结后的条款为准。
- 第 2 个提交不含 workflow：清单格式可以脱离 GitHub 单独验，失败面最小。
- 第 3 个提交是门禁的独立修正，与发布编排无关，单独提交才能在出问题时单独回滚。
- 第 4 个提交才让 tag 真正能发布；行为相关的文档（`AGENTS.md`、分层与决策）跟随它，不单拆。
- 第 5 个提交也可以并进第 4 个；单独列的理由是 note 记的是未定项——S-12 将来落地时要回滚的是 note 与那条检查，不该牵连整个 workflow。
- 第 6 个提交是用户可见的入口，与发布机制无关，单独成笔才能在文案出问题时单独改。
- 第 7 个提交按 STATUS 收口规则回填，最后只改 STATUS、本文件与 note。

## 9. 非目标与遗留

- **provenance 与 immutable releases**：见 S-11。attestation 只能在构建时生成，事后补不上，所以转 public 的节点必须先定它再打第一个公开 tag。
- **tag 的推送前检查**：见 S-12。本任务只保证不合规的 tag 在发布阶段被拒；前置到推送门禁的形态与成本在 S-12 里推。
- **匿名下载与国内可达性**：转 public 后手工验一次；`curl -I` 看状态码只能证明可达，不能证明稳定。
- **签名与公证**：不做。SmartScreen 拦截按 R-06 处理，缓解靠 Release 正文的「已知限制」一段。
- **wheel 在 Linux 上的发布冒烟**：`gate.py release` 目前只在 Windows 跑过。要覆盖得再加一个 job，收益是 Linux 用户的安装路径；本轮不做，记在 note 的「待验证」。
- **artifact 保留期**：默认 90 天，Release 附件永久。因此失败后的补救只能是重跑，不能"过几天再去拿 artifact"——这也是 draft 方案的理由之一。
- **卸载与升级的完整流程**：本轮不做。`pip uninstall` 与「删掉 exe」已够用，写多了反而增加与实现不一致的面积；P7 之后按反馈补。

## 10. 完成判据

- [x] 本规格通过评审并冻结
- [x] 校验和模块与自检落地，T1–T5 有对应用例，`pytest -q` 全绿
- [x] `release.yml` 按 4.2 的十二步编排，触发只有 `push: tags v*`
- [x] 门禁在构建后复核工作树，且实测记录写进 note
- [x] 私有仓库上跑通：`v0.1.1` 由流水线发布（附件三项、回查通过、转正），`v0.1.0` 因首次推 tag 暴露的 tag 判定缺陷由同一提交的产物手工补发
- [x] 带 token 下载后 `sha256sum -c SHA256SUMS` 通过（对 `v0.1.0` 的三个附件实测）
- [ ] published 之后重跑被拒，附件未被替换（T9）
- [x] [`README.md`](../../../README.md) 的「快速开始」首位出现 `### 安装` 小节，两条路径与 Python 前提齐全（T13）
- [x] Release 正文四段齐全，「安装」段可独立照做（T14；`v0.1.1` 的正文由模板生成）
- [x] S-11、S-12 已登记，注册表与 note 文件一一对应
- [x] `gate.py commit` 全绿，`check/docfacts.py` 的目录树同步
- [x] `AGENTS.md`、`README.md`、`architecture.md`、`decisions.md`、note 与实现一致
- [x] 版本号只在发布节点变动：`v0.1.1` 升了一次，此前各笔提交未动版本
- [x] `docs/STATUS.md` 收口，tag 打在收口提交上
