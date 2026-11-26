"""清单层：生成与缓存清单，解析版本与索引。

经仓库访问层读仓库（只读），写出 <MCASSET_HOME>/manifests/<version>.json。
清单的路径空间只有一个前缀 assets/minecraft/；复用前必须校验 jar 元数据，
否则会静默破坏幂等。
"""
