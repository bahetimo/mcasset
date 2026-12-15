"""`materialize.py`：空间检查与两阶段物化。"""

from __future__ import annotations

import contextlib
import hashlib
import io
import zipfile
from pathlib import Path

import pytest

from helpers.links import dir_link, file_link
from helpers.repo_factory import RepoFactory
from mcasset import manifest, materialize, paths, progress, workspace
from mcasset.errors import EXIT_NO_SPACE, EXIT_PARTIAL, McassetError

JAR_CONTENT = b"jar-stone"
OBJECT_CONTENT = b"object-sound"


@pytest.fixture
def repo_root(tmp_path: Path) -> Path:
    return (
        RepoFactory(tmp_path / "repo")
        .add_index("5", {"minecraft/sounds/a.ogg": OBJECT_CONTENT})
        .add_instance(
            "Vanilla",
            client_version="1.20.1",
            index="5",
            jar_files={"assets/minecraft/textures/a.png": JAR_CONTENT},
        )
        .build()
    )


def _plan(*writes: workspace.Write) -> workspace.Plan:
    done = workspace.Plan(writes=list(writes))
    done.added = len(writes)
    return done


def test_check_space_ok(repo_root: Path, tmp_path: Path) -> None:
    plan = _plan(workspace.Write("assets/minecraft/a.png", manifest.Entry("h", 1, "jar"), "add"))
    materialize.check_space(plan, str(tmp_path))


