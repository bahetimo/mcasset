"""命令输出快照：14 个场景锁住外部行为，供重构逐字比对。

场景按「渲染分支」选，不按代码行选：同一段代码的三种输出（表格／分组／JSON）
各算一个场景，因为重构最可能改坏的就是它们的版式与顺序。
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from helpers.repo_factory import RepoFactory
from helpers.snapshot import assert_matches, normalize, tree
from mcasset import cli

JAR_V1 = {
    "assets/minecraft/textures/block/stone.png": b"stone-1",
    "assets/minecraft/sounds/a.ogg": b"sound-a",
    "assets/minecraft/lang/en_us.json": b'{"a":1}',
}
JAR_V2 = {
    "assets/minecraft/textures/block/stone.png": b"stone-2",
    "assets/minecraft/textures/item/stick.png": b"stick",
    "assets/minecraft/lang/en_us.json": b'{"a":1}',
}


class Session:
    """一次场景内的命令序列：每条命令的输出与退出码按序累积。"""

    def __init__(
        self,
        tmp_path: Path,
        repo: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        self.capsys = capsys
        self.home = Path(os.environ["MCASSET_HOME"])
        self.workspace = tmp_path / "ws"
        self.workspace.mkdir()
        monkeypatch.chdir(self.workspace)
        self.steps: list[dict[str, object]] = []
        self.roots = [
            (self.workspace.as_posix(), "<ws>"),
            (Path(repo).as_posix(), "<repo>"),
            (self.home.as_posix(), "<home>"),
            (tmp_path.as_posix(), "<tmp>"),
        ]

    def step(self, *argv: str) -> int:
        code = cli.main(list(argv))
        captured = self.capsys.readouterr()
        self.steps.append(
            {
                "code": code,
                "out": normalize(captured.out, self.roots),
                "err": normalize(captured.err, self.roots),
            }
        )
        return code

    def record(self, name: str) -> None:
        assert_matches(name, {"steps": self.steps, "tree": tree(self.workspace)})


def _two_versions(root: Path) -> Path:
    return (
        RepoFactory(root)
        .add_index("5", {"minecraft/sounds/b.ogg": b"object-b"})
        .add_index("26", {})
        .add_instance("Vanilla", client_version="1.20.1", index="5", jar_files=JAR_V1)
        .add_instance("Modern", client_version="1.21.8", index="26", jar_files=JAR_V2)
        .build()
    )


def _many_versions(root: Path) -> Path:
    factory = RepoFactory(root)
    for number in range(1, 24):
        factory.add_index(f"i{number}").add_instance(
            f"1.{number}.0", client_version=f"1.{number}.0", index=f"i{number}"
        )
    return factory.build()


# --- cfg ----------------------------------------------------------------------


def test_snapshot_cfg_first(
    tmp_path: Path, home: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """首次配置：多实例体积不一致 + 某版本缺索引，两类警告与一致性表同屏。"""
    repo = (
        RepoFactory(tmp_path / "repo")
        .add_index("5", {"minecraft/sounds/b.ogg": b"object-b"})
        .add_instance("Vanilla", client_version="1.20.1", index="5", jar_files=JAR_V1)
        .add_instance(
            "Copy",
            client_version="1.20.1",
            index="5",
            jar_files={k: v + b"x" for k, v in JAR_V1.items()},
        )
        .add_instance("Ghost", client_version="9.9.9", index="9.9.9")
        .build()
    )
    session = Session(tmp_path, repo, capsys, monkeypatch)

    session.step("cfg", str(repo))

    session.record("cfg_first")


def test_snapshot_cfg_show(
    tmp_path: Path, home: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = (
        RepoFactory(tmp_path / "repo")
        .add_index("5")
        .add_instance("Vanilla", client_version="1.20.1", index="5")
        .build()
    )
    session = Session(tmp_path, repo, capsys, monkeypatch)

    session.step("cfg", str(repo))
    session.step("cfg")

    session.record("cfg_show")


def test_snapshot_cfg_no_index(
    tmp_path: Path, home: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """所有版本都缺索引：退出码 5，且不写任何文件。"""
    repo = (
        RepoFactory(tmp_path / "repo")
        .add_index("99")
        .add_instance("Vanilla", client_version="1.20.1", index="5")
        .build()
    )
    session = Session(tmp_path, repo, capsys, monkeypatch)

    session.step("cfg", str(repo))

    session.record("cfg_no_index")


# --- list ---------------------------------------------------------------------


def test_snapshot_list_table(
    tmp_path: Path, home: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _many_versions(tmp_path / "repo")
    session = Session(tmp_path, repo, capsys, monkeypatch)

    session.step("cfg", str(repo))
    session.step("list")

    session.record("list_table")


def test_snapshot_list_by_index(
    tmp_path: Path, home: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _many_versions(tmp_path / "repo")
    session = Session(tmp_path, repo, capsys, monkeypatch)

    session.step("cfg", str(repo))
    session.step("list", "--by-index")

    session.record("list_by_index")


def test_snapshot_list_json(
    tmp_path: Path, home: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _many_versions(tmp_path / "repo")
    session = Session(tmp_path, repo, capsys, monkeypatch)

    session.step("cfg", str(repo))
    session.step("list", "--json")

    session.record("list_json")


def test_snapshot_list_empty(
    tmp_path: Path, home: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = RepoFactory(tmp_path / "repo").add_index("5").build()
    session = Session(tmp_path, repo, capsys, monkeypatch)

    session.step("cfg", str(repo))
    session.step("list")

    session.record("list_empty")


# --- checkout -----------------------------------------------------------------


def test_snapshot_checkout_first(
    tmp_path: Path, home: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _two_versions(tmp_path / "repo")
    session = Session(tmp_path, repo, capsys, monkeypatch)

    session.step("cfg", str(repo))
    session.step("checkout", "1.20.1")

    session.record("checkout_first")


def test_snapshot_checkout_switch(
    tmp_path: Path, home: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _two_versions(tmp_path / "repo")
    session = Session(tmp_path, repo, capsys, monkeypatch)

    session.step("cfg", str(repo))
    session.step("checkout", "1.20.1")
    session.step("checkout", "1.21.8")

    session.record("checkout_switch")


def test_snapshot_checkout_scoped_skip(
    tmp_path: Path, home: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """范围限定 + 被改动的文件：范围说明、四类计数、跳过警告同屏。"""
    repo = _two_versions(tmp_path / "repo")
    session = Session(tmp_path, repo, capsys, monkeypatch)

    session.step("cfg", str(repo))
    session.step("checkout", "1.20.1")
    edited = session.workspace / "assets/minecraft/textures/block/stone.png"
    edited.write_bytes(b"my-edit-longer")
    session.step("checkout", "1.21.8", "--only", "textures")

    session.record("checkout_scoped_skip")


def test_snapshot_checkout_dry_run(
    tmp_path: Path, home: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _two_versions(tmp_path / "repo")
    session = Session(tmp_path, repo, capsys, monkeypatch)

    session.step("cfg", str(repo))
    session.step("checkout", "1.20.1")
    session.step("checkout", "1.21.8", "--dry-run")

    session.record("checkout_dry_run")


# --- export -------------------------------------------------------------------


def test_snapshot_export_repo(
    tmp_path: Path, home: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _two_versions(tmp_path / "repo")
    session = Session(tmp_path, repo, capsys, monkeypatch)

    session.step("cfg", str(repo))
    session.step("export", "1.20.1")

    session.record("export_repo")


def test_snapshot_export_workspace(
    tmp_path: Path, home: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """工作区源：先检出，再省略版本导出，锁住源行与结果行。"""
    repo = _two_versions(tmp_path / "repo")
    session = Session(tmp_path, repo, capsys, monkeypatch)

    session.step("cfg", str(repo))
    session.step("checkout", "1.20.1")
    session.step("export")

    session.record("export_workspace")


# --- 参数错误 -----------------------------------------------------------------


def test_snapshot_usage_error(
    tmp_path: Path, home: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """全角逗号不被切分，静默成空范围比报错更危险，这里直接拒绝。"""
    repo = _two_versions(tmp_path / "repo")
    session = Session(tmp_path, repo, capsys, monkeypatch)

    session.step("cfg", str(repo))
    session.step("checkout", "1.20.1", "--only", "textures，lang")

    session.record("usage_error")


# --- 归一化 -------------------------------------------------------------------


def test_normalize_replaces_unstable_parts() -> None:
    """四类不稳定内容才允许替换；路径的长短两种形式都要命中，行尾统一为 `\\n`。"""
    roots = [("C:/work/ws", "<ws>"), ("C:/work", "<tmp>")]
    text = (
        "耗时 0.3 秒\r\n"
        "扫描：2026-11-28T21:00:00+08:00\n"
        "配置已保存：C:/work/ws/repo\n"
        "反斜杠：C:\\work\\ws\\repo\n"
    )
    assert normalize(text, roots) == (
        "耗时 <elapsed> 秒\n扫描：<time>\n配置已保存：<ws>/repo\n反斜杠：<ws>\\repo\n"
    )
