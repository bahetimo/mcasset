# `Plan.refreshed` 只写不读

**现状**：`workspace/model.py` 的 `Plan.refreshed` 在 `plan()` 里被置位（`_physical` 回写了
`size` / `mtime_ns` 时置 `True`），但生产代码里没有任何地方读它——只有
`tests/test_workspace.py` 的 `test_plan_refreshes_metadata_only` 断言过。

**为什么当初留着**：它的语义是「本次只刷新了元数据，没有产生文件写入」，本来想给
`status` 或调试输出用。但契约禁止「预留半成品接口」，所以它现在既不是功能也不是测试夹具。

**为什么不本轮删**：删它要动 `plan()` 的两处累积、`Plan` 的一个字段与一处测试，
与本轮「外部行为逐字不变」的判据无关，属于顺手改。按最小改动原则留给需要它的时候。

**什么时候处理**：实现 FR-09 `status` 时定去留——那时它要么成为「本次未写盘」的统计口径，
要么直接删掉。在实现 `status` 之前，任何人看到它都应知道：它当前没有读者。
