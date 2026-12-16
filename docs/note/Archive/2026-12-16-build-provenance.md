# 构建来源证明的引入时机未定

- 编号：S-11
- 状态：Archived
- 提出：2026-12-12
- 关联：R-06、S-10、S-12；`check/package.py`、`docs/note/Active/distribution-form.md`、发布 workflow

## 已知事实

- GitHub 的 artifact attestations 在其现行计划下**只对 public 仓库开放**；private / internal 仓库要用需要 GitHub Enterprise Cloud。依据是 GitHub 官方文档（2026-12-12 查）。
- 本仓库当前是 private，因此 S-10 的 P5 期间**没有**生成 attestation 的能力——这不是取舍，是计划限制。
- attestation 只能在构建时生成；产物已经发布之后无法补签，只能重新构建产物。
- 官方现行写法是 `actions/attest@v4`，需要 `id-token: write` 与 `attestations: write` 两个权限；早期的 `attest-build-provenance` 包裹 action 已不推荐。
- 验证侧是一条命令：`gh attestation verify <文件> --repo <owner>/<repo>`。它做四件事——比对文件摘要、验签、核对签名证书里的仓库与 workflow 身份、查透明日志。
- R-06 已定「要补信任优先做 build provenance，而不是自签名」；P4 与 P8 都把它列为非目标，并推给 P5。
- 两份产物的可复现性不同：wheel 两次构建同哈希，exe 同机连续构建三次得到三个哈希（D-42）。attestation 绑定的是摘要，因此 exe 每重建一次就要重签一次。
- `SHA256SUMS` 与它的信任锚点不同：前者只证明「你下到的文件与清单里那行一致」，能改 Release 的人可以同时改包与清单；后者的签名身份来自 GitHub 的 OIDC，伪造要过透明日志。

## 当前猜想

- 引入节点只有一个可选位置：转 public 的同一节点，且**必须在第一个公开 tag 之前**。晚了就要为已发布的版本重发一次。
- 私有期做它没有意义：既没有外部验证者，也无法在这种仓库上生成。
- immutable releases 与它不是一件事：前者锁住已发布附件不可替换，后者证明附件出自哪次构建。两者可以同时启用，但不能互相替代。
- 对 mcasset 的实际价值有限但不对称：普通用户不会跑验证命令，价值集中在「有人质疑附件被换」这一种场景；成本是一条 step 加两个权限，属于低成本、高上限。
- 若做，两份产物各生成一份 attestation，并在 Release 正文给出验证命令；不写「已验证安全」这类越界断言。
- 它不解决未签名 exe 的 SmartScreen 拦截：那是代码签名与声誉的问题，与构建来源正交。

## 待验证

- 个人账号下的当前计划是否满足 public 仓库的 attestation 要求（Free 档应可用，需实测一次）。
- 转 public 后 `gh attestation verify` 的实际输出与耗时。
- immutable releases 对私有 / 公开仓库与计划的要求。
- draft 期生成的 attestation 在转正后是否仍有效；若无效，生成步骤必须排在转正之后。
- attestation 与 `SHA256SUMS` 同时存在时，Windows 用户最省事的验证路径是哪条。

## 结论

Q-03 已决议为两者都启用（D-63）。公开仓库的发布流程在 draft 上传回查后、转正前为 wheel 与 exe 生成并自检构建来源证明（D-64）；发布说明补充验证命令并区分完整性与来源（D-68）；不可变发布以接口读回为准启用（D-66）；私有期完成全部可做的准备后再转 public，公开后先验证再打首个公开 tag（D-67）。落地规格见 [`docs/spec/archive/release-trust.md`](../../spec/archive/release-trust.md)；需要 public 条件的实测项（个人计划可用性、`gh attestation verify` 输出、draft 期生成的 attestation 转正后是否仍有效、不可变设置的读回）留在该规格的 T3 / T4，2026-12-16 已通过公开仓库验证版本 `v0.2.0` 完成并记录在归档规格中。
