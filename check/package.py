"""独立可执行文件的构建输入与产物判定。

构建输入是三份生成出来的文本：入口脚本、版本资源、`.spec`。产物判定只看
数据——读回的版本、字节数、三次启动耗时、缺失模块警告——一律「输入 →
`list[str]`」，空列表通过。调用 PyInstaller 与打印由 `gate.py` 的编排负责，
本模块不判断平台，也不读版本号：那些是门禁的前置。
"""

from __future__ import annotations

import ctypes
import re
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

NAME = "mcasset"
DESCRIPTION = "从本地已安装的 Minecraft 版本中提取资源的命令行工具"

SIZE_LIMIT = 15 * 1024 * 1024
STARTUP_LIMIT = 3.0
SAMPLES = 3

FIELDS = ("FileVersion", "ProductVersion")

# 资源里的字符串表按 en-US + Unicode 写，读回时用同一个键。
TABLE = r"\StringFileInfo\040904B0"

ENTRY_TEXT = """from mcasset.cli import entry

raise SystemExit(entry())
"""

_VERSION = re.compile(r"^\d+\.\d+\.\d+$")


# --- 构建输入 -------------------------------------------------------------------


def artifact_name(version: str) -> str:
    """产物名：平台与位数写进文件名，下载下来不用再问。"""
    return f"{NAME}-{version}-windows-x64.exe"


def version_tuple(version: str) -> tuple[int, int, int, int] | None:
    """`X.Y.Z` → 四段版本号；格式不对返回 None，不悄悄补成 0。"""
    if not _VERSION.match(version):
        return None
    major, minor, patch = (int(part) for part in version.split("."))
    return (major, minor, patch, 0)


def version_problems(version: str) -> list[str]:
    """版本必须是三段数字：四段号从这里派生，含糊的版本写不进资源。"""
    if version_tuple(version) is None:
        return [f"版本号 {version} 不是 X.Y.Z 形式，无法写入资源版本"]
    return []


def version_text(version: str) -> str:
    """PyInstaller 的版本资源脚本：四段号与两个字符串字段都跟版本走。"""
    numbers = version_tuple(version) or (0, 0, 0, 0)
    rows = "\n".join(
        [
            '          StringStruct("CompanyName", "bahetimo"),',
            f'          StringStruct("FileDescription", "{DESCRIPTION}"),',
            f'          StringStruct("FileVersion", "{version}"),',
            f'          StringStruct("InternalName", "{NAME}"),',
            '          StringStruct("LegalCopyright", "MIT"),',
            f'          StringStruct("OriginalFilename", "{NAME}.exe"),',
            f'          StringStruct("ProductName", "{NAME}"),',
            f'          StringStruct("ProductVersion", "{version}")',
        ]
    )
    return (
        "VSVersionInfo(\n"
        "  ffi=FixedFileInfo(\n"
        f"    filevers={numbers},\n"
        f"    prodvers={numbers},\n"
        "    mask=0x3f,\n"
        "    flags=0x0,\n"
        "    OS=0x40004,\n"
        "    fileType=0x1,\n"
        "    subtype=0x0,\n"
        "    date=(0, 0)\n"
        "  ),\n"
        "  kids=[\n"
        "    StringFileInfo([\n"
        "      StringTable(\n"
        '        "040904B0",\n'
        "        [\n"
        f"{rows}\n"
        "        ]\n"
        "      )\n"
        "    ]),\n"
        '    VarFileInfo([VarStruct("Translation", [1033, 1200])])\n'
        "  ]\n"
        ")\n"
    )


def spec_text(entry: Path, source: Path, version_file: Path, icon: Path | None) -> str:
    """onefile 的 `.spec`：只把 `src/` 放进搜索路径，不产 `COLLECT`。"""
    keywords = [
        f"name={NAME!r}",
        "console=True",
        "debug=False",
        "strip=False",
        "upx=False",
        "bootloader_ignore_signals=False",
        f"version={str(version_file)!r}",
    ]
    if icon is not None:
        keywords.append(f"icon={str(icon)!r}")
    joined = ",\n    ".join(keywords)
    return (
        "# 由 check/package.py 生成，不入库。\n"
        "a = Analysis(\n"
        f"    [{str(entry)!r}],\n"
        f"    pathex=[{str(source)!r}],\n"
        "    binaries=[],\n"
        "    datas=[],\n"
        "    hiddenimports=[],\n"
        "    hookspath=[],\n"
        "    runtime_hooks=[],\n"
        "    excludes=[],\n"
        "    noarchive=False,\n"
        ")\n"
        "pyz = PYZ(a.pure)\n"
        "exe = EXE(\n"
        "    pyz,\n"
        "    a.scripts,\n"
        "    a.binaries,\n"
        "    a.datas,\n"
        "    [],\n"
        f"    {joined},\n"
        ")\n"
    )


