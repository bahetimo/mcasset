# 发布信任加固 实现规格（Q-03 / S-11）

- 轮次：2026-12-16
- 状态：已实现
- 上位契约：无产品行为契约变化，验收以 [`docs/acceptance.md`](../../acceptance.md) 为准；发布流程沿用 [`docs/spec/archive/release-workflow.md`](release-workflow.md) 与 [`docs/decisions.md`](../../decisions.md) 的 D-45、D-46、D-47
- 定位：为 Q-03 拍板「构建来源证明与不可变发布两者都启用」落成可执行的规格——确定启用对象、工作流改动、顺序、验证方式与需要回写的文档；不讨论 1.0.0 的版本号、时点与转公本身的安排。
- 归档说明：2026-12-16 完成并归档；正文按写作时点理解，现行发布规则见 `.github/workflows/release.yml`、`.github/release-notes.md` 与 `check/release.py`。T3 以公开仓库首个验证版本 `v0.2.0` 的发布流水线与转正后复验完成，实测记录见第 7 节；无未勾项。

## 1. 范围

做：

- 在 `release.yml` 的发布流程中，为最终上传到 Release 的 wheel 与 Windows 单文件各生成一份 GitHub artifact attestation；两者使用同一份已通过门禁、已计算校验和、已上传到 draft 的文件。
- 生成后、转正前在流水线内用 `gh attestation verify` 自检，确保 attestation 已写入仓库的 attestation 存储且可验证；验证失败则不转正。
- 在仓库设置中启用 immutable releases，并以接口读回确认启用状态；启用后已发布版本的 tag 与附件不可修改、不可删除，自动生成 release attestation。
- 在发布说明的「校验」一节补充构建来源证明的验证命令与适用边界；保留 `SHA256SUMS` 的完整性校验地位。
- 解决 Q-03、归档 S-11，并同步相关决策、风险与发布文档。

不做：

- 不讨论、不修改 1.0.0 的版本号、tag 名称、发布时点与转公安排；本规格只处理 S-11 与 Q-03 涉及的能力与文档。
- 不做代码签名、公证、SBOM 或自签名；R-06 的 SmartScreen 拦截不由构建来源证明解决。
- 不为 `SHA256SUMS` 生成 attestation；不签名校验和清单。
- 不把 `gh attestation verify` 写进 `gate.py release` 的本地门禁：本地与私有仓库阶段没有 attestation 可验，验证发生在公开后的流水线与用户侧。
- 不改变 wheel 的可复现判据、exe 的「不参与字节复现」口径（D-42）与两项附件的命名。
- 不改变 draft → 回查 → 转正的既有流程与失败语义（D-46）；不可变发布只把「转正后不改动」从流程约定变成平台约束。
- 不引入第三方 action 或额外构建路径；不把 attestation 生成放到 `exe.yml` 的定时构建或 PR 流程里。

## 2. 数据来源与分层

### 产物与生成位置

- 被签名的对象是 `dist/` 下最终上传的两个附件：`mcasset-<版本>-py3-none-any.whl` 与 `mcasset-<版本>-windows-x64.exe`。`SHA256SUMS`、sdist（不发）都不签名。
- wheel 来自 `gate.py release` 的构建并留在 `dist/`；exe 来自 `exe.yml` 的 `workflow_call` 产物，经 `download-artifact` 下载到 `dist/`。两者在「生成校验和清单」之后已经确定，后续步骤只读它们。
- attestation 在 `release.yml` 的 `publish` job 中生成，不新增 job：exe 的构建与上传已经在该 workflow run 内完成，attestation 记录的仓库、workflow、提交与运行身份都落在同一次 tag 触发的 run 上。
- 生成步骤放在「回查附件」之后、「转正」之前：此时 draft 已包含两份最终附件，签名对象与已上传对象一致；此时尚未转正，失败只留下 draft，不产生不可变的已发布版本。

### 权限与触发边界

