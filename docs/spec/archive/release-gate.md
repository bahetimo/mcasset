# 发布门禁 实现规格

- 轮次：2026-12-11
- 状态：已实现
- 归档说明：2026-12-11 完成并归档；按写作时点理解，现行规则以 [`AGENTS.md`](../../../AGENTS.md) 的「命令」「版本管理」与 `check/` 下的实现为准。未勾项：STATUS 收口在归档后随任务收尾完成。
- 上位契约：[`AGENTS.md`](../../../AGENTS.md) 的「命令」「版本管理」；[`docs/note/Active/distribution-form.md`](../../note/Active/distribution-form.md) 的「P4 发布门禁的取舍（已定）」；发布判据的正式落点是本规格与 `check/` 下的检查，不涉及 `docs/contract/` 与 `acceptance.md` 的条目
- 定位：把 S-10 里 P4 的取舍细化成可执行、可自检的检查项与编排顺序。不替代契约：产品行为仍以 `contract/` 为准，这里只定义「构建出来的东西对不对」。

## 1. 范围

做：

- `check/gate.py` 新增第五个阶段 `release`，只由打 tag 前或发布 workflow 调用，不进 `push`
- release 阶段内部先跑 `push()`，再构建、判定产物、装进干净环境冒烟
- 纯判定抽到 `check/` 下新增的发布判定模块：wheel 白名单、sdist 黑名单、tag 一致性、两次构建一致、冒烟断言
- 与新模块配套的自检文件：给每条纯判定构造一个必须失败的样本
- 产物固定输出 `dist/`（已在 `.gitignore`），供 P5 的 workflow 上传
- 回写 `AGENTS.md` 命令表、`architecture.md` 的 `check/` 说明、`README.md` 的检查段

不做：

- 不打包独立可执行文件，不验 exe（P8）
- 不签名、不算 SBOM、不查 GitHub Release 是否已有同名 tag（都要外部状态）
- 不承诺 Windows 与 Linux 产出同哈希
- 不上传产物、不生成 `SHA256SUMS.txt`（P5）
- 不改运行期代码，不升版本号

## 2. 数据来源与分层

| 数据 | 来源 | 说明 |
|---|---|---|
| 版本 | `pyproject.toml` 与 `src/mcasset/__init__.py` | 复用 `kit.version_mismatch`，不重写 |
| tag | `git tag --points-at HEAD` 与 `git for-each-ref` 的 objecttype | 只认 annotated tag |
| 工作树 | `git status --porcelain` | 必须为空 |
| wheel / sdist | `uv build --out-dir dist` | 默认行为：先产 sdist，再由 sdist 产 wheel |
| 安装验证 | `uv venv` + `uv pip install --no-index` | `--no-index` 同时断言零运行期依赖 |
| 冒烟结果 | `subprocess.run(..., capture_output=True)` | 退出码与输出都在 Python 里收，不经 shell |

分层：

- 发布判定模块（路径见「6. 实现落点」）只放纯判定与读取产物的函数：输入是条目名、tag 列表、哈希、冒烟结果，输出是违规列表。不做 `git`、不建环境、不构建。
- `gate.py` 只做编排：建目录、调 `uv`、调 `git`、把结果交给判定模块、打印汇总。
- 发布判定自检（路径见「6. 实现落点」）只测判定模块的纯函数，用构造样本，不真构建。
- `check/` 不导入 `src/mcasset`；版本读取走 `kit`，与现有检查一致。

## 3. 本轮决策

| 编号 | 决策 | 理由 |
|---|---|---|
| 1 | `release` 是独立阶段，不进 `push` | 要真构建、真建环境，约 30 秒；日常提交与它无关，只在打 tag 时跑 |
| 2 | release 内部先跑 `push()` | 发布 workflow 只调一条命令，判断落在一处；不让 YAML 拼第二套「发布需要什么」 |
| 3 | 用默认 `uv build`（wheel 由 sdist 构建） | 顺带证明 sdist 是完整的：少一个文件，wheel 就装不起来 |
| 4 | 产物固定落 `dist/`，不引 `--out` | workflow 需要确定路径上传；`dist/` 已忽略，且只清 `mcasset-*` 两个模式 |
| 5 | tag 检查取严：HEAD 上只允许一个 tag，且必须是 `v<version>` 的 annotated tag | 防止旧提交补打新 tag、同版本重打、轻量 tag 漏日期与说明 |
| 6 | 判据拆成纯判定 + 编排，纯判定必须配自检 | 仓库既有规矩：检查没有鉴别力时，全绿等于没检查 |
| 7 | 冒烟在 Python 的 `subprocess` 里收 `returncode` | 实测 PowerShell 管道后 `$LASTEXITCODE` 会读到 0，shell 层断言不可靠 |
| 8 | 安装用 `--no-index` | 把「零运行期依赖」从 `pyproject.toml` 的一句声明变成可断言的检查 |
| 9 | 可复现只比同机的两次构建 | 抓时间戳与条目顺序泄漏；跨平台同哈希要固定一堆 zip 元数据，收益不成比例 |
| 10 | 冒烟用例写成数据表，接受被测可执行文件路径 | P8 的 exe 复用同一组命令，只换被测对象 |

