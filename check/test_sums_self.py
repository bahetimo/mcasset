"""元测试：校验和清单的每条判据都能抓到违规。

清单是用户自证完整性的唯一凭据，格式错了等于没有。这里给每条判据一个违规
样本与一个合规样本，并直接看落盘字节——编码与换行只能靠字节验。
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

import sums

pytestmark = pytest.mark.gate


def write(root: Path, name: str, data: bytes = b"x") -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


# --- 选择 -----------------------------------------------------------------------


def test_choose_takes_one_hit_per_pattern(tmp_path: Path) -> None:
    write(tmp_path, "a.whl", b"a")
    write(tmp_path, "b.exe", b"b")
    files, problems = sums.choose(tmp_path, ["*.whl", "*.exe"])

    assert problems == []
    assert [path.name for path in files] == ["a.whl", "b.exe"]


def test_choose_rejects_pattern_without_hit(tmp_path: Path) -> None:
    write(tmp_path, "a.whl", b"a")
    files, problems = sums.choose(tmp_path, ["*.zip"])

    assert files == []
    assert len(problems) == 1 and "没有命中" in problems[0]


def test_choose_rejects_pattern_with_two_hits(tmp_path: Path) -> None:
    write(tmp_path, "a.whl", b"a")
    write(tmp_path, "b.whl", b"b")
    files, problems = sums.choose(tmp_path, ["*.whl"])

    assert files == []
    assert "命中 2 项" in problems[0]


def test_choose_rejects_directory_hit(tmp_path: Path) -> None:
    (tmp_path / "pkg.whl").mkdir()
    files, problems = sums.choose(tmp_path, ["*.whl"])

    assert files == []
    assert "不是普通文件" in problems[0]


def test_choose_rejects_symlink_hit(tmp_path: Path) -> None:
    real = write(tmp_path, "real.bin", b"real")
    link = tmp_path / "link.whl"
    try:
        os.symlink(real, link)
    except (OSError, NotImplementedError):
        pytest.skip("当前环境不允许创建文件符号链接")
    files, problems = sums.choose(tmp_path, ["link.whl"])

    assert files == []
    assert "符号链接" in problems[0]


def test_choose_rejects_duplicate_across_patterns(tmp_path: Path) -> None:
    write(tmp_path, "a.whl", b"a")
    files, problems = sums.choose(tmp_path, ["*.whl", "a.whl"])

    assert [path.name for path in files] == ["a.whl"]
    assert any("只允许出现一次" in item for item in problems)


# --- 渲染 -----------------------------------------------------------------------


def test_render_sorts_and_separates_with_two_spaces() -> None:
    text = sums.render([("b.exe", "b" * 64), ("a.whl", "a" * 64)])

    assert text == f"{'a' * 64}  a.whl\n{'b' * 64}  b.exe\n"


def test_render_ends_with_newline_and_has_no_carriage_return() -> None:
    text = sums.render([("only.whl", "0" * 64)])

    assert text.endswith("\n")
    assert "\r" not in text


def test_digest_matches_known_value(tmp_path: Path) -> None:
    path = write(tmp_path, "a.bin", b"abc")

    assert sums.digest(path) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


# --- 写文件 ---------------------------------------------------------------------


def test_save_writes_utf8_without_bom_and_lf_only(tmp_path: Path) -> None:
    target = tmp_path / "SHA256SUMS"

    assert sums.save(target, "0" * 64 + "  中文 文件.whl\n") == []
    raw = target.read_bytes()
    assert raw.startswith(b"0" * 16)
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert b"\r" not in raw
    assert raw.decode("utf-8").endswith("  中文 文件.whl\n")


def test_save_reports_missing_parent(tmp_path: Path) -> None:
    problems = sums.save(tmp_path / "no" / "such" / "SHA256SUMS", "x\n")

    assert len(problems) == 1 and "目标目录不存在" in problems[0]


def test_save_leaves_no_temporary_file(tmp_path: Path) -> None:
    target = tmp_path / "SHA256SUMS"
    assert sums.save(target, "x\n") == []

    assert sorted(path.name for path in tmp_path.iterdir()) == ["SHA256SUMS"]


def test_save_replaces_existing_file(tmp_path: Path) -> None:
    target = tmp_path / "SHA256SUMS"
    target.write_text("旧的\n", encoding="utf-8")

    assert sums.save(target, "新的\n") == []
    assert target.read_text(encoding="utf-8") == "新的\n"


# --- 入口 -----------------------------------------------------------------------


def test_main_requires_an_include_pattern(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = sums.main([str(tmp_path), "--output", str(tmp_path / "SHA256SUMS")])

    assert code == 1
    assert "至少给一个 --include" in capsys.readouterr().err


def test_main_writes_manifest_for_selected_files(tmp_path: Path) -> None:
    write(tmp_path, "mcasset-0.1.0-py3-none-any.whl", b"wheel")

    code = sums.main(
        [
            str(tmp_path),
            "--output",
            str(tmp_path / "SHA256SUMS"),
            "--include",
            "*.whl",
        ]
    )

    assert code == 0
    line = (tmp_path / "SHA256SUMS").read_text(encoding="utf-8")
    assert line.endswith("  mcasset-0.1.0-py3-none-any.whl\n")
    assert len(line.split("  ")[0]) == 64


def test_main_stops_on_violation(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    output = tmp_path / "SHA256SUMS"
    code = sums.main([str(tmp_path), "--output", str(output), "--include", "*.zip"])

    assert code == 1
    assert not output.exists()
    assert "清单未生成" in capsys.readouterr().err
