from __future__ import annotations

import os
import platform
from ctypes import CDLL, cdll
from pathlib import Path, PureWindowsPath
from typing import Union

LibDirType = Union[Path, str, None]

# Retained for callers importing the original directory setting.
LIB_RISDK_PATH = os.getenv("LIB_RISDK_DIR")
LIB_RISDK_DLL_FILENAME = "librisdk.dll"
LIB_RISDK_SO_FILENAME = "librisdk.so"
WINDOWS_LIB_DEFAULT_PATH = os.getenv(
    "WINDOWS_LIB_DEFAULT_PATH",
    r"C:\Program Files (x86)\RoboIntellect\ri_sdk\ri_sdk_x64",
)
LINUX_LIB_DEFAULT_PATH = os.getenv(
    "LINUX_LIB_DEFAULT_PATH",
    "/usr/local/robointellect_sdk/ri_sdk",
)
LINUX_LEGACY_PATH = "/usr/local/robohand_remote_control"


def validate_lib_filepath(lib_filepath: Path) -> None:
    if not lib_filepath.is_file():
        raise FileNotFoundError(lib_filepath)


def get_lib_path(library_dir: LibDirType, default_lib_dir_path: Path) -> Path:
    if library_dir is not None:
        return Path(library_dir)
    directory = os.getenv("LIB_RISDK_DIR") or os.getenv("LIB_RISDK")
    return Path(directory) if directory else default_lib_dir_path


def get_lib_name_and_default_path() -> tuple[str, Path]:
    system = platform.system()
    if system == "Windows":
        return os.getenv("LIB_RISDK_DLL_FILENAME", LIB_RISDK_DLL_FILENAME), Path(
            WINDOWS_LIB_DEFAULT_PATH
        )
    if system == "Linux":
        return os.getenv("LIB_RISDK_SO_FILENAME", LIB_RISDK_SO_FILENAME), Path(
            LINUX_LIB_DEFAULT_PATH
        )
    msg = f"Unsupported platform {system!r}"
    raise RuntimeError(msg)


def _candidates(library_dir: LibDirType, library_filepath: LibDirType) -> list[Path]:
    if library_filepath is not None:
        return [Path(library_filepath)]
    filename, default = get_lib_name_and_default_path()
    # Check both slash styles, drive prefixes and parent traversal on all hosts.
    if filename in {"", ".."} or PureWindowsPath(filename).name != filename:
        msg = "Expected a filename. For a path, use library_filepath."
        raise ValueError(msg)
    if library_dir is not None:
        return [Path(library_dir) / filename]
    directories = [
        os.getenv("LIB_RISDK_DIR"),
        os.getenv("LIB_RISDK"),
        str(default),
    ]
    if platform.system() == "Linux":
        directories.append(LINUX_LEGACY_PATH)
    return list(dict.fromkeys(Path(d) / filename for d in directories if d))


def get_lib(
    *,
    library_dir: LibDirType = None,
    library_filepath: LibDirType = None,
) -> CDLL:
    """Load an explicit file or directory, otherwise search SDK installation paths."""
    paths = _candidates(library_dir, library_filepath)
    for path in paths:
        try:
            validate_lib_filepath(path)
        except FileNotFoundError:
            continue
        # A relative filename alone would trigger the system loader's search path.
        return cdll.LoadLibrary(str(path.absolute()))
    tried = ", ".join(map(str, paths))
    msg = f"RI SDK library missing. Tried {tried}. Install RI SDK or set LIB_RISDK."
    raise FileNotFoundError(msg)