## 4. 行为规格

### 4.1 阶段入口

```text
uv run --no-sync python check/gate.py release
```

- 用 `--no-sync`：普通的 `uv run` 会把 `uv.lock` 的包源改写成镜像，工作树当场变脏，第 1 步就过不去。
- 未知阶段仍打印错误并退出 2，与现有行为一致。
- `_configure_stdio()` 已在 `__main__` 里调用，中文输出不受影响。

### 4.2 执行顺序

| 序 | 步骤 | 失败时 |
|---|---|---|
| 1 | 工作树干净：`git status --porcelain` 为空 | 报「工作树不干净」，退出 1，不再继续 |
| 2 | `push()` 的全部步骤 | 透传其退出码 |
| 3 | 清理 `dist/` 顶层的 `mcasset-*.whl`、`mcasset-*.tar.gz` | 删除失败即报错退出 1 |
| 4 | 构建 A：`uv build --out-dir dist` | 退出码透传 |
| 5 | 构建 B：`uv build --out-dir <临时目录>` | 退出码透传 |
| 6 | 纯判定：两次构建一致、wheel 白名单、sdist 黑名单、版本镜像、tag 一致性 | 汇总违规项到 stderr，退出 1 |
| 7 | 建环境：`uv venv <临时目录>`，`uv pip install --no-index <dist 里的 wheel>` | 汇总 stderr，退出 1 |
| 8 | 冒烟：对安装出的 `mcasset` 入口跑四条用例 | 汇总违规项，退出 1 |
| 9 | 汇总：打印 wheel 文件名与 SHA-256，退出 0 | — |

- 第 1 步先于 `push()`：工作树不干净时构建出的东西不对应任何提交，先报这个比跑 20 秒测试更省时间。
- 第 5 步的临时目录用 `tempfile.TemporaryDirectory()`；第 7 步的 venv 放在同一个临时目录下。
- `uv` 不在 PATH 时报一条带下一步的消息（「需要 uv，见 README 的开发环境」），退出 1；不静默跳过。
- 第 8 步的空目录用例另建一个临时目录，不复用仓库目录。

### 4.3 纯判定规则

**版本镜像**

- `pyproject.toml` 的 `version` 与 `src/mcasset/__init__.py` 的 `__version__` 必须相等。直接调 `kit.version_mismatch`，不复制规则。

**tag 一致性** —— `tag_problems(entries, version)`，`entries` 是 `(name, objecttype)` 列表

| 情形 | 判定 |
|---|---|
| 空列表 | 违规：HEAD 上没有 tag，先打 `v<version>` |
| 多于一项 | 违规：列出现有 tag，HEAD 只允许一个 tag |
| 名字不是 `v<version>` | 违规：写明期望与实际的 tag 名 |
| objecttype 不是 `tag` | 违规：必须是 annotated tag，轻量 tag 不算 |

**wheel 白名单** —— `wheel_problems(names, version)`

- 条目分隔符统一按 `/` 判断；目录条目（以 `/` 结尾）与文件条目同等对待。
- 允许的顶层只有两类：`mcasset/` 与 `mcasset-<version>.dist-info/`。
- `mcasset/` 下不得出现 `__pycache__` 段、`.pyc` 后缀。
- 必须存在包内的 `__init__` 与 `mcasset-<version>.dist-info/METADATA`。
- `mcasset-<version>.dist-info/entry_points.txt` 必须含 `[console_scripts]` 段，且其中 `mcasset` 指向 `mcasset.cli:main`。
- 其他顶层（`tests/`、`check/`、`docs/`、`conftest` 文件、`mcasset-<version>.data/` 等）一律违规。

**sdist 黑名单** —— `sdist_problems(names)`