- `publish` job 增加 `id-token: write` 与 `attestations: write` 两个 job 级权限；`contents: write` 保持 workflow 顶层既有声明不动。权限只加在需要生成 attestation 的步骤所在 job，不扩散到 `exe` job 或其它 workflow。
- 生成与验证步骤以仓库可见性为条件：仅当触发事件的仓库为 public 时执行；私有仓库期间跳过这两步，保留现有发布行为。这样私有期误推 tag 不会因计划限制而失败，也无需为此维护两套 workflow。
- `actions/attest` 使用 `v4`；与仓库现有 action 引用风格一致。两份产物分两次调用，每次只提交一个 `subject-path`，使每次生成的 subject 与文件一一对应，失败时能指出是哪一项。

### 不可变发布

- 不可变发布是仓库级设置，不是 workflow 步骤：在仓库 Settings 的 Releases 区域启用，并记录启用的时间与读回结果。
- 读回入口为 `GET /repos/bahetimo/mcasset/immutable-releases`，返回 `enabled: true` 才算已启用；没有读回或读回失败不得记为已启用。
- 该设置只对启用后新发布的 release 生效，已发布的 `v0.1.1` 不受追溯影响；draft 仍可按现有流程删除、重建与重复上传，转正后冻结。

## 3. 本轮决策

| 编号 | 决策 | 理由 |
|---|---|---|
| 1 | Q-03 决议为两者都启用：artifact attestations 与 immutable releases 同时启用 | 两者正交；attestation 证明附件出自哪次构建，不可变发布阻止已发布附件被替换。两者都只能在转公后首次公开发布前生效，事后再补需要对已发布版本重新构建，现在一次做完成本最低 |
| 2 | attestation 只覆盖 wheel 与 exe 两份可下载附件 | 这两份是用户实际执行的文件；`SHA256SUMS` 是同一 Release 内的辅助清单，签名它不增加可下载文件的来源保证，反而增加验证面 |
| 3 | attestation 在 `publish` job 的 draft 上传完成、回查通过之后生成，转正之前自检 | 签名对象与已上传对象必须是同一份文件；draft 阶段可重跑且尚未冻结，失败不会产生不可变的已发布版本；自检把「attestation 是否真的可验证」提前到转正前失败，避免发布后才发现 |
| 4 | 生成与自检步骤只在仓库为 public 时执行 | artifact attestations 在私有仓库/个人账号下不可用；跳过而不是失败让私有期的流程保持现状，公开后自动生效，不需要两套发布路径 |
| 5 | 流水线内自检与用户侧验证使用同一条命令 `gh attestation verify <文件> --repo bahetimo/mcasset` | 判断落在一处，流水线验证的就是文档写给用户的用法；不为自检另写一套解析逻辑 |
| 6 | 发布说明「校验」区分完整性与来源两件事，并保留两行验证命令 | `SHA256SUMS` 只能说明文件没坏；attestation 才能回答由谁构建。只写事实与命令，不写「已验证安全」这类越界断言 |
| 7 | 不可变发布先尝试在私有期启用；不可用则转公后、首次公开发布前启用，两种路径都以接口读回为准 | 该设置只对未来的 release 生效，越早启用越能覆盖首个公开版本；私有期是否可见取决于账号与计划，必须实测读回，不凭猜测记录 |
| 8 | 先完成所有私有期可做的准备，再转公；转公后先验证再打首个公开 tag，不为了测试提前转公 | 需要 public 才能验证的只有 attestation 的生成与验证本身，其余改动（workflow、说明、决策、归档）都不依赖 public。提前转公不会让准备更早完成，反而把尚未验证的状态暴露出去；转公后、首个公开 tag 前仍可修改并验证，补做成本相同 |
| 9 | 不把验证加入 `gate.py release` 或普通推送门禁 | 本地未转公时无法验证，转公后 CI 已有自检步骤；放进本地门禁只会制造「本地必红或静默跳过」的二选一 |
| 10 | 本轮不扩展 `exe.yml` 与定时构建 | 定时构建只回答「这个提交能不能打包」，与发布信任无关；在发布流水线签发一次即可 |

