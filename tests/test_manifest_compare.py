"""清单比较与 1.13 提示：只看路径与哈希，不看 size / source。"""

from __future__ import annotations

from mcasset import manifest
from mcasset.app.diff_hints import rename_hints
from mcasset.manifest.compare import compare


def _manifest(files: dict[str, manifest.Entry]) -> manifest.Manifest:
    return manifest.Manifest(
        version="v",
        index="1",
        jar_source="test",
        jar_size=0,
        jar_mtime_ns=0,
        files=files,
    )


def test_compare_paths_and_hashes() -> None:
    a = _manifest(
        {
            "assets/minecraft/textures/a.png": manifest.Entry("same", 1, "jar"),
            "assets/minecraft/textures/b.png": manifest.Entry("old", 2, "jar"),
            "assets/minecraft/only-a.png": manifest.Entry("a", 3, "jar"),
            "assets/realms/ignored.png": manifest.Entry("x", 4, "jar"),
        }
    )
    b = _manifest(
        {
            "assets/minecraft/textures/a.png": manifest.Entry("same", 99, "objects"),
            "assets/minecraft/textures/b.png": manifest.Entry("new", 2, "jar"),
            "assets/minecraft/only-b.png": manifest.Entry("b", 5, "jar"),
            "assets/realms/ignored-too.png": manifest.Entry("y", 6, "jar"),
        }
    )

    diff = compare(a, b)

    assert diff.only_a == ("assets/minecraft/only-a.png",)
    assert diff.only_b == ("assets/minecraft/only-b.png",)
    assert diff.changed == ("assets/minecraft/textures/b.png",)
    assert diff.same == 1


def test_rename_hints_blocks_then_items() -> None:
    old_block = "assets/minecraft/textures/blocks/stone.png"
    new_block = "assets/minecraft/textures/block/stone.png"
    old_item = "assets/minecraft/textures/items/stick.png"
    new_item = "assets/minecraft/textures/item/stick.png"

    notes = rename_hints([old_block, old_item], [new_block, new_item], [])

    assert len(notes) == 2
    assert "textures/blocks（旧）1 条" in notes[0]
    assert "textures/block（新）1 条" in notes[0]
    assert "textures/items（旧）1 条" in notes[1]
    assert "textures/item（新）1 条" in notes[1]


def test_rename_hints_requires_both_sides() -> None:
    old = "assets/minecraft/textures/blocks/stone.png"
    new = "assets/minecraft/textures/block/stone.png"

    assert rename_hints([old], [], []) == ()
    assert rename_hints([], [new], []) == ()
    assert rename_hints([old], [new], []) != ()


def test_rename_hints_counts_changed_in_both_sets() -> None:
    old = "assets/minecraft/textures/items/stick.png"
    new = "assets/minecraft/textures/item/stick.png"

    notes = rename_hints([], [], [old, new])

    assert len(notes) == 1
    assert "textures/items（旧）1 条" in notes[0]
    assert "textures/item（新）1 条" in notes[0]
