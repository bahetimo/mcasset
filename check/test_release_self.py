"""元测试：发布产物的每条判定都必须能抓到构造出的违规，合规样本不得误报。

与 `test_docs_self.py` 同一模式：判定在 `release.py`，这里证明它真有鉴别力。
不真构建、不碰 `git`，只喂构造出来的条目名与命令结果。
"""

from __future__ import annotations

import pytest

import release

pytestmark = pytest.mark.gate

VERSION = "0.1.0"
DIST_INFO = f"mcasset-{VERSION}.dist-info/"
ENTRY_POINTS = "[console_scripts]\nmcasset = mcasset.cli:main\n"
SDIST_TOP = f"mcasset-{VERSION}/"


def _wheel(*extra: str) -> list[str]:
    base = [
        "mcasset/__init__.py",
        "mcasset/cli.py",
        f"{DIST_INFO}METADATA",
        f"{DIST_INFO}entry_points.txt",
    ]
    return base + list(extra)


def _sdist(*extra: str) -> list[str]:
    base = [
        f"{SDIST_TOP}pyproject.toml",
        f"{SDIST_TOP}README.md",
        f"{SDIST_TOP}src/mcasset/__init__.py",
    ]
    return base + list(extra)


# --- wheel ----------------------------------------------------------------------


def test_wheel_accepts_clean_entries() -> None:
    assert release.wheel_problems(_wheel(), ENTRY_POINTS, VERSION) == []


@pytest.mark.parametrize(
    "entry",
    [
        "tests/test_x.py",
        "conftest.py",
        "mcasset/__pycache__/cli.cpython-310.pyc",
        "mcasset/.env",
        "check/gate.py",
    ],
)
def test_wheel_rejects_foreign_entries(entry: str) -> None:
    assert release.wheel_problems(_wheel(entry), ENTRY_POINTS, VERSION)


@pytest.mark.parametrize("missing", ["mcasset/__init__.py", f"{DIST_INFO}METADATA"])
def test_wheel_requires_basics(missing: str) -> None:
    names = [name for name in _wheel() if name != missing]
    assert release.wheel_problems(names, ENTRY_POINTS, VERSION)


def test_wheel_requires_entry_points() -> None:
    assert release.wheel_problems(_wheel(), "", VERSION)


def test_wheel_rejects_wrong_console_script() -> None:
    points = "[console_scripts]\nmcasset = mcasset.cli:other\n"
    assert release.wheel_problems(_wheel(), points, VERSION)


def test_wheel_requires_matching_version() -> None:
    assert release.wheel_problems(_wheel(), ENTRY_POINTS, "9.9.9")


# --- sdist ----------------------------------------------------------------------


def test_sdist_accepts_clean_entries() -> None:
    assert release.sdist_problems(_sdist()) == []


@pytest.mark.parametrize(
    "entry",
    [
        f"{SDIST_TOP}.env",
        f"{SDIST_TOP}.var/state.json",
        f"{SDIST_TOP}.venv/pyvenv.cfg",
        f"{SDIST_TOP}check/__pycache__/x.cpython-310.pyc",
        f"{SDIST_TOP}ignore/draft.md",
        f"{SDIST_TOP}dist/mcasset-0.1.0-py3-none-any.whl",
    ],
)
def test_sdist_rejects_local_state(entry: str) -> None:
    assert release.sdist_problems(_sdist(entry))


@pytest.mark.parametrize(
    "missing",
    [f"{SDIST_TOP}pyproject.toml", f"{SDIST_TOP}README.md", f"{SDIST_TOP}src/mcasset/__init__.py"],
)
def test_sdist_requires_rebuild_inputs(missing: str) -> None:
    names = [name for name in _sdist() if name != missing]
    assert release.sdist_problems(names)


# --- tag 与两次构建 -------------------------------------------------------------


def test_tag_accepts_annotated_release_tag() -> None:
    assert release.tag_problems([(f"v{VERSION}", "tag")], VERSION) == []


@pytest.mark.parametrize(
    "entries",
    [
        [],
        [(f"v{VERSION}", "tag"), ("nightly", "tag")],
        [("v0.2.0", "tag")],
        [(VERSION, "tag")],
        [(f"v{VERSION}", "commit")],
    ],
)
def test_tag_rejects_other_shapes(entries: list[tuple[str, str]]) -> None:
    assert release.tag_problems(entries, VERSION)


def test_digest_accepts_identical_builds() -> None:
    assert release.digest_problems(("mcasset-0.1.0.whl", "abc"), ("mcasset-0.1.0.whl", "abc")) == []


def test_digest_reports_hash_difference() -> None:
    assert release.digest_problems(("mcasset-0.1.0.whl", "abc"), ("mcasset-0.1.0.whl", "def"))


def test_digest_reports_name_difference() -> None:
    assert release.digest_problems(("mcasset-0.1.0.whl", "abc"), ("mcasset-0.2.0.whl", "abc"))


# --- 冒烟 -----------------------------------------------------------------------

_VERSION_CASE, _, _BARE_CASE, _STATUS_CASE = release.CASES


def test_smoke_accepts_matching_output() -> None:
    assert release.smoke_problems(_VERSION_CASE, 0, b"mcasset 0.1.0\n", b"", VERSION) == []


def test_smoke_reports_wrong_exit_code() -> None:
    assert release.smoke_problems(_STATUS_CASE, 0, b"", b"\xe9\x94\x99\xe8\xaf\xaf", VERSION)


def test_smoke_reports_wrong_version() -> None:
    assert release.smoke_problems(_VERSION_CASE, 0, b"mcasset 0.2.0\n", b"", VERSION)


def test_smoke_reports_missing_piece() -> None:
    assert release.smoke_problems(_BARE_CASE, 0, b"mcasset: no command\n", b"", VERSION)


def test_smoke_rejects_menu_in_bare_output() -> None:
    menu = "usage: mcasset\n请选择命令（0 退出，e 重设工作区）：\n"
    assert release.smoke_problems(_BARE_CASE, 0, menu.encode(), b"", VERSION)


def test_smoke_reports_traceback() -> None:
    leak = b"usage: mcasset\nTraceback (most recent call last):\n"
    assert release.smoke_problems(_BARE_CASE, 0, leak, b"", VERSION)


def test_smoke_reports_bad_encoding() -> None:
    assert release.smoke_problems(_VERSION_CASE, 0, b"mcasset 0.1.0\n\xff", b"", VERSION)