## 4. 行为规格

### `release.yml` 的步骤顺序

`publish` job 在现有步骤之间插入两步，顺序固定为：

1. 建 draft Release
2. 上传附件（wheel、exe、`SHA256SUMS`）
3. 回查附件（名字与体积）
4. **生成 wheel attestation**（仅 public）
5. **生成 exe attestation**（仅 public）
6. **验证两份 attestation**（仅 public）
7. 转正

- 第 4、5 步输入分别是 `dist/mcasset-*-py3-none-any.whl` 与 `dist/mcasset-*-windows-x64.exe` 的确切路径，不使用通配后的多文件集合；两份文件各必须恰好一份，与「上传附件」步骤的计数判定一致。
- 第 6 步对两份文件分别运行 `gh attestation verify <文件> --repo bahetimo/mcasset`，任一份非零退出即让 job 失败，Release 停在 draft；`GH_TOKEN` 使用 `${{ github.token }}`。
- 三个新步骤都有与仓库可见性一致的条件；私有仓库期间它们不执行、不报错，其余步骤行为与现状完全相同。
- 生成失败、验证失败或步骤被跳过时，转正步骤是否执行的判定不变：只有前面全部步骤成功才转正。失败后的重跑按现有规则处理 draft：重跑会重建 draft 并重新上传，attestation 也基于重跑得到的文件重新生成。
- 不修改 `SHA256SUMS` 的生成方式与内容；attestation 不改变 `dist/` 中的任何文件。

### 不可变发布与现有流程的配合

- 仓库启用不可变发布后，既有流程保持不变：建 draft、上传、回查、失败重建 draft 都发生在转正前，不受冻结影响。
- 转正成功后，该版本的 tag 与附件被锁定；现有 workflow 对已转正版本重跑时本来就在「建 draft Release」步骤拒绝覆盖，这一失败行为保持并继续成立。
- 转正时 GitHub 自动生成 release attestation（记录 tag、提交与附件），不需要 workflow 额外步骤；本规格只要求启用设置与读回，不解析该记录的内容。
- 若私有期无法启用该设置，则在转公后立即启用并读回；启用完成前不得打首个公开 tag。

### 发布说明的验证说明

- `.github/release-notes.md` 的「校验」一节保留现有两条哈希核对命令，在其后补一段说明：校验和只回答文件是否损坏；构建来源证明回答文件是否出自本仓库的发布流水线。
- 给出两份文件各自的验证命令（`gh attestation verify <文件> --repo bahetimo/mcasset`），说明需要安装 GitHub CLI 并联网；不声称所有用户都必须执行，也不声称附件「已验证安全」。
- 说明不可变发布只锁住已发布附件，不改变下载方式与安装步骤；不把构建来源证明与 exe 未签名的 SmartScreen 提示混为一谈，该提示仍在「已知限制」中保留。

### 文档与记录更新

- `docs/decisions.md`：Q-03 状态改为已决议，写明「两者都启用」并指向本轮新增决策编号；新增决策记录本次取舍（新增编号在回写时按只增不重排分配）；D-47 保持原文，补注其适用阶段已被 Q-03 的决议取代；R-06 的缓解措施注明构建来源证明不解决 SmartScreen 拦截。
- `docs/note/Active/build-provenance.md`：填入实测结果、结论与依据，状态改为 `Archived`，移动到 `docs/note/Archive/2026-12-16-build-provenance.md`；`docs/note/README.md` 的注册表只需保持 S-11 的编号与 slug 不变，不改标题与编号。
- [`README.md`](../../../README.md) 的「发布」小节与 `docs/note/Active/distribution-form.md` 的相关表述同步为：公开仓库发布时会生成构建来源证明并启用不可变发布；私有期行为不变。
- 本规格不新增验收项；若回写时发现验收清单需要同步，按只增不重排处理并记录理由。

