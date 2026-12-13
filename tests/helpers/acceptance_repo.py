"""验收用例用的固定仓库数据。

与 `repo_factory` 分开，是因为这里的内容要能逐条区分：同样的路径在两个版本里
内容不同，才能验证「增量切换」与「删了又加」。

注意清单不收 jar 里非 `assets/` 的条目（`pack.mcmeta` 与根目录文件都会被排除），
所以构造「与目标同路径的既有文件」必须落在 `assets/` 下。
"""

from __future__ import annotations

from pathlib import Path

from helpers.repo_factory import RepoFactory

OBJECTS_V1 = {
    "minecraft/textures/block/stone.png": b"stone-v1",
    "minecraft/textures/block/dirt.png": b"dirt-v1",
    "minecraft/textures/item/apple.png": b"apple-v1",
    "minecraft/sounds/a.ogg": b"a-v1",
    "minecraft/lang/en_us.json": b'{"k":"v1"}',
}
OBJECTS_V2 = {
    "minecraft/textures/block/stone.png": b"stone-v2-longer",
    "minecraft/textures/block/dirt.png": b"dirt-v2-longer",
    "minecraft/textures/item/apple.png": b"apple-v2-longer",
    "minecraft/sounds/a.ogg": b"a-v1",
    "minecraft/lang/en_us.json": b'{"k":"v2"}',
}
JAR_V1 = {
    "assets/minecraft/sounds.json": b'{"sounds":["v1"]}',
    "pack.mcmeta": b"pack-v1",
}
JAR_V2 = {
    "assets/minecraft/sounds.json": b'{"sounds":["v2"]}',
    "pack.mcmeta": b"pack-v2-longer",
}


def build_repo(root: Path, *, instance: str = "Vanilla") -> Path:
    """两个版本各用一份索引，内容可逐条区分。"""
    return (
        RepoFactory(root)
        .add_index("5", OBJECTS_V1)
        .add_index("26", OBJECTS_V2)
        .add_instance(instance, client_version="1.20.1", index="5", jar_files=JAR_V1)
        .add_instance("Modern", client_version="1.21.8", index="26", jar_files=JAR_V2)
        .build()
    )


def build_many(root: Path, count: int) -> Path:
    """造 `count` 个对象，用来验证「超过 20 行就截断」这类规模判据。"""
    objects = {
        f"minecraft/textures/block/tile{i:02d}.png": f"tile-{i}".encode() for i in range(count)
    }
    return (
        RepoFactory(root)
        .add_index("5", objects)
        .add_instance("Vanilla", client_version="1.20.1", index="5", jar_files={})
        .build()
    )
