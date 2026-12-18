# docs/note

开发过程中的「未确定项」记录在这里。

与 `docs/decisions.md` 的「待决策」分工：那里是需要用户拍板的产品选择；这里是开发过程中的疑惑、猜想与待验证想法，写的人先自己推。

## 目录

| 目录 | 放什么 | 命名 |
|---|---|---|
| `Active/` | 尚未解决的问题、疑惑、架构猜想、待验证想法，每条一个文件 | `<slug>.md` |
| `Archive/` | 已解决的条目，按解决日期归档 | `YYYY-MM-DD-<slug>.md` |
| `Rejected/` | 评估后被否决的提案 | `<slug>.md` |

`slug` 用小写英文与连字符，如 `index-fallback-edge-case.md`。三个目录在首次写入时创建。

## 编号与状态

每条 note 有一个全生命周期唯一的编号 `S-xx`（S = scratch）。编号只增不重排，按提出日期先后分配、同日按 slug 字母序；条目归档、否决时编号不变。引用 note 一律用 `S-xx` 而不用文件名——归档改名后引用依然有效。状态取值只有三个，且必须与所在目录一致：

| 状态 | 目录 | 含义 |
|---|---|---|
| `Active` | `Active/` | 未解决 |
| `Archived` | `Archive/` | 已解决，结论写进「结论」 |
| `Rejected` | `Rejected/` | 评估后否决，否决理由写进「结论」 |

## S 编号注册表

新建条目分配下一个未用编号并登记在此；归档/否决只改目录与状态，不动编号。

| 编号 | slug | 标题 |
|---|---|---|
| S-01 | index-field-when-instances-disagree | 同版本多实例的索引解析结果不一致时的 index 口径 |
| S-02 | scan-repo-mismatch | 配置与扫描结果的仓库路径不一致时的行为未定义 |
| S-03 | single-instance-missing-jar | 单实例版本缺 jar 时仍被判为一致 |
| S-04 | unused-plan-refreshed | `Plan.refreshed` 只写不读 |
| S-05 | doc-check-coverage | 文档检查的文件集与引用形式过窄 |
| S-06 | jar-entry-read-failure | jar 条目读失败没有按「跳过并警告」处理 |
| S-07 | state-legacy-record-writeback | 旧格式状态记录写回后无法再次读取 |
| S-08 | structural-check-gaps | 两条结构约束没有对应的自动检查 |
| S-09 | symlink-and-path-containment | 清单路径可以逃出工作区，符号链接会被跟随 |
| S-10 | distribution-form | 构建分发形态与发布前置尚未定 |
| S-11 | build-provenance | 构建来源证明的引入时机未定 |
| S-12 | tag-check-before-push | 发布 tag 的合规检查能否前置到推送前未定 |
| S-13 | acceptance-remaining-batches | 验收台账剩下的两批用例未落地 |
| S-14 | state-scope-for-status | state.json 记录检出范围以支撑 status 展示 |
| S-15 | diff-scope-from-state | diff 工作区范围改用 state.json 记录的检出范围 |
| S-16 | macos-standalone-exe | macOS 独立可执行构建分析 |

## 每个文件的格式

**「已知事实」与「当前猜想」必须分开写**，不得混在同一段里：事实是已用代码、规格条文或实测证实的部分；猜想是尚未验证的判断。混写会让后来者无法判断哪些结论可以直接依赖。

```markdown
# <一句话标题>

- 编号：S-xx
- 状态：Active
- 提出：YYYY-MM-DD
- 关联：FR-xx / AC-xx / S-xx / 规格小节 / 代码路径

## 已知事实

## 当前猜想

## 待验证

## 结论

（解决后填写：结论与依据；被否决则写否决理由）
```

## 维护

- 条目解决后移到 `Archive/`，文件名前缀加解决日期，状态改为 `Archived`，并在「结论」写清依据；不删除，保留判断过程。
- 被否决的提案移到 `Rejected/`，状态改为 `Rejected`，「结论」写明否决理由与替代方案。
- 同一问题反复出现时合并成一条，不新建重复文件。
- 新建条目前先确认它没有和 `decisions.md` 的「待决策」重复；重复的合并到那边，note 只留引用。