## 5. 需要回写的权威文档

| 文档 | 回写内容 |
|---|---|
| [`docs/decisions.md`](../../decisions.md) | Q-03 改为已决议并写明两者都启用；新增本轮决策编号；D-47 补注适用阶段；R-06 注明 provenance 与 SmartScreen 正交 |
| [`docs/note/Archive/2026-12-16-build-provenance.md`](../../note/Archive/2026-12-16-build-provenance.md) | 由 `Active/build-provenance.md` 归档：补结论、状态改 `Archived` |
| [`.github/release-notes.md`](../../../.github/release-notes.md) | 「校验」一节补构建来源证明的说明与 `gh attestation verify` 命令；「已知限制」保持未签名 exe 提示 |
| [`.github/workflows/release.yml`](../../../.github/workflows/release.yml) | `publish` job 增加权限与三个公开仓库才执行的步骤，顺序见行为规格 |
| [`README.md`](../../../README.md) | 「发布」小节的发布流程补构建来源证明与不可变发布一句 |
| [`docs/note/Active/distribution-form.md`](../../note/Active/distribution-form.md) | 结论与相关取舍处同步 Q-03 决议结果 |

仓库设置（不进 git）：启用 immutable releases，并以接口读回确认。

## 6. 实现落点

| 文件 | 内容 |
|---|---|
| `.github/workflows/release.yml` | `publish` job 增加 `id-token: write`、`attestations: write`；在「回查附件」与「转正」之间增加两个 `actions/attest@v4` 生成步骤与一个 `gh attestation verify` 自检步骤，均带 public 条件 |
| `.github/release-notes.md` | 改写「校验」一节，区分完整性与构建来源，给出验证命令与前提 |
| `docs/decisions.md` | Q-03 状态与决议、新增决策、D-47 与 R-06 补注 |
| `docs/note/Archive/2026-12-16-build-provenance.md` | 由 `Active/build-provenance.md` 归档并补完「结论」 |
| `docs/note/README.md` | 若归档后条目路径变化需要说明，只在注册表以外同步；编号与 slug 不动 |
| `README.md` | 「发布」小节同步 |
| `docs/note/Active/distribution-form.md` | 结论与 Q-03 相关表述同步 |

## 7. 测试清单

| 编号 | 验证 | 方式 |
|---|---|---|
| T1 | `release.yml` 的 `publish` job 具备所需权限，三个新步骤位于「回查附件」与「转正」之间，且只在 public 仓库执行；步骤引用的路径与现有产物命名一致 | 读 workflow 与 `git diff` 核对；本地跑 `gate.py commit` / `push` 确认既有检查不回归 |
| T2 | 私有仓库期间发布流程行为不变：新步骤被跳过，不因缺少 attestation 权限或不可用的服务而失败 | 转公前无法真实运行 tag 触发；以 workflow 条件与 YAML 结构核对为主，若私有期有测试 tag 则实际观察跳过分支 |
| T3 | 公开后首个 draft 中，两份产物的 attestation 生成成功，`gh attestation verify` 自检通过且输出包含仓库、workflow 与提交身份；转正后再次执行验证仍通过 | 转公后、首个公开版本转正前检查 draft 流水线日志与 `gh attestation verify` 实测输出；转正后复测一次并记录 |
| T4 | 不可变发布启用状态可读回为 `enabled: true`；转正后的 release 显示为不可变，对 tag 或附件的修改/删除被拒绝；已发布的 `v0.1.1` 不受影响 | 启用时调用 `GET /repos/bahetimo/mcasset/immutable-releases` 记录结果，首个公开版本转正后核对 |
| T5 | 发布说明中的验证命令可直接照抄执行，前提说明完整；`docs/decisions.md` 的 Q-03 已决议、S-11 归档后文档检查全绿 | 本地按命令演练一次；运行 `uv run pytest check -q` 确认文档与格式检查通过 |
| T6 | 失败语义：attestation 生成或自检失败时 Release 停在 draft、不转正；重跑按现有规则重建 draft 并重新生成 attestation | 公开后通过一次受控失败或审阅步骤顺序确认；不为此故意破坏已发布版本 |

