"""`manifest.verify` 的引用核对：缺失、体积不符、jar 缺失与过期判定。"""

from __future__ import annotations

import os
import zipfile
from dataclasses import replace
from pathlib import Path

import pytest

from helpers.repo_factory import RepoFactory
from mcasset import manifest, progress
from mcasset.errors import EXIT_PARTIAL, McassetError
from mcasset.manifest.verify import verify

VERSION = "1.20.1"
INDEX = "5"
INSTANCE = "Vanilla"
OBJECT = "assets/minecraft/textures/block/stone.png"
JAR_ENTRY = "assets/minecraft/textures/item/apple.png"


def _build(tmp_path: Path) -> tuple[Path, manifest.Manifest]:
    root = (
        RepoFactory(tmp_path / "repo")
        .add_index(INDEX, {"minecraft/textures/block/stone.png": b"stone"})
        .add_instance(
            INSTANCE,
            client_version=VERSION,
            index=INDEX,
            jar_files={JAR_ENTRY: b"apple"},
        )
        .build()
    )
    jar = root / "versions" / INSTANCE / f"{INSTANCE}.jar"
    built, warnings = manifest.build(str(root), VERSION, INDEX, INSTANCE, str(jar))
    assert warnings == []
    return root, built


def _object_path(root: Path, built: manifest.Manifest) -> Path:
    digest = built.files[OBJECT].hash
    return root / "assets" / "objects" / digest[:2] / digest


def test_all_references_present(tmp_path: Path) -> None:
    root, built = _build(tmp_path)

    report = verify(built, str(root))

    assert report.total == 2
    assert report.missing == ()
    assert report.size_mismatch == ()
    assert report.unverifiable == 0
    assert report.jar_missing is False
    assert report.jar_meta is None
    assert report.jar_abs.endswith(f"versions/{INSTANCE}/{INSTANCE}.jar")


def test_missing_object(tmp_path: Path) -> None:
    root, built = _build(tmp_path)
    _object_path(root, built).unlink()

    report = verify(built, str(root))

    assert report.missing == (OBJECT,)
    assert report.size_mismatch == ()


def test_object_size_mismatch(tmp_path: Path) -> None:
    root, built = _build(tmp_path)
    _object_path(root, built).write_bytes(b"x")

    report = verify(built, str(root))

    assert report.missing == ()
    assert report.size_mismatch == (OBJECT,)


def test_missing_jar_entry(tmp_path: Path) -> None:
    root, built = _build(tmp_path)
    jar = root / "versions" / INSTANCE / f"{INSTANCE}.jar"
    with zipfile.ZipFile(jar, "w", zipfile.ZIP_STORED) as archive:
        archive.writestr("assets/minecraft/textures/other.png", b"other")

    report = verify(built, str(root))

    assert report.missing == (JAR_ENTRY,)
    assert report.size_mismatch == ()


def test_jar_entry_size_mismatch(tmp_path: Path) -> None:
    root, built = _build(tmp_path)
    jar = root / "versions" / INSTANCE / f"{INSTANCE}.jar"
    with zipfile.ZipFile(jar, "w", zipfile.ZIP_STORED) as archive:
        archive.writestr(JAR_ENTRY, b"apple-longer")

    report = verify(built, str(root))

    assert report.missing == ()
    assert report.size_mismatch == (JAR_ENTRY,)


def test_missing_jar_is_unverifiable_but_objects_still_checked(tmp_path: Path) -> None:
    root, built = _build(tmp_path)
    (root / "versions" / INSTANCE / f"{INSTANCE}.jar").unlink()
    _object_path(root, built).unlink()

    report = verify(built, str(root))

    assert report.jar_missing is True
    assert report.unverifiable == 1
    assert report.missing == (OBJECT,)
    assert report.size_mismatch == ()


def test_corrupt_jar_raises_partial(tmp_path: Path) -> None:
    root, built = _build(tmp_path)
    (root / "versions" / INSTANCE / f"{INSTANCE}.jar").write_bytes(b"not a zip")

    with pytest.raises(McassetError) as caught:
        verify(built, str(root))

    assert caught.value.exit_code == EXIT_PARTIAL


def test_jar_mtime_stale(tmp_path: Path) -> None:
    root, built = _build(tmp_path)
    jar = root / "versions" / INSTANCE / f"{INSTANCE}.jar"
    moment = built.jar_mtime_ns + 5_000_000_000
    os.utime(jar, ns=(moment, moment))

    report = verify(built, str(root))

    assert report.jar_meta == "mtime"
    assert report.missing == ()


def test_jar_size_stale_wins_over_mtime(tmp_path: Path) -> None:
    root, built = _build(tmp_path)

    report = verify(replace(built, jar_size=built.jar_size + 1), str(root))

    assert report.jar_meta == "size"


def test_verify_reports_entry_progress(tmp_path: Path) -> None:
    root, built = _build(tmp_path)
    events: list[progress.ProgressEvent] = []

    verify(built, str(root), on_progress=events.append)

    assert [(event.kind, event.path) for event in events] == [
        ("start", None),
        ("item", OBJECT),
        ("item", JAR_ENTRY),
        ("finish", None),
    ]
    assert all(event.label == "校验 1.20.1" and event.action == "校验" for event in events)
    assert all(event.total == 2 and event.bytes_total == 10 for event in events)
    assert events[2].done == 2 and events[2].bytes_done == 10


def test_verify_missing_jar_still_counts_entries(tmp_path: Path) -> None:
    root, built = _build(tmp_path)
    (root / "versions" / INSTANCE / f"{INSTANCE}.jar").unlink()
    events: list[progress.ProgressEvent] = []

    verify(built, str(root), on_progress=events.append)

    assert [event.kind for event in events] == ["start", "item", "item", "finish"]
    assert [event.path for event in events] == [None, OBJECT, JAR_ENTRY, None]


def test_verify_corrupt_jar_emits_no_progress(tmp_path: Path) -> None:
    root, built = _build(tmp_path)
    (root / "versions" / INSTANCE / f"{INSTANCE}.jar").write_bytes(b"not a zip")
    events: list[progress.ProgressEvent] = []

    with pytest.raises(McassetError):
        verify(built, str(root), on_progress=events.append)

    assert events == []
