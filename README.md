# mcasset

从本地已安装的 Minecraft 版本中提取资源（纹理、模型、音效、语言文件）的命令行工具。仓库只读引用，资源检出到工作目录，同一目录内可增量切换版本。

## 文档

| 文件 | 内容 |
|---|---|
| [docs/requirement.md](docs/requirement.md) | 需求、约束、风险、验收标准、决策记录 |
| [docs/specification.md](docs/specification.md) | MVP 行为契约：数据模型、解析规则、命令规格、退出码、消息规范 |

## 范围

MVP 提供三条命令：

```
mcasset cfg [路径]          配置仓库，扫描版本与索引
mcasset list                列出可检出的版本
mcasset checkout <版本>     检出资源到当前目录；已检出时只处理差异
```

`export`、`diff`、`verify`、`status`、`clean` 为后续版本。
