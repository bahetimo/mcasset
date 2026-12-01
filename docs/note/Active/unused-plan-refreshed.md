# `Plan.refreshed` 只写不读

- 编号：S-04
- 状态：Active
- 提出：2026-11-29
- 关联：`src/mcasset/workspace/model.py::Plan`、`src/mcasset/workspace/plan.py::plan`；`tests/test_workspace.py` 的 `test_plan_refreshes_metadata_on_touch`

## 已知事实

- `plan()` 在 `physical` 把记录补齐为新的 `size` / `mtime_ns` 时把 `refreshed` 置 `True`。
- 生产代码没有任何地方读它；只有 `tests/test_workspace.py` 的一条用例断言过。
- 契约禁止预留半成品接口，所以它现在既不是功能，也不是测试夹具。

## 当前猜想

- 它的语义是「本次只刷新了元数据、没有产生文件写入」，原本想给 `status`（FR-09）或调试输出用。
- 在实现 `status` 之前，任何人看到它都应知道：它当前没有读者。

## 待验证

- 实现 `status` 时确认它能否作为「本次未写盘」的统计口径；若不能，直接删除。
- 删除要动 `plan()` 的两处累积、`Plan` 的一个字段与一处测试，不影响外部行为。

## 结论

（未解决）