- 任一路径段命中即违规：`__pycache__`、`.pytest_cache`、`.mypy_cache`、`.ruff_cache`、`.venv`、`build`、`dist`、`ignore`、`.var`。
- 任一文件名为 `.env` 或以 `.pyc` 结尾即违规。
- 必须存在 `pyproject.toml`、`README.md`、`src/mcasset/__init__.py`——少了任何一项，sdist 不可重建。

**两次构建一致** —— `digest_problems(first, second, name)`

- 两个 wheel 的**文件名**与 **SHA-256** 都必须相同。
- 只比 dist 里保留的那份与临时目录那份，不落第二份副本。

**冒烟** —— `smoke_problems(case, code, stdout, stderr)`

| 用例 | 命令 | 退出码 | 必须满足 |
|---|---|---|---|
| 版本 | `mcasset --version` | 0 | stdout 去空白后恰好等于 `mcasset <version>` |
| 帮助与编码 | `mcasset --help`，stdout 重定向到文件 | 0 | 文件按 UTF-8 **严格**解码成功，且含「从本地已安装」 |
| 无参数非终端 | `mcasset`，stdin 给空管道 | 0 | stdout 含 `usage`，不含 `请选择命令`（菜单的提示语；顶层帮助里出现「引导菜单」是正常的） |
| 空目录状态 | `mcasset status`，cwd 是空临时目录 | 1 | stderr 含「不是已检出的工作区」，且含第二行「请先执行」 |

- 所有用例都断言 stdout 与 stderr 不含 `Traceback (most recent call last)`。
- 编码用例必须读原始字节再解码，不能先按文本读——按文本读会掩盖乱码。

### 4.4 输出

- 每条外部命令按现有 `_run` 习惯先打印 `$ <命令>`。
- 通过时末尾打印两行：

```text
发布门禁通过：mcasset-0.1.0-py3-none-any.whl
SHA-256：<64 位十六进制>
```

- 失败时逐条打印违规项到 stderr，前缀 `发布门禁未通过：`，退出 1。

## 5. 需要回写的权威文档

| 文档 | 回写内容 |
|---|---|
| `AGENTS.md` | 「命令」表加 `uv run --no-sync python check/gate.py release` 一行；「版本管理」的提交/推送门禁段落补一句：发布前在 `main` 上跑 release，再打 tag |
| `docs/architecture.md` | `check/` 的说明里把 `gate.py` 的阶段由 `commit / push / ci / commit-msg` 改成含 `release`；补一行发布判定模块 |
| `README.md` | 「提交与推送各有一道门禁」一段补 release 的用途与耗时量级 |
| `docs/note/Active/distribution-form.md` | P4 状态改为已完成并写提交哈希 |
| `docs/STATUS.md` | 任务收口时整体重写 |

`docs/contract/` 与 `docs/acceptance.md` 不动：发布门禁约束的是构建产物，不是产品行为，没有对应的 FR / AC。

## 6. 实现落点

```text
check/release.py（新）          — 纯判定：version / tag / wheel / sdist / digest / smoke；读取 zip 与 dist 条目名的薄封装
check/test_release_self.py（新） — 每条纯判定的失败样本与通过样本
check/gate.py（改）              — 新增 release()：工作树、push、清理 dist、两次构建、判定、venv 安装、冒烟、汇总；main() 的阶段表加 release
AGENTS.md / README.md / docs/architecture.md（改） — 命令表、检查段、阶段列表
docs/note/Active/distribution-form.md（改） — P4 打勾
```

- 新模块不导入 `gate.py`；`gate.py` 导入新模块。
- 构建、`git`、`uv` 的调用只在 `gate.py`，新模块里没有 `subprocess`。
- 新模块的每个判定函数签名固定为「输入 → `list[str]`」，空列表表示通过，与 `check/kit.py` 的既有风格一致。
- 新增代码不碰 `src/`，不影响 250 行上限与分层检查。

## 7. 测试清单

