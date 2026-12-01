# jar 条目读失败没有按「跳过并警告」处理

- 编号：S-06
- 状态：Active
- 提出：2026-11-30
- 关联：`src/mcasset/manifest/build.py::build`、`src/mcasset/materialize.py::_write_one`、`src/mcasset/repo/read.py::open_jar`；归档规格 `docs/spec/archive/checkout.md` 的决策 3

## 已知事实

- 归档规格的决策 3 规定：缺源文件（object 缺失、jar 条目读失败）跳过并警告，退出 0；jar 整体不可读才中止 8。
- 清单生成时 `archive.open(...)` 与 `sha1_stream` 没有捕获异常，`BadZipFile`、`zlib.error` 会冒到命令层，按未分类异常退出 1。
- 写入时 `_write_one` 只捕 `OSError`、`BadZipFile`、`EOFError`，同样漏 `zlib.error`。
- 现行契约的检出模型只写「读取条目内容计算 SHA-1」，没有定义单条目失败；退出码 8 的措辞是「个别文件读写失败」。
- 测试只覆盖了「缺 object」（警告并跳过），没有覆盖损坏的 jar 条目。

## 当前猜想

- 截断的下载或磁盘错误会产生可读的 zip 目录、但解压某个条目失败，正好落在这条路径上。
- 按整体失败（8）处理更简单，也不会让一份坏 jar 产出「看起来完整」的清单；跳过则与缺 object 的处置一致。

## 待验证

- 用一个截断的 deflate 条目复现两条路径的异常类型。
- 决定契约口径：单条目失败按 8 中止，还是按「跳过 + 警告 + 0」；定了再补实现与测试。

## 结论

（未解决）
