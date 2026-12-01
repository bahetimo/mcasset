# 单实例版本缺 jar 时仍被判为一致

- 编号：S-03
- 状态：Active
- 提出：2026-11-28
- 关联：FR-03 / 规格 5.5 / 代码 `src/mcasset/repo/scan.py::_consistency`、`src/mcasset/repo/model.py::VersionRecord`

## 已知事实

- 5.5 第 1 步规定「该版本只有一个实例 → 视为一致」，这一步不看 jar 是否存在。
- `_consistency` 对单实例直接返回 `(True, None)`；扫描结果中该版本 `consistent: true`、`jar_size: 0`，`jar_path` 指向不存在的文件。
- `cfg` 的一致性摘要只列多实例版本，因此单实例缺 jar 在 `cfg` 输出中不可见。
- `list` 只把「索引为 `null`」标为不可检出，不看 jar。
- FR-03 的措辞是「列出所有可检出的版本」。

## 当前猜想

- 真实仓库里可能出现版本目录只有 json、jar 未下载完（启动器中断、手工拷贝）的情况。
- 这种版本在 `list` 中与正常版本无法区分，直到 `checkout` 才失败。

## 待验证

- 在多份真实仓库上统计 `jar_size == 0` 或 jar 缺失的版本，确认是否常见。
- 若要修，需先定义「可检出」是否包含 jar；这会改 5.5 第 1 步与 `cfg` 摘要，不属 `list` 本轮范围。

## 结论

（未解决）