def test_check_space_rejects_when_short(
    repo_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan = _plan(workspace.Write("assets/minecraft/a.png", manifest.Entry("h", 100, "jar"), "add"))
    monkeypatch.setattr(paths, "free_bytes", lambda _path: 99)

    with pytest.raises(McassetError) as excinfo:
        materialize.check_space(plan, str(tmp_path))

    assert excinfo.value.exit_code == EXIT_NO_SPACE
    assert "100" in excinfo.value.hint and "99" in excinfo.value.hint


def test_check_containment_allows_inside(tmp_path: Path) -> None:
    plan = _plan(workspace.Write("assets/minecraft/a.png", manifest.Entry("h", 1, "jar"), "add"))

    materialize.check_containment(plan, str(tmp_path))


def test_check_containment_rejects_write_through_junction(tmp_path: Path) -> None:
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    (root / "assets" / "minecraft").mkdir(parents=True)
    dir_link(root / "assets" / "minecraft" / "textures", outside)
    plan = _plan(
        workspace.Write(
            "assets/minecraft/textures/block/stone.png",
            manifest.Entry("h", 1, "jar"),
            "add",
        )
    )

    with pytest.raises(McassetError) as excinfo:
        materialize.check_containment(plan, str(root))

    assert excinfo.value.exit_code == EXIT_PARTIAL
    assert "assets/minecraft/textures/block/stone.png" in excinfo.value.message
    assert not (outside / "block").exists()


def test_check_containment_rejects_marker_junction(tmp_path: Path) -> None:
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    dir_link(root / workspace.STATE_DIR, outside)

    with pytest.raises(McassetError) as excinfo:
        materialize.check_containment(workspace.Plan(), str(root))

    assert excinfo.value.exit_code == EXIT_PARTIAL
    assert ".mcasset/state.json" in excinfo.value.message


def test_check_containment_allows_removing_file_link(tmp_path: Path) -> None:
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    victim = outside / "victim.txt"
    victim.write_bytes(b"victim")
    file_link(root / "link.txt", victim)

    materialize.check_containment(workspace.Plan(removes=["link.txt"]), str(root))

    assert victim.read_bytes() == b"victim"


def test_check_containment_rejects_write_through_file_link(tmp_path: Path) -> None:
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    victim = outside / "victim.png"
    victim.write_bytes(b"victim")
    link = root / "assets" / "minecraft" / "a.png"
    file_link(link, victim)
    plan = _plan(workspace.Write("assets/minecraft/a.png", manifest.Entry("h", 1, "jar"), "add"))

    with pytest.raises(McassetError) as excinfo:
        materialize.check_containment(plan, str(root))

    assert excinfo.value.exit_code == EXIT_PARTIAL
    assert victim.read_bytes() == b"victim"


def test_check_containment_rejects_remove_through_junction(tmp_path: Path) -> None:
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    victim = outside / "victim.txt"
    victim.write_bytes(b"victim")
    dir_link(root / "link", outside)

    with pytest.raises(McassetError) as excinfo:
        materialize.check_containment(workspace.Plan(removes=["link/victim.txt"]), str(root))

    assert excinfo.value.exit_code == EXIT_PARTIAL
    assert victim.read_bytes() == b"victim"


def test_apply_writes_both_sources(repo_root: Path, tmp_path: Path) -> None:
    digest = hashlib.sha1(OBJECT_CONTENT).hexdigest()
    plan = _plan(
        workspace.Write(
            "assets/minecraft/textures/a.png",
            manifest.Entry(hashlib.sha1(JAR_CONTENT).hexdigest(), len(JAR_CONTENT), "jar"),
            "add",
        ),
        workspace.Write(
            "assets/minecraft/sounds/a.ogg",
            manifest.Entry(digest, len(OBJECT_CONTENT), "objects"),
            "add",
        ),
    )

    stats = materialize.apply(
        plan, str(repo_root), str(repo_root / "versions/Vanilla/Vanilla.jar"), str(tmp_path)
    )

    assert (tmp_path / "assets/minecraft/textures/a.png").read_bytes() == JAR_CONTENT
    assert (tmp_path / "assets/minecraft/sounds/a.ogg").read_bytes() == OBJECT_CONTENT
    assert stats["assets/minecraft/textures/a.png"][0] == len(JAR_CONTENT)


def test_apply_removes_files(repo_root: Path, tmp_path: Path) -> None:
    victim = tmp_path / "assets/minecraft/old.png"
    victim.parent.mkdir(parents=True)
    victim.write_bytes(b"x")
    plan = workspace.Plan(removes=["assets/minecraft/old.png"])

    materialize.apply(
        plan, str(repo_root), str(repo_root / "versions/Vanilla/Vanilla.jar"), str(tmp_path)
    )

    assert not victim.exists()


def test_apply_missing_object_exits_8(repo_root: Path, tmp_path: Path) -> None:
    plan = _plan(
        workspace.Write(
            "assets/minecraft/sounds/x.ogg", manifest.Entry("0" * 40, 1, "objects"), "add"
        )
    )

    with pytest.raises(McassetError) as excinfo:
        materialize.apply(
            plan, str(repo_root), str(repo_root / "versions/Vanilla/Vanilla.jar"), str(tmp_path)
        )

    assert excinfo.value.exit_code == EXIT_PARTIAL
    assert "assets/minecraft/sounds/x.ogg" in excinfo.value.message


def test_apply_target_is_directory_exits_8(repo_root: Path, tmp_path: Path) -> None:
    (tmp_path / "assets/minecraft/a.png").mkdir(parents=True)
    plan = _plan(
        workspace.Write(
            "assets/minecraft/a.png",
            manifest.Entry(hashlib.sha1(JAR_CONTENT).hexdigest(), len(JAR_CONTENT), "jar"),
            "add",
        )
    )

    with pytest.raises(McassetError) as excinfo:
        materialize.apply(
            plan, str(repo_root), str(repo_root / "versions/Vanilla/Vanilla.jar"), str(tmp_path)
        )

    assert excinfo.value.exit_code == EXIT_PARTIAL


def test_touch_marker_creates_directory(tmp_path: Path) -> None:
    materialize.touch_marker(str(tmp_path))
    assert (tmp_path / ".mcasset").is_dir()


def _open_source(data: dict[str, bytes]):
    def opener(path: str):
        return contextlib.nullcontext(io.BytesIO(data[path]))

    return opener


def test_export_zip_sorted_stored(tmp_path: Path) -> None:
    data = {"b.txt": b"bee", "a.txt": b"ay"}
    output = tmp_path / "out.zip"

    size = materialize.export_zip(
        {path: len(content) for path, content in data.items()},
        _open_source(data),
        str(output),
        compress=False,
    )

    assert size == output.stat().st_size
    with zipfile.ZipFile(output) as archive:
        assert archive.namelist() == ["a.txt", "b.txt"]
        assert archive.read("a.txt") == b"ay"
        assert all(info.date_time == (1980, 1, 1, 0, 0, 0) for info in archive.infolist())
        assert all(info.compress_type == zipfile.ZIP_STORED for info in archive.infolist())
        assert all(info.create_system == 0 for info in archive.infolist())
        assert not any(info.is_dir() for info in archive.infolist())
    assert not (tmp_path / "out.zip.part").exists()


def test_export_zip_compress(tmp_path: Path) -> None:
    data = {"a.txt": b"a" * 100}
    output = tmp_path / "out.zip"

    materialize.export_zip(
        {"a.txt": len(data["a.txt"])}, _open_source(data), str(output), compress=True
    )

    with zipfile.ZipFile(output) as archive:
        assert archive.getinfo("a.txt").compress_type == zipfile.ZIP_DEFLATED
        assert archive.read("a.txt") == data["a.txt"]


def test_export_zip_failure_keeps_target(tmp_path: Path) -> None:
    output = tmp_path / "out.zip"
    output.write_bytes(b"old")

    def boom(_path: str):
        raise OSError("disk full")

    with pytest.raises(McassetError) as excinfo:
        materialize.export_zip({"a.txt": 1}, boom, str(output), compress=False)

    assert excinfo.value.exit_code == EXIT_PARTIAL
    assert output.read_bytes() == b"old"
    assert not (tmp_path / "out.zip.part").exists()


def test_apply_reports_write_and_remove_progress(repo_root: Path, tmp_path: Path) -> None:
    digest = hashlib.sha1(OBJECT_CONTENT).hexdigest()
    victim = tmp_path / "assets/minecraft/old.png"
    victim.parent.mkdir(parents=True)
    victim.write_bytes(b"xyz")
    plan = _plan(
        workspace.Write(
            "assets/minecraft/textures/a.png",
            manifest.Entry(hashlib.sha1(JAR_CONTENT).hexdigest(), len(JAR_CONTENT), "jar"),
            "add",
        ),
        workspace.Write(
            "assets/minecraft/sounds/a.ogg",
            manifest.Entry(digest, len(OBJECT_CONTENT), "objects"),
            "add",
        ),
    )
    plan.removes.append("assets/minecraft/old.png")
    events: list[progress.ProgressEvent] = []

    materialize.apply(
        plan,
        str(repo_root),
        str(repo_root / "versions/Vanilla/Vanilla.jar"),
        str(tmp_path),
        on_progress=events.append,
    )

    assert [(event.kind, event.label, event.action) for event in events] == [
        ("start", "写入文件", "写入"),
        ("item", "写入文件", "写入"),
        ("item", "写入文件", "写入"),
        ("finish", "写入文件", "写入"),
        ("start", "删除文件", "删除"),
        ("item", "删除文件", "删除"),
        ("finish", "删除文件", "删除"),
    ]
    assert [event.path for event in events] == [
        None,
        "assets/minecraft/textures/a.png",
        "assets/minecraft/sounds/a.ogg",
        None,
        None,
        "assets/minecraft/old.png",
        None,
    ]
    writes = events[:4]
    assert all(event.total == 2 for event in writes)
    assert all(event.bytes_total == len(JAR_CONTENT) + len(OBJECT_CONTENT) for event in writes)
    assert writes[2].done == 2 and writes[2].bytes_done == writes[2].bytes_total
    removes = events[4:]
    assert all(event.total == 1 and event.bytes_total == 3 for event in removes)
    assert removes[1].bytes_done == 3


def test_apply_failure_does_not_emit_completion(repo_root: Path, tmp_path: Path) -> None:
    plan = _plan(
        workspace.Write(
            "assets/minecraft/textures/a.png",
            manifest.Entry(hashlib.sha1(JAR_CONTENT).hexdigest(), len(JAR_CONTENT), "jar"),
            "add",
        ),
        workspace.Write(
            "assets/minecraft/sounds/missing.ogg", manifest.Entry("0" * 40, 1, "objects"), "add"
        ),
    )
    events: list[progress.ProgressEvent] = []

    with pytest.raises(McassetError):
        materialize.apply(
            plan,
            str(repo_root),
            str(repo_root / "versions/Vanilla/Vanilla.jar"),
            str(tmp_path),
            on_progress=events.append,
        )

    assert [(event.kind, event.path) for event in events] == [
        ("start", None),
        ("item", "assets/minecraft/textures/a.png"),
    ]


def test_export_zip_reports_entry_progress(tmp_path: Path) -> None:
    data = {"b.txt": b"bee", "a.txt": b"ay"}
    events: list[progress.ProgressEvent] = []

    materialize.export_zip(
        {path: len(content) for path, content in data.items()},
        _open_source(data),
        str(tmp_path / "out.zip"),
        compress=False,
        on_progress=events.append,
    )

    assert [(event.kind, event.path) for event in events] == [
        ("start", None),
        ("item", "a.txt"),
        ("item", "b.txt"),
        ("finish", None),
    ]
    assert all(event.label == "导出 ZIP" and event.action == "打包" for event in events)
    assert all(event.total == 2 and event.bytes_total == 5 for event in events)
    assert events[2].done == 2 and events[2].bytes_done == 5


def test_export_zip_failure_does_not_emit_completion(tmp_path: Path) -> None:
    events: list[progress.ProgressEvent] = []

    def boom(_path: str):
        raise OSError("disk full")

    with pytest.raises(McassetError):
        materialize.export_zip(
            {"a.txt": 1},
            boom,
            str(tmp_path / "out.zip"),
            compress=False,
            on_progress=events.append,
        )

    assert [(event.kind, event.path) for event in events] == [("start", None)]
