"""命令输出快照：把「行为没变」变成可逐字比对的文件。

归一化只处理四类不稳定内容——耗时、ISO 时间戳、绝对路径、行尾——其余逐字符比对。
快照只证明「没变」，不判「对」：它证明不了输出是否合理，因此与语义断言并存，
不替代任何一条。

更新方式：`MCASSET_UPDATE_GOLDEN=1 uv run pytest tests/test_snapshot.py`。
更新后必须人工过一遍差异，快照被无声改掉就等于判据失效。
"""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
from pathlib import Path

GOLDEN_DIR = Path(__file__).resolve().parent.parent / "golden"
UPDATE_ENV = "MCASSET_UPDATE_GOLDEN"

_ELAPSED = re.compile(r"耗时 [\d.]+ 秒")
_TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:[+-]\d{2}:\d{2})?")


def normalize(text: str, roots: list[tuple[str, str]]) -> str:
    """把四类不稳定内容换成占位符。

    `roots` 是 `(绝对路径, 占位符)`，按长度从长到短替换：工作区可能嵌在临时目录里，
    先换长的才不会留下「<tmp>/ws」这种半截结果。
    """
    text = text.replace("\r\n", "\n")
    for path, token in sorted(roots, key=lambda item: len(item[0]), reverse=True):
        if not path:
            continue
        for variant in {path, path.replace("/", "\\")}:
            text = text.replace(variant, token)
    text = _ELAPSED.sub("耗时 <elapsed> 秒", text)
    return _TIMESTAMP.sub("<time>", text)


def tree(root: Path) -> dict[str, str]:
    """工作区文件树：相对路径 → 内容 SHA-1。

    跳过 `.mcasset/`：状态文件含检出时间戳，同样不稳定；它的行为由语义断言覆盖。
    """
    result: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        if relative.startswith(".mcasset/"):
            continue
        result[relative] = hashlib.sha1(path.read_bytes()).hexdigest()
    return result


def _diff(name: str, expected: dict, actual: dict) -> str:
    lines = [f"快照不一致：{name}"]
    if len(expected["steps"]) != len(actual["steps"]):
        lines.append(f"  步数 {len(expected['steps'])} → {len(actual['steps'])}")
    for index, (exp, act) in enumerate(zip(expected["steps"], actual["steps"], strict=True), 1):
        if exp["code"] != act["code"]:
            lines.append(f"  第 {index} 步退出码 {exp['code']} → {act['code']}")
        for key, label in (("out", "stdout"), ("err", "stderr")):
            if exp[key] != act[key]:
                lines.append(f"  第 {index} 步 {label}：")
                diff = difflib.unified_diff(
                    exp[key].splitlines(), act[key].splitlines(), "期望", "实际", lineterm="", n=2
                )
                lines.extend(f"    {line}" for line in diff)
    if expected["tree"] != actual["tree"]:
        exp_tree, act_tree = expected["tree"], actual["tree"]
        missing = sorted(set(exp_tree) - set(act_tree))
        extra = sorted(set(act_tree) - set(exp_tree))
        changed = sorted(k for k in exp_tree if k in act_tree and exp_tree[k] != act_tree[k])
        if missing:
            lines.append(f"  缺失文件：{missing}")
        if extra:
            lines.append(f"  多出文件：{extra}")
        if changed:
            lines.append(f"  内容变化：{changed}")
    return "\n".join(lines)


def assert_matches(name: str, actual: dict) -> None:
    path = GOLDEN_DIR / f"{name}.json"
    payload = json.dumps(actual, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if os.environ.get(UPDATE_ENV) == "1":
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(payload, encoding="utf-8")
        return
    if not path.is_file():
        raise AssertionError(f"缺少快照 {path}；先以 {UPDATE_ENV}=1 生成并人工核对")
    expected = json.loads(path.read_text(encoding="utf-8"))
    if actual != expected:
        raise AssertionError(_diff(name, expected, actual))
