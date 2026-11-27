# 任务状态

> 只保留**最新一次任务**的快照；每次任务结束时整体重写，不累积历史。
> **任务以「当前任务的改动全部提交」为结束标志**，因此「结束后」描述的是提交之后的状态。
> 历史变更看 `git log`，未解决的问题进 `docs/note/`。

## 任务

- 目标：T1（收窄）——合成仓库工厂 + 横切层（paths / config）+ `cfg` 最小闭环
- 分支：`main`
- 时间：2026-11-27 13:38 → 14:05

## 开始前

- HEAD：`c2689b3 docs: 重组 AGENTS.md 并补充架构、笔记与任务状态规范`
- 工作区：干净，无未提交改动
- 测试：`uv run pytest -q` → 3 passed

## 变更说明

| 文件 | 变更 |
|---|---|
| `src/mcasset/paths.py` | 新增：绝对路径 + 正斜杠规范化；超 240 字符自动加 `\\?\` 前缀；原子 JSON 写入；流式 SHA-1 |
| `src/mcasset/config.py` | 实现：`MCASSET_HOME` 解析、`config.json` / `repo-scan.json` 读写、schema 过高 → 10、JSON 损坏 → 11 |
| `src/mcasset/repo.py` | 实现：结构校验（2 / 3）、5.1 版本号来源优先级、5.2 第 1 级索引、5.4 实例排序、5.5 一致性（含内容哈希） |
| `src/mcasset/cli.py` | 实现 `cfg` 子命令；argparse 报错中文化；未分类异常 → 1 且无堆栈 |
| `tests/helpers/repo_factory.py` | 新增：合成仓库工厂（jar 用 `ZIP_STORED` + 固定时间戳，保证等长不同内容的体积相同） |
| `tests/test_config.py`、`tests/test_repo.py`、`tests/test_cli_cfg.py` | 新增 40 项测试 |
| `AGENTS.md`、`docs/architecture.md` | 同步目录树、依赖方向与现状 |

## 结束后

- HEAD：本文件所在提交，短哈希用 `git log -1 --format=%h -- docs/STATUS.md` 取得
- 工作区：干净，任务改动全部提交
- 测试：`uv run pytest -q` → 43 passed
- 真实仓库冒烟（`D:/BHTM/game/SCC/.minecraft`，`MCASSET_HOME` 指向临时目录）：
  - `cfg` 退出码 0：15 个游戏版本、12 个资源索引，6 个多实例版本全部一致，耗时 1.2 秒
  - 只读校验：`versions/` 两层共 305 个文件的（路径, 体积, mtime）签名前后一致
  - 错误路径：子目录 → 3、不存在 → 2、未知参数 → 1，文案均为中文两段式
- 遗留：5.2 索引回退只实现第 1 级（第 2～4 级留 T2）；`list` 与 `checkout` 未实现