def prepare(work: Path, source: Path, version: str, icon: Path | None) -> Path:
    """写出入口脚本、版本资源与 `.spec`，返回 `.spec` 的路径。"""
    work.mkdir(parents=True, exist_ok=True)
    entry = work / "entry.py"
    entry.write_text(ENTRY_TEXT, encoding="utf-8")
    resource = work / "version.txt"
    resource.write_text(version_text(version), encoding="utf-8")
    spec = work / f"{NAME}.spec"
    spec.write_text(spec_text(entry, source, resource, icon), encoding="utf-8")
    return spec


def launch(spec: Path, work: Path, dist: Path) -> int:
    """调用 PyInstaller 构建 onefile；返回它的退出码。"""
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--distpath",
        str(dist),
        "--workpath",
        str(work / "build"),
        "--noconfirm",
        "--log-level",
        "WARN",
        str(spec),
    ]
    return subprocess.call(command, cwd=work)


def rename(dist: Path, version: str) -> Path:
    """把 `mcasset.exe` 改成带版本与平台的名字；返回改名后的路径。

    PyInstaller 的 `name=` 只给无后缀的主名，平台与版本写进文件名是分发的
    需要，所以在构建之后改一次。
    """
    built = dist / f"{NAME}.exe"
    target = dist / artifact_name(version)
    if built.is_file():
        built.replace(target)
    return target


def warnings(work: Path) -> str:
    """PyInstaller 的缺失模块警告；没有这份文件按空处理。"""
    path = work / "build" / NAME / f"warn-{NAME}.txt"
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


# --- 产物判定 -------------------------------------------------------------------


def resource_problems(path: Path, version: str) -> list[str]:
    """资源版本读回：两个字段都等于版本，读不到也算违规。"""
    problems: list[str] = []
    for field in FIELDS:
        found = file_version(path, field)
        if not found:
            problems.append(f"资源版本读不到 {field}")
        elif found != version:
            problems.append(f"资源版本 {field} 是 {found}，期望 {version}")
    return problems


def size_problems(size: int, limit: int = SIZE_LIMIT) -> list[str]:
    if size > limit:
        return [f"体积 {size / 1024 / 1024:.1f} MiB 超过上限 {limit / 1024 / 1024:.1f} MiB"]
    return []


def median(samples: Sequence[float]) -> float:
    """中位数：样本为偶数时取中间两个的均值。"""
    ordered = sorted(samples)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2


def startup_problems(samples: Sequence[float], limit: float = STARTUP_LIMIT) -> list[str]:
    """启动中位数超限即违规；采样不足说明测法坏了，同样违规。"""
    if len(samples) < SAMPLES:
        return [f"启动只采到 {len(samples)} 次，不足以取中位数"]
    value = median(samples)
    if value > limit:
        listing = "、".join(f"{item:.3f}" for item in samples)
        return [f"启动中位数 {value:.3f} 秒超过上限 {limit:.1f} 秒：{listing}"]
    return []


def warn_problems(text: str) -> list[str]:
    """缺失模块警告里出现本项目名，说明有 import 没被收集进包。"""
    hits = [line.strip() for line in text.splitlines() if NAME in line]
    return [f"缺失模块警告涉及本程序：{line}" for line in hits]


def file_version(path: Path, field: str = "FileVersion") -> str:
    """读 PE 资源里的字符串字段；读不到返回空串。"""
    library = _version_library()
    if library is None or not path.is_file():
        return ""
    size = library.GetFileVersionInfoSizeW(str(path), None)
    if not size:
        return ""
    buffer = ctypes.create_string_buffer(size)
    if not library.GetFileVersionInfoW(str(path), 0, size, buffer):
        return ""
    pointer = ctypes.c_void_p()
    length = ctypes.c_uint32()
    if not library.VerQueryValueW(
        buffer, TABLE + "\\" + field, ctypes.byref(pointer), ctypes.byref(length)
    ):
        return ""
    if not length.value:
        return ""
    return ctypes.wstring_at(pointer.value, length.value).split("\x00")[0]


def _version_library() -> Any:
    """version.dll 的原型声明；非 Windows 返回 None。"""
    loader = getattr(ctypes, "WinDLL", None)
    if loader is None:
        return None
    library = loader("version", use_last_error=True)
    library.GetFileVersionInfoSizeW.restype = ctypes.c_uint32
    library.GetFileVersionInfoSizeW.argtypes = [
        ctypes.c_wchar_p,
        ctypes.POINTER(ctypes.c_uint32),
    ]
    library.GetFileVersionInfoW.restype = ctypes.c_int
    library.GetFileVersionInfoW.argtypes = [
        ctypes.c_wchar_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
    ]
    library.VerQueryValueW.restype = ctypes.c_int
    library.VerQueryValueW.argtypes = [
        ctypes.c_void_p,
        ctypes.c_wchar_p,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_uint32),
    ]
    return library