### 实测记录（2026-12-16）

- 验证版本：公开仓库首个 tag `v0.2.0`（提交 `4e13de73a23b110ef3439ec647fe4b2f88f0688b`）；发布门禁只接受 `X.Y.Z` 版本号，因此验证版本用 `0.2.0`。
- T2 / T6：私有期跳过分支按 workflow 条件与 YAML 结构核对确认；三个 attestation 步骤位于回查附件之后、转正之前，前序任一步失败不会执行转正。
- T3：`release.yml` run `49791806381` 成功，`生成 wheel 来源证明`、`生成 exe 来源证明`、`验证来源证明` 均通过后转正；转正后对两份附件分别执行 `gh attestation verify <文件> --repo bahetimo/mcasset` 均退出 0，输出含仓库 `bahetimo/mcasset`、workflow `release`、ref `refs/tags/v0.2.0`、提交 `4e13de73a23b110ef3439ec647fe4b2f88f0688b`，签名时仓库可见性为 `public`；两次验证耗时在数十秒内完成。
- T4：`GET /repos/bahetimo/mcasset/immutable-releases` 读回 `enabled: true`、`enforced_by_owner: false`；`v0.2.0` Release 元数据 `immutable: true`、`draft: false`、`prerelease: false`；旧 `v0.1.1` 仍为 `immutable: false`，未被追溯锁定。
- 附件校验与匿名下载：`SHA256SUMS` 与两份下载文件哈希一致；无 token 请求 `v0.2.0` 附件 URL 返回 200。

## 8. 提交拆分

1. `docs: 决议 Q-03 并归档构建来源证明事项`：更新 `decisions.md`、归档 `build-provenance.md`、同步 `distribution-form.md` 与 `README.md`；新增本规格。
2. `ci: 发布流程生成并自检构建来源证明`：修改 `.github/workflows/release.yml` 的权限与步骤。
3. `docs: 发布说明补充构建来源验证`：修改 `.github/release-notes.md`。

仓库设置变更不进提交；启用时间与读回结果写进决策或归档记录。

## 9. 非目标与遗留

- 不处理 1.0.0 的发布时点与转公安排，这些属于后续单独讨论。
- 不解决 R-06 的未签名 exe 被 SmartScreen 拦截：构建来源证明证明构建身份，不建立代码签名声誉。
- 不做代码签名、公证、SBOM 与可复现的 exe 构建。
- 不把 attestation 扩展到 `SHA256SUMS`、sdist 或其它分支产物。
- 公开后 `gh attestation verify` 的实际输出、耗时与离线验证方式只在 T3 实测记录，不预设输出文案。
- 是否在转公前用临时公开仓库预演 attestation 步骤，属于执行选择，不在本规格固定；无论采用与否，转公后、首个公开 tag 前都必须完成 T3 的验证。

## 10. 完成判据

- [x] `.github/workflows/release.yml` 已按行为规格加入权限、两个生成步骤与一个自检步骤，私有仓库下跳过且不影响既有流程
- [x] `.github/release-notes.md` 已区分完整性与构建来源并给出验证命令
- [x] `docs/decisions.md` 的 Q-03 已改为已决议，新增决策已登记，D-47 与 R-06 已补注
- [x] `docs/note/Active/build-provenance.md` 已填写结论并归档到 `docs/note/Archive/2026-12-16-build-provenance.md`
- [x] `README.md` 与 `docs/note/Active/distribution-form.md` 的发布表述已同步
- [x] 私有期可做的准备全部完成后再转公；转公后、首个公开 tag 前完成 T3 与 T4 的验证并记录结果
- [x] `uv run pytest check -q` 与 `gate.py commit` / `push` 通过
