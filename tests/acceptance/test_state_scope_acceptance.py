"""检出范围状态字段与 `status` 展示的验收方法。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from helpers.acceptance_cli import run
from mcasset.errors import EXIT_CORRUPT, EXIT_OK, EXIT_VERSION_NOT_FOUND


def state_path(root: Path) -> Path:
    return root / ".mcasset" / "state.json"


def scope_of(root: Path) -> object:
    payload = json.loads(state_path(root).read_text(encoding="utf-8"))
    return payload["scope"]


def test_checkout_records_normalized_scope(
    repo: Path,
    ws: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK

    assert run(capsys, "checkout", "1.20.1")[0] == EXIT_OK
    assert scope_of(ws) == {"only": [], "exclude": []}

    assert run(capsys, "checkout", "1.20.1", "--only", "textures,sounds")[0] == EXIT_OK
    assert scope_of(ws) == {"only": ["sounds", "textures"], "exclude": []}

    assert run(capsys, "checkout", "1.20.1", "--exclude", "sounds")[0] == EXIT_OK
    assert scope_of(ws) == {"only": [], "exclude": ["sounds"]}

    assert (
        run(capsys, "checkout", "1.20.1", "--only", "textures", "--exclude", "textures/block")[0]
        == EXIT_OK
    )
    assert scope_of(ws) == {"only": ["textures"], "exclude": ["textures/block"]}

    assert run(capsys, "checkout", "1.20.1", "--only", "textures/block")[0] == EXIT_OK
    assert scope_of(ws) == {"only": ["textures/block"], "exclude": []}

    assert run(capsys, "checkout", "1.20.1", "--only", "sounds.json")[0] == EXIT_OK
    assert scope_of(ws) == {"only": ["sounds.json"], "exclude": []}

    assert run(capsys, "checkout", "1.20.1", "--only", "nope")[0] == EXIT_OK
    assert scope_of(ws) == {"only": ["nope"], "exclude": []}

    before = state_path(ws).read_bytes()
    assert run(capsys, "checkout", "1.21.8", "--only", "lang", "--dry-run")[0] == EXIT_OK
    assert state_path(ws).read_bytes() == before
    assert run(capsys, "checkout", "9.9.9")[0] == EXIT_VERSION_NOT_FOUND
    assert state_path(ws).read_bytes() == before

    data = json.loads(state_path(ws).read_text(encoding="utf-8"))
    del data["scope"]
    state_path(ws).write_text(json.dumps(data), encoding="utf-8")
    assert run(capsys, "checkout", "1.20.1", "--only", "textures")[0] == EXIT_OK
    assert scope_of(ws) == {"only": ["textures"], "exclude": []}

    assert run(capsys, "checkout", "1.20.1")[0] == EXIT_OK
    (ws / "assets/minecraft/sounds/a.ogg").write_bytes(b"modified-sound")
    code, out, _ = run(capsys, "checkout", "1.20.1", "--only", "textures")
    assert code == EXIT_OK
    assert "跳过 1 个" in out
    assert scope_of(ws) == {"only": ["textures"], "exclude": []}
    payload = json.loads(state_path(ws).read_text(encoding="utf-8"))
    assert "assets/minecraft/sounds/a.ogg" in payload["files"]

    adopted = ws.parent / "adopted"
    adopted.mkdir()
    monkeypatch.chdir(adopted)
    existing = adopted / "assets/minecraft/textures/block/stone.png"
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"existing")
    assert run(capsys, "checkout", "1.20.1", "--only", "textures", "--adopt")[0] == EXIT_OK
    assert scope_of(adopted) == {"only": ["textures"], "exclude": []}


def test_status_displays_scope(
    repo: Path,
    ws: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert run(capsys, "cfg", str(repo))[0] == EXIT_OK
    assert run(capsys, "checkout", "1.20.1")[0] == EXIT_OK

    code, out, _ = run(capsys, "status")
    assert code == EXIT_OK
    assert "检出范围：全部" in out

    assert run(capsys, "checkout", "1.20.1", "--only", "textures,sounds")[0] == EXIT_OK
    code, out, _ = run(capsys, "status")
    assert code == EXIT_OK
    assert "检出范围：仅 sounds、textures" in out

    assert run(capsys, "checkout", "1.20.1", "--exclude", "sounds")[0] == EXIT_OK
    code, out, _ = run(capsys, "status")
    assert code == EXIT_OK
    assert "检出范围：全部，排除 sounds" in out

    assert (
        run(capsys, "checkout", "1.20.1", "--only", "textures", "--exclude", "textures/block")[0]
        == EXIT_OK
    )
    code, out, _ = run(capsys, "status")
    assert code == EXIT_OK
    assert "检出范围：仅 textures，排除 textures/block" in out

    zero = ws.parent / "zero"
    zero.mkdir()
    monkeypatch.chdir(zero)
    assert run(capsys, "checkout", "1.20.1", "--only", "nope")[0] == EXIT_OK
    code, out, _ = run(capsys, "status")
    assert code == EXIT_OK
    assert "检出范围：仅 nope" in out
    assert "文件：0 个，其中 0 个已修改、0 个缺失" in out

    monkeypatch.chdir(ws)
    data = json.loads(state_path(ws).read_text(encoding="utf-8"))
    del data["scope"]
    state_path(ws).write_text(json.dumps(data), encoding="utf-8")
    code, out, _ = run(capsys, "status")
    assert code == EXIT_OK
    assert "检出范围：未记录" in out

    data["scope"] = {"only": "textures", "exclude": []}
    state_path(ws).write_text(json.dumps(data), encoding="utf-8")
    code, _out, err = run(capsys, "status")
    assert code == EXIT_CORRUPT
    assert "scope" in err

    del data["scope"]
    state_path(ws).write_text(json.dumps(data), encoding="utf-8")
    assert run(capsys, "checkout", "1.20.1", "--only", "r0,r1,r2,r3,r4,r5,r6,r7")[0] == EXIT_OK
    state_before = state_path(ws).read_bytes()
    resources = {
        path: (path.stat().st_mtime_ns, path.read_bytes())
        for path in (ws / "assets").rglob("*")
        if path.is_file()
    }
    code, out, _ = run(capsys, "status")
    code_all, out_all, _ = run(capsys, "status", "--all")
    expected = "检出范围：仅 " + "、".join(f"r{i}" for i in range(8))
    assert code == code_all == EXIT_OK
    assert expected in out
    assert expected in out_all
    assert state_path(ws).read_bytes() == state_before
    for path, (mtime, content) in resources.items():
        assert path.stat().st_mtime_ns == mtime
        assert path.read_bytes() == content