| 编号 | 用例 | 对应 |
|---|---|---|
| T1 | wheel 白名单：合法条目集通过；顶层出现 `tests/`、包内出现 `__pycache__/` 目录条目、包内出现 `.env`、顶层出现 `conftest` 各自报违规 | 4.3 wheel 白名单 |
| T2 | wheel 必备项：缺 `METADATA`、缺 `entry_points.txt`、`entry_points.txt` 里 `mcasset` 指向别的模块，各自报违规 | 4.3 wheel 白名单 |
| T3 | sdist 黑名单：`.env`、`.var/state.json`、`.venv/pyvenv.cfg`、任一 `__pycache__/` 目录条目、`ignore/` 下的条目各自报违规 | 4.3 sdist 黑名单 |
| T4 | sdist 必备项：缺 `pyproject.toml` 或 `src/mcasset/__init__.py` 报违规 | 4.3 sdist 黑名单 |
| T5 | tag：`[("v0.1.0", "tag")]` 通过；空、`v0.2.0`、`0.1.0`、`[("v0.1.0", "commit")]`、两个 tag 各自报违规 | 4.3 tag 一致性 |
| T6 | 两次构建：哈希相同通过；不同报违规；文件名不同也报违规 | 4.3 两次构建一致 |
| T7 | 冒烟断言：退出码不符、缺关键子串、stdout 出现 `Traceback` 三种样本都报违规 | 4.3 冒烟 |
| T8 | 手测：未打 tag 时跑 release，在 tag 一致性处失败且退出 1 | 4.2 第 6 步 |
| T9 | 手测：打临时 annotated tag 后跑 release 全绿，输出含 SHA-256；事后删除该 tag | 4.2 第 9 步 |
| T10 | 手测：工作树改动一个文件后跑 release，第一步即失败，不进入构建 | 4.2 第 1 步 |
| T11 | 结构门禁：新模块无 `subprocess`、`check/` 不导入 `src/mcasset`、`gate.py` 阶段表含 release | `AGENTS.md` 的「约束」 |

本轮不做 T9 的跨平台版本：CI 里由 P5 的 workflow 在 tag 上跑同一条命令，等于每天替人跑。

## 8. 提交拆分

| 顺序 | 提交 | 内容 |
|---|---|---|
| 1 | `feat(release): 增加发布门禁的纯判定与自检` | 新增的发布判定模块与自检文件 |
| 2 | `feat(release): 增加 release 门禁阶段` | `check/gate.py` 的编排与阶段表；`AGENTS.md`、`README.md`、`docs/architecture.md` 同步 |
| 3 | `docs: 收口发布门禁任务` | `STATUS.md`；note S-10 的 P4 打勾；本文件状态改「已实现」并归档 |

- 第 1 个提交只含纯判定与自检，`pytest` 可独立验证，不依赖 `git` 与 `uv`。
- 第 2 个提交才让 `gate.py release` 可跑；文档回写跟随行为变化，不单拆。
- 第 3 个提交按 STATUS 收口规则回填，最后提交只改 STATUS 与本文件。

## 9. 非目标与遗留

- **exe 冒烟**：留到 P8。届时复用 4.3 的冒烟表，把被测路径换成打包产物；wheel 与 exe 的行为差异另立判据（「两份制品行为一致」的 NFR 到那时再定）。
- **`SHA256SUMS.txt`**：属于 P5 的发布 workflow，不在门禁里生成；门禁只打印值，供人核对。
- **跨平台哈希**：不做。若将来要，先固定 zip 的时间戳、权限位与条目顺序，再谈。
- **发布后回查**：门禁不查 Release 是否已发布、附件是否上传成功；那是 P5 的 workflow 事后校验。
- **`uv.lock` 被改写**：本地跑 `uv` 会把包源改成镜像。门禁第 1 步的工作树检查会直接挡下这种脏状态，不特殊处理。
- **PyInstaller 体积与启动**：不是 P4 的判据，仍在 S-10 的「待验证」里。

## 10. 完成判据

- [x] 本规格通过评审并冻结
- [x] 六类判定都有落点：wheel、sdist、tag、两次构建、冒烟在判定模块，版本镜像复用 `kit`
- [x] 自检覆盖 T1–T7（37 条），每条判定都有必须失败的样本
- [x] `check/gate.py release` 按 4.2 的顺序编排，未知阶段仍退出 2
- [x] 未打 tag 时 release 在 tag 判定处失败；打 annotated tag 后全绿并输出 SHA-256
- [x] 工作树不干净时 release 第一步即失败
- [x] `uv run pytest -q`、`check/gate.py commit`、`check/gate.py push` 全绿
- [x] `AGENTS.md`、`README.md`、`docs/architecture.md` 与实现一致
- [x] note S-10 的 P4 标为已完成并写提交哈希
- [ ] `docs/STATUS.md` 收口，本任务改动全部提交
- [x] 本文件状态改「已实现」并归档到 `docs/spec/archive/`
- [x] 版本号未变（发布节点再升）
