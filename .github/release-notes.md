## 安装

- **有 Python 3.10+**：`pip install mcasset-<版本>-py3-none-any.whl`，装完用 `mcasset --version` 确认版本与文件名一致。
- **没有 Python**：下载 `mcasset-<版本>-windows-x64.exe`，放进任意目录，双击即用；在终端里也可以直接调用。

资源全部来自本机已安装的游戏版本。工具不联网、不下载，也不写入游戏目录。

## 校验

把 `SHA256SUMS` 与两个附件放在同一目录，然后核对：

- Linux 与 Git Bash：`sha256sum -c SHA256SUMS`
- Windows 终端：`Get-FileHash -Algorithm SHA256 mcasset-<版本>-windows-x64.exe`，与清单里那一行逐字比对

校验和只回答「下到的文件有没有坏」，不回答「这个文件是谁构建的」。

## 已知限制

- exe 未签名，Windows 可能提示「已保护你的电脑」：选「更多信息 → 仍要运行」。
- 独立可执行只提供 Windows x64 单文件，其它平台请用 wheel。
- 检出、差异与清理都作用于当前目录，换目录不共享快照。

## 变更

{{message}}
