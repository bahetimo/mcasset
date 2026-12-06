"""仓库布局：目录约定与路径推导。

目录名与 jar 名相同是本工具与启动器共同依赖的约定，推导集中在这里，
扫描与读取才不会各拼一套。
"""

from __future__ import annotations

from .. import paths

VERSIONS_DIR = "versions"


INDEXES_DIR = "assets/indexes"


OBJECTS_DIR = "assets/objects"


ASSETS_PREFIX = paths.MINECRAFT_PREFIX


def instance_jar_rel(instance: str) -> str:
    """该实例的 jar 相对路径，形如 `versions/<实例>/<实例>.jar`。

    目录名与 jar 名相同是本工具与启动器共同依赖的约定，扫描阶段同样如此。
    """
    return f"{VERSIONS_DIR}/{instance}/{instance}.jar"


def object_path(repo: str, digest: str) -> str:
    return paths.join(repo, OBJECTS_DIR, digest[:2], digest)


def member_name(raw: str) -> str:
    """jar 条目名归一：反斜杠视为分隔符，去掉前导斜杠。

    少数第三方 jar 用反斜杠写条目名，不归一会让同一资源在清单里出现两份。
    """
    return raw.replace("\\", "/").lstrip("/")
