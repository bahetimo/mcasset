"""`materialize.py`：空间检查与两阶段物化。"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from helpers.repo_factory import RepoFactory
from mcasset import manifest, materialize, paths, workspace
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
