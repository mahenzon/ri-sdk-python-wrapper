from ctypes import cdll
from pathlib import Path

import pytest

from ri_sdk.contrib import get_lib
from ri_sdk.contrib.lib_finder import get_lib_path, validate_lib_filepath


@pytest.fixture()
def lib_filepath(tmpdir):
    path = tmpdir.mkdir("libpath").join("lib.so")
    path.write("")
    return path


@pytest.fixture()
def mocked_load_library(mocker):
    return mocker.patch.object(cdll, "LoadLibrary", autospec=True)


class TestGetLib:
    @pytest.mark.parametrize("platform_name", ["Darwin"])
    def test_get_lib_unsupported_platform(self, platform_name, mocker):
        mocker.patch(
            "ri_sdk.contrib.lib_finder.platform.system",
            return_value=platform_name,
        )
        with pytest.raises(
            RuntimeError,
            match=f"Unsupported platform {platform_name!r}",
        ):
            get_lib()

    def test_get_predefined_lib(self, lib_filepath, mocked_load_library):
        res = get_lib(library_filepath=lib_filepath)
        assert res is mocked_load_library.return_value
        mocked_load_library.assert_called_once_with(str(lib_filepath))

    @pytest.mark.parametrize("platform_name", ["Linux", "Windows"])
    def test_library_dir_defined(
        self,
        mocker,
        tmpdir,
        mocked_load_library,
        platform_name,
    ):
        mocker.patch(
            "ri_sdk.contrib.lib_finder.platform.system",
            return_value=platform_name,
        )
        mock_validate_lib_filepath = mocker.patch(
            "ri_sdk.contrib.lib_finder.validate_lib_filepath",
        )
        # Create a temporary directory for the library_dir
        library_dir = tmpdir.mkdir("library_dir")

        # Call the get_lib function with the library_dir parameter
        res = get_lib(library_dir=str(library_dir))
        assert res is mocked_load_library.return_value

        mock_validate_lib_filepath.assert_called_once()


class TestValidateLibFilepath:
    def test_valid_lib_filepath_raises(self):
        lib_filepath = Path("path/to/nonexistent_lib.so")
        assert lib_filepath.is_file() is False

        with pytest.raises(FileNotFoundError):
            validate_lib_filepath(lib_filepath)


class TestGetLibPath:
    def test_lib_path_with_defined_env(self, monkeypatch):
        new_path = "some/path/to/binary"
        monkeypatch.setenv("LIB_RISDK_DIR", new_path)

        library_dir = None
        default_lib_dir_path = Path("/default/path")

        result = get_lib_path(library_dir, default_lib_dir_path)

        assert result == Path(new_path)

    def test_lib_path_not_defined_in_env(self, monkeypatch):
        monkeypatch.delenv("LIB_RISDK_DIR", raising=False)
        monkeypatch.delenv("LIB_RISDK", raising=False)

        library_dir = None
        default_lib_dir_path = Path("/default/path")

        result = get_lib_path(library_dir, default_lib_dir_path)

        assert result == default_lib_dir_path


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
