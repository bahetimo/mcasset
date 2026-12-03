"""导出产物的输出路径、路径安全与空间检查。

这些判定只依赖路径与目标集合，不接触仓库或工作区；单独放一层是为了让
`app.export` 的编排读起来是一条线，而不是被十几条校验打断。
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterable, Mapping

from .. import manifest, paths
from ..errors import EXIT_NO_SPACE, EXIT_OUTPUT_EXISTS, EXIT_PARTIAL, EXIT_USAGE, McassetError


def output_path(raw: str | None, root: str, version: str) -> str:
    """默认落在当前目录的 `<安全版本号>.zip`；显式路径按当前目录解析。"""
    if raw is not None:
        text = raw.strip()
        if not text or text.endswith(("/", "\\")):
            raise McassetError(
                EXIT_USAGE,
                "输出路径必须是文件路径。",
                "请给出文件名，例如 1.20.1.zip。",
            )
        return paths.normalize(text)
    return paths.join(root, manifest.cache_name(version)[:-5] + ".zip")


def check_output(
    output: str,
    version: str,
    force: bool,
    *,
    repo_root: str | None = None,
) -> None:
    """输出本身的约束：不得是目录、默认不覆盖、仓库导出不得写进仓库。"""
    if paths.is_dir(output):
        raise McassetError(
            EXIT_USAGE,
            f"输出路径是一个目录：{paths.display(output)}。",
            f"请给出文件名，例如 {paths.display(paths.join(output, version + '.zip'))}。",
        )
    if paths.is_file(output) and not force:
        raise McassetError(
            EXIT_OUTPUT_EXISTS,
            f"输出文件已存在：{paths.display(output)}。",
            "加 --force 覆盖，或用 --output 指定其他路径。",
        )
    if repo_root is not None:
        if _is_within(output, repo_root):
            raise McassetError(
                EXIT_USAGE,
                f"输出路径位于仓库内：{paths.display(output)}。",
                "仓库只读，请用 --output 指定仓库外的路径。",
            )
        if os.path.normcase(output) == os.path.normcase(manifest.cache_path(version)):
            raise McassetError(
                EXIT_USAGE,
                f"输出路径与清单缓存重合：{paths.display(output)}。",
                "请换一个输出路径。",
            )


def check_output_overlap(output: str, target: Iterable[str], root: str) -> None:
    """输出不能落在本次要写入的某个条目上，否则会覆盖源文件。"""
    wanted = os.path.normcase(output)
    for path in target:
        if os.path.normcase(f"{root}/{path}") == wanted:
            raise McassetError(
                EXIT_USAGE,
                f"输出路径与导出内容重合：{paths.display(output)}。",
                "请换一个输出路径，避免覆盖源文件。",
            )


def check_output_not_in_state(output: str, state_paths: Iterable[str], root: str) -> None:
    """工作区导出：状态记录里的任何路径都不能当输出，包括已缺失的。"""
    wanted = os.path.normcase(output)
    for path in state_paths:
        if os.path.normcase(f"{root}/{path}") == wanted:
            raise McassetError(
                EXIT_USAGE,
                f"输出路径与状态记录中的文件重合：{paths.display(output)}。",
                "请换一个输出路径，避免覆盖工作区文件。",
            )


def check_safe_paths(target: Iterable[str]) -> None:
    """条目名的字面校验；命中即整次失败，不跳过、不静默产出残缺包。"""
    for path in target:
        if _unsafe(path):
            raise McassetError(
                EXIT_PARTIAL,
                f"清单中的路径不合法，无法安全导出：{path}。",
                "该路径可能逃出解压目录；请检查仓库的索引或 jar 是否被篡改。",
            )


def check_space(sizes: Mapping[str, int], output: str, compress: bool) -> None:
    """写入前核对输出卷空间；不足时一个字节都不写，也不创建 `.part`。"""
    content = sum(sizes.values())
    need = content * 101 // 100 + len(sizes) * 512 if compress else content + len(sizes) * 512
    free = _free_at(output)
    if need > free:
        raise McassetError(
            EXIT_NO_SPACE,
            "输出卷剩余空间不足。",
            f"需要 {need} 字节，可用 {free} 字节；请清理磁盘，或加 --only 缩小范围后重试。",
        )


def _is_within(path: str, root: str) -> bool:
    parent = os.path.normcase(root.rstrip("/")) + os.sep
    return os.path.normcase(path).startswith(parent)


def _unsafe(path: str) -> bool:
    if not path or path.startswith(("/", "\\")):
        return True
    if re.match(r"^[A-Za-z]:", path):
        return True
    if "\\" in path:
        return True
    if any(part == ".." for part in path.split("/")):
        return True
    return any(ord(char) < 32 for char in path)


def _free_at(path: str) -> int:
    """从输出路径向上找到最近的已存在目录，查它所在卷的剩余空间。"""
    probe = os.path.dirname(path)
    while probe and not paths.is_dir(probe):
        parent = os.path.dirname(probe)
        if parent == probe:
            break
        probe = parent
    return paths.free_bytes(probe or path)
