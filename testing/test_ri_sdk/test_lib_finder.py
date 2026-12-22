from ctypes import cdll
from pathlib import Path

import pytest

from ri_sdk.contrib import get_lib
from ri_sdk.contrib.lib_finder import get_lib_path, validate_lib_filepath


@pytest.fixture()
def mocked_load_library(mocker):
    return mocker.patch.object(cdll, "LoadLibrary", autospec=True)


def test_unsupported_platform(mocker):
    mocker.patch("ri_sdk.contrib.lib_finder.platform.system", return_value="Darwin")
    with pytest.raises(RuntimeError, match="Unsupported platform 'Darwin'"):
        get_lib()


def test_explicit_file_takes_precedence(tmp_path, mocked_load_library):
    library = tmp_path / "custom.so"
    library.touch()
    result = get_lib(library_filepath=library, library_dir=tmp_path / "missing")
    assert result is mocked_load_library.return_value
    mocked_load_library.assert_called_once_with(str(library))


@pytest.mark.parametrize(
    ("system", "filename"), [("Linux", "librisdk.so"), ("Windows", "librisdk.dll")]
)
def test_library_dir_uses_platform_filename(
    system, filename, tmp_path, mocked_load_library, mocker, monkeypatch
):
    mocker.patch("ri_sdk.contrib.lib_finder.platform.system", return_value=system)
    monkeypatch.delenv("LIB_RISDK_SO_FILENAME", raising=False)
    monkeypatch.delenv("LIB_RISDK_DLL_FILENAME", raising=False)
    library = tmp_path / filename
    library.touch()
    result = get_lib(library_dir=str(tmp_path))
    assert result is mocked_load_library.return_value
    mocked_load_library.assert_called_once_with(str(library))


def test_missing_library_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        validate_lib_filepath(tmp_path / "missing.so")


def test_lib_path_precedence(tmp_path, monkeypatch):
    monkeypatch.delenv("LIB_RISDK_DIR", raising=False)
    monkeypatch.delenv("LIB_RISDK", raising=False)
    assert get_lib_path(None, tmp_path) == tmp_path
    monkeypatch.setenv("LIB_RISDK", str(tmp_path / "vendor"))
    assert get_lib_path(None, tmp_path) == tmp_path / "vendor"
    monkeypatch.setenv("LIB_RISDK_DIR", str(tmp_path / "configured"))
    assert get_lib_path(None, tmp_path) == tmp_path / "configured"
    assert get_lib_path("explicit", tmp_path) == Path("explicit")


@pytest.fixture()
def linux(mocker, monkeypatch, tmp_path):
    mocker.patch("ri_sdk.contrib.lib_finder.platform.system", return_value="Linux")
    monkeypatch.delenv("LIB_RISDK_DIR", raising=False)
    monkeypatch.delenv("LIB_RISDK", raising=False)
    module = "ri_sdk.contrib.lib_finder."
    monkeypatch.delenv("LIB_RISDK_SO_FILENAME", raising=False)
    mocker.patch(module + "LINUX_LIB_DEFAULT_PATH", str(tmp_path / "default"))
    mocker.patch(module + "LINUX_LEGACY_PATH", str(tmp_path / "legacy"))
    return tmp_path


def test_vendor_and_legacy_directories(linux, monkeypatch, mocked_load_library):
    monkeypatch.setenv("LIB_RISDK_DIR", str(linux / "configured"))
    monkeypatch.setenv("LIB_RISDK", str(linux / "vendor"))
    for name in ("legacy", "default", "vendor", "configured"):
        path = linux / name / "librisdk.so"
        path.parent.mkdir()
        path.touch()
        get_lib()
        mocked_load_library.assert_called_with(str(path))


@pytest.mark.parametrize("option", ["library_filepath", "library_dir"])
def test_explicit_missing_path_never_falls_back(
    linux,
    monkeypatch,
    mocked_load_library,
    option,
):
    monkeypatch.setenv("LIB_RISDK", str(linux))
    (linux / "librisdk.so").touch()
    with pytest.raises(FileNotFoundError, match="missing-path"):
        get_lib(**{option: linux / "missing-path"})
    mocked_load_library.assert_not_called()


def test_attempted_paths(linux, monkeypatch):
    monkeypatch.setenv("LIB_RISDK", str(linux / "vendor"))
    with pytest.raises(FileNotFoundError) as err:
        get_lib()
    for name in ("vendor", "default", "legacy"):
        assert str(linux / name / "librisdk.so") in str(err.value)


@pytest.mark.parametrize(
    "filename",
    ["../outside.so", "/other/outside.so", r"C:\sdk\outside.dll", r"..\outside.dll", ""],
)
def test_filename_override_cannot_escape_directory(
    linux, monkeypatch, mocked_load_library, filename
):
    monkeypatch.setenv("LIB_RISDK_SO_FILENAME", filename)
    with pytest.raises(ValueError, match="filename"):
        get_lib(library_dir=linux)
    mocked_load_library.assert_not_called()
    explicit = linux / "chosen.so"
    explicit.touch()
    get_lib(library_filepath=explicit)
    mocked_load_library.assert_called_once_with(str(explicit))


def test_filename_override_is_read_at_load_time(linux, monkeypatch, mocked_load_library):
    path = linux / "selected.so"
    path.touch()
    monkeypatch.setenv("LIB_RISDK_SO_FILENAME", path.name)
    get_lib(library_dir=linux)
    mocked_load_library.assert_called_once_with(str(path))
