"""全局文件读写：<MCASSET_HOME>/config.json 与 repo-scan.json。

不接触仓库。MCASSET_HOME 默认 %APPDATA%\\mcasset，可被同名环境变量覆盖。
schema 兼容规则见 4.5：文件 schema 高于本工具支持的版本时必须以退出码 10 拒绝，不得静默降级。
"""
