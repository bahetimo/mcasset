# 架构

> 行为契约以 `docs/specification.md` 为准，验收以 `docs/requirement.md` 为准。
> 本文解释模块划分、数据流与数据落点，不重复定义命令行为。
> 当前仓库只有骨架：分层与落点已固定，调用链随实现补全。

## 1. 分层

| 模块 | 职责 | 接触仓库 |
|---|---|---|
| `cli.py` 命令层 | 解析参数、组织输出、决定退出码 | 否 |
| `config.py` 全局文件 | 读写 `config.json`、`repo-scan.json` | 否 |
| `manifest.py` 清单层 | 生成与缓存清单，解析版本与索引 | 是（只读） |
| `workspace.py` 工作区层 | 读写 `.mcasset/state.json`，比对差异 | 否 |
| `repo.py` 仓库访问层 | 扫描版本、读索引、读 jar 与 objects | 是（只读） |

**边界**：`repo.py` 是唯一接触仓库的模块，且只允许读操作。任何写入 `.minecraft` 路径的代码都违反 NFR-01。

**依赖方向**：`cli` 调用 `config`、`manifest`、`workspace`；只有 `manifest` 调用 `repo`；`config` 与 `workspace` 不接触仓库。下层不反向引用上层，`manifest` 与 `workspace` 互不依赖。

## 2. 数据落点

| 路径 | 内容 | 生命周期 |
|---|---|---|
| `<MCASSET_HOME>/config.json` | 仓库绝对路径 | 跨目录复用，`cfg` 写入 |
| `<MCASSET_HOME>/repo-scan.json` | 版本、索引、实例与一致性结论 | 每次 `cfg` 覆盖 |
| `<MCASSET_HOME>/manifests/<version>.json` | 清单缓存 | 按 jar 体积与 mtime 失效 |
| `<workspace>/.mcasset/state.json` | 当前快照记录 | 随目录走，删除即放弃增量 |

`MCASSET_HOME` 默认 `%APPDATA%/mcasset`，可被同名环境变量覆盖。

## 3. 数据流

### cfg

`cli` → `repo`（校验结构、扫描 `versions/`、解析索引、比对多实例 jar）→ `config`（写 `config.json` 与 `repo-scan.json`）→ `cli` 渲染摘要与警告。

索引解析失败不阻断扫描：记 `index: null`，该版本仍入库并输出警告。

### list

`cli` → `config`（读 `repo-scan.json`）→ 按「索引 → 版本」自然序排序 → 渲染。不实时扫描仓库。

### checkout

`cli` → `config`（读配置）→ `manifest`（命中缓存则复用，否则经 `repo` 读 jar 与索引生成）→ `workspace`（读状态、按 `stat` 短路判定改动、算出新增/更新/移除/跳过）→ 写文件 → `workspace`（最后原子写状态）。

写入顺序固定为「文件 → 删除 → 状态」，状态最后写，保证中断后不出现「状态说 A、磁盘是半 B」。

## 4. 目录布局

```
src/mcasset/
  __init__.py    版本号镜像
  __main__.py    python -m mcasset
  cli.py         命令层
  config.py      全局文件
  manifest.py    清单层
  repo.py        仓库访问层
  workspace.py   工作区层
  errors.py      退出码与错误类型
tests/
  test_smoke.py  入口与退出码冒烟
docs/
  requirement.md   specification.md   architecture.md   note/
```

## 5. 扩展点

MVP 不实现，但数据模型已留位，避免后续改格式：

| 预留 | 用途 |
|---|---|
| 四处 `schema` 字段 | 格式升级；高版本必须拒绝而非降级（规格 4.5） |
| 清单条目的 `from` | 后续可扩 `mod`（从 mod jar 取） |
| 状态记录的 `repo` | 校验快照与仓库的绑定 |
| 状态记录的 `mtime_ns` | 后续 `status` 可直接统计被修改文件数 |

不预留命令级空壳：`export` / `diff` / `verify` / `status` / `clean` 在实现时才注册入口。

## 6. 现状

| 部分 | 状态 |
|---|---|
| 入口、退出码常量、错误渲染 | 已实现 |
| `cfg` / `list` / `checkout` | 未实现 |
| 仓库扫描、清单生成、检出与增量 | 未实现 |
| 测试 | 仅入口冒烟，合成仓库工厂待建 |
