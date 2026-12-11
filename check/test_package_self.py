"""元测试：打包判定与构建输入文本的每条判据都能抓到违规。

检查本身也会写错，所以每条判据都喂一个违规样本和一个合规样本；构建不跑
PyInstaller，`prepare` 只验证三份文本真的落盘。
"""

from __future__ import annotations

from pathlib import Path

import pytest

import package

pytestmark = pytest.mark.gate


# --- 构建输入 -------------------------------------------------------------------


def test_artifact_name_carries_version_and_target() -> None:
    assert package.artifact_name("0.1.0") == "mcasset-0.1.0-windows-x64.exe"


def test_version_tuple_pads_to_four_segments() -> None:
    assert package.version_tuple("0.1.0") == (0, 1, 0, 0)
    assert package.version_tuple("12.34.56") == (12, 34, 56, 0)


def test_version_tuple_rejects_other_shapes() -> None:
    for version in ("0.2", "0.2.0.1", "0.1.0rc1", "v0.1.0", ""):
        assert package.version_tuple(version) is None, version
        assert package.version_problems(version), version


def test_version_text_writes_both_segments_and_strings() -> None:
    text = package.version_text("0.1.0")
    assert "filevers=(0, 1, 0, 0)" in text
    assert "prodvers=(0, 1, 0, 0)" in text
    assert 'StringStruct("FileVersion", "0.1.0")' in text
    assert 'StringStruct("ProductVersion", "0.1.0")' in text


def test_spec_text_is_onefile_without_collect(tmp_path: Path) -> None:
    spec = package.spec_text(tmp_path / "entry.py", tmp_path / "src", tmp_path / "v.txt", None)
    assert "COLLECT" not in spec
    assert "name='mcasset'" in spec
    assert "console=True" in spec
    assert "icon=" not in spec


def test_spec_text_passes_icon_when_present(tmp_path: Path) -> None:
    icon = tmp_path / "icon.ico"
    spec = package.spec_text(tmp_path / "entry.py", tmp_path / "src", tmp_path / "v.txt", icon)
    assert f"icon={str(icon)!r}" in spec


def test_prepare_writes_three_inputs(tmp_path: Path) -> None:
    work = tmp_path / "work"
    spec = package.prepare(work, tmp_path / "src", "0.1.0", None)
    assert spec.name == "mcasset.spec"
    assert sorted(path.name for path in work.iterdir()) == [
        "entry.py",
        "mcasset.spec",
        "version.txt",
    ]
    assert "from mcasset.cli import entry" in (work / "entry.py").read_text(encoding="utf-8")


def test_rename_moves_built_exe(tmp_path: Path) -> None:
    built = tmp_path / "mcasset.exe"
    built.write_bytes(b"exe")
    target = package.rename(tmp_path, "0.1.0")
    assert target.name == "mcasset-0.1.0-windows-x64.exe"
    assert target.read_bytes() == b"exe"
    assert not built.exists()


# --- 产物判定 -------------------------------------------------------------------


def test_size_limit_is_inclusive() -> None:
    assert not package.size_problems(package.SIZE_LIMIT)
    assert package.size_problems(package.SIZE_LIMIT + 1)


def test_median_handles_even_and_odd_samples() -> None:
    assert package.median([3.0, 1.0, 2.0]) == 2.0
    assert package.median([4.0, 1.0, 3.0, 2.0]) == 2.5


def test_startup_problems_uses_median() -> None:
    assert not package.startup_problems([1.0, 4.0, 1.2])
    assert package.startup_problems([3.0, 4.0, 5.0])


def test_startup_problems_rejects_short_samples() -> None:
    assert package.startup_problems([1.0, 1.0])


def test_warn_problems_flags_only_own_modules() -> None:
    harmless = "missing module named _posixsubprocess - imported by subprocess (optional)\n"
    assert not package.warn_problems(harmless)
    offending = harmless + "missing module named mcasset.extra - imported by mcasset.cli\n"
    problems = package.warn_problems(offending)
    assert len(problems) == 1
    assert "mcasset.extra" in problems[0]


def test_resource_problems_reports_missing_fields(tmp_path: Path) -> None:
    problems = package.resource_problems(tmp_path / "absent.exe", "0.1.0")
    assert len(problems) == len(package.FIELDS)


def test_file_version_of_missing_file_is_empty(tmp_path: Path) -> None:
    assert package.file_version(tmp_path / "absent.exe") == ""
