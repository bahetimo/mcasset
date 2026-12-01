# 旧格式状态记录写回后无法再次读取

- 编号：S-07
- 状态：Active
- 提出：2026-11-30
- 关联：`docs/contract/data-model.md` 的「schema 兼容规则」「工作区状态」；`src/mcasset/workspace/store.py::save_state`、`src/mcasset/workspace/store.py::load_state`、`src/mcasset/workspace/judge.py::physical`

## 已知事实

- 契约允许 `state.json` 的 `files` 值是字符串（只记哈希），读取时按「改动判定」第 5 步处理：哈希一致就就地补齐为对象，不一致判为「已改动」。
- `load_state` 的 `_load_record` 接受字符串，得到 `size` / `mtime_ns` 为 `None` 的记录。
- 文件被改动且未加 `--force` 时归「跳过」；`next_state` 原样保留这条记录，`save_state` 把它写成 `{"hash": ..., "size": null, "mtime_ns": null}`。
- 实测：写回后立刻 `load_state`，报「条目 a 的 size 缺失或不是整数」，退出码 11。触发条件是「字符串记录 + 该文件被改动 + 本次未 `--force`」，与目标集合是否包含它无关。
- 当前版本只写对象形式，所以新检出的快照不会遇到；只有读到旧版工具写下的字符串记录才可能触发。

## 当前猜想

- 这是「读旧格式」与「写新格式」不对称：读的时候接受字符串，写的时候只写对象，缺值就落成 null。
- 不能靠「回写时补上 `size` / `mtime_ns`」来修：下次 `stat` 短路会认为元数据一致，把内容已经变化的文件判成「未改动」，等于放行覆盖或删除。

## 待验证

- 确认是否有发布版写过字符串记录（查 git 历史与发布产物）；没有的话，风险只存在于手工构造的文件。
- 两种表示选一个：写回时保持字符串形式，或允许对象里的 `size` / `mtime_ns` 为 null 并让 `load_state` 接受；两者都必须保留旧哈希。
- 补一条往返测试：字符串记录 → 修改文件 → 检出（跳过）→ 重新读取。

## 结论

（未解决）
