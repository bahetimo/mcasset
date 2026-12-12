"""发布附件的校验和清单：条目选择、文本渲染与写文件。

清单是给用户自证完整性用的，格式必须能被 GNU `sha256sum -c` 与
`shasum -a 256 -c` 直接解析。编码与换行因此在这里定死：PowerShell 的 `>`
在 5.1 与 7 上是两种编码，交给 shell 写清单，runner 一升级就静默失效。

本模块只回答「清单内容对不对」：不判断该不该发布，也不碰 git、网络与构建。
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

CHUNK = 1024 * 1024

# sha256sum 认两个空格；一个空格会被它拒绝，是「文件名含空格」的容错写法。
SEPARATOR = "  "


# --- 选择 -----------------------------------------------------------------------


def choose(root: Path, patterns: Sequence[str]) -> tuple[list[Path], list[str]]:
    """按模式选出要进清单的文件，返回（按文件名升序的文件，违规列表）。

    每个模式必须恰好命中一个普通文件：多命中说明目录里混进了别的产物，
    少命中说明预期的产物没构建出来，两者都该在发布前停下。
    """
    chosen: list[Path] = []
    problems: list[str] = []
    for pattern in patterns:
        hits = sorted(root.glob(pattern))
        if not hits:
            problems.append(f"模式 {pattern} 没有命中任何文件")
            continue
        if len(hits) > 1:
            listed = "、".join(path.name for path in hits)
            problems.append(f"模式 {pattern} 命中 {len(hits)} 项，只允许一个：{listed}")
            continue
        target = hits[0]
        if target.is_symlink():
            problems.append(f"{target.name} 是符号链接，清单只收普通文件")
        elif not target.is_file():
            problems.append(f"{target.name} 不是普通文件")
        elif any(existing.name == target.name for existing in chosen):
            problems.append(f"{target.name} 被多个模式命中，清单里只允许出现一次")
        else:
            chosen.append(target)
    return sorted(chosen, key=lambda path: path.name), problems


# --- 渲染 -----------------------------------------------------------------------


def digest(path: Path) -> str:
    """分块读，峰值内存不随文件体积增长。"""
    reader = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(CHUNK), b""):
            reader.update(block)
    return reader.hexdigest()


def entries(files: Sequence[Path]) -> list[tuple[str, str]]:
    """文件名与它的 SHA-256，供 `render` 使用。"""
    return [(path.name, digest(path)) for path in files]


def render(items: Sequence[tuple[str, str]]) -> str:
    """`<摘要><两个空格><文件名>` 逐行，按文件名升序，末行也带换行。"""
    ordered = sorted(items, key=lambda item: item[0])
    return "".join(f"{value}{SEPARATOR}{name}\n" for name, value in ordered)


# --- 写文件 ---------------------------------------------------------------------


def save(target: Path, text: str) -> list[str]:
    """UTF-8 无 BOM、LF 换行地写入；先写同目录临时文件再替换，不留半份。"""
    if not target.parent.is_dir():
        return [f"目标目录不存在：{target.parent}"]
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            "w",
            encoding="utf-8",
            newline="\n",
            dir=target.parent,
            prefix=target.name + ".",
            suffix=".tmp",
            delete=False,
        ) as handle:
            handle.write(text)
            temporary = Path(handle.name)
        os.replace(temporary, target)
    except OSError as error:
        return [f"写入 {target} 失败：{error}"]
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()
    return []


# --- 入口 -----------------------------------------------------------------------


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="sums", description="生成发布附件的校验和清单（sha256sum 兼容）"
    )
    parser.add_argument("root", type=Path, help="附件所在目录")
    parser.add_argument("--output", type=Path, required=True, help="清单的写入路径")
    parser.add_argument(
        "--include",
        action="append",
        default=[],
        metavar="模式",
        help="要收进清单的文件模式，可重复给；每个模式必须恰好命中一个文件",
    )
    options = parser.parse_args(argv)
    if not options.include:
        print("清单未生成：至少给一个 --include 模式", file=sys.stderr)
        return 1
    files, problems = choose(options.root, options.include)
    if problems:
        for item in problems:
            print(f"清单未生成：{item}", file=sys.stderr)
        return 1
    problems = save(options.output, render(entries(files)))
    if problems:
        for item in problems:
            print(f"清单未生成：{item}", file=sys.stderr)
        return 1
    print(f"已写入 {options.output}：{len(files)} 项")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
