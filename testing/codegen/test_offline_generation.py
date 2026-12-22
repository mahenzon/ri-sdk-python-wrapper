import json
import shutil
from dataclasses import replace

import pytest
import yaml

from ri_sdk_codegen.codegen_params import CodegenParams
from ri_sdk_codegen.generate import generate, read_pages


@pytest.fixture()
def offline(tmp_path):
    base = CodegenParams()
    return replace(
        base,
        ri_sdk_python_types_dir=tmp_path / "types",
        output_py_script=tmp_path / "wrapper" / "sdk.py",
        generate_sdk=True,
    )


def test_staging_keeps_same_filenames_in_separate_directories(offline):
    wrapper = offline.output_py_script.with_name("__init__.py")
    generate(replace(offline, output_py_script=wrapper))
    init = (offline.ri_sdk_python_types_dir / "__init__.py").read_text()
    assert "class RoboIntellectSDK" in wrapper.read_text()
    assert "from .create_basic_result import CreateBasicResult" in init
    assert "class RoboIntellectSDK" not in init


def test_reject_duplicate_output_before_writing(offline):
    target = offline.ri_sdk_python_types_dir
    wrapper = target / ".." / "types" / "create_basic_result.py"
    with pytest.raises(ValueError, match="destination"):
        generate(replace(offline, output_py_script=wrapper))
    assert not target.exists()


def test_cleanup_preserves_handwritten_results(offline):
    target = offline.ri_sdk_python_types_dir
    generate(offline)
    manual = target / "manual_result.py"
    manual.write_text("answer = 42\n")
    stale = target / "stale_result.py"
    shutil.copyfile(target / "create_basic_result.py", stale)
    generate(offline)
    assert manual.read_text() == "answer = 42\n"
    assert not stale.exists()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("py_ctype", "c_int"),
        ("python_type", "int"),
        ("is_pointer", False),
        ("pointer_py_ctype", "POINTER"),
        ("shared_object_type", "unknown"),
    ],
)
def test_inconsistent_cached_types_are_rejected(offline, tmp_path, field, value):
    cache = tmp_path / "methods"
    shutil.copytree(offline.ri_sdk_codegen_methods_cache_dir, cache)
    path = cache / "RI_SDK_connector_i2c_ReadBytes/method.json"
    data = json.loads(path.read_bytes())
    buf = next(p for p in data["params"] if p["name"] == "buf")
    buf[field] = value
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="ReadBytes") as exc:
        generate(replace(offline, ri_sdk_codegen_methods_cache_dir=cache))
    assert field in str(exc.value)
    assert not offline.output_py_script.exists()


def test_cached_generation_applies_current_description_overrides(offline, tmp_path):
    options = yaml.safe_load(offline.methods_options_filepath.read_text())
    options["methods"]["descriptions"]["RI_SDK_DestroySDK"] = [
        {"values": ["New description."]}
    ]
    path = tmp_path / "options.yaml"
    path.write_text(yaml.safe_dump(options))
    generate(replace(offline, methods_options_filepath=path))
    assert "New description." in offline.output_py_script.read_text()


def test_offline_generation_rejects_stale_urls(offline, tmp_path):
    index = read_pages(offline.ri_sdk_pages_file_path)
    byte = "RI_SDK_connector_i2c_ReadByte"
    bulk = "RI_SDK_connector_i2c_ReadBytes"
    index[byte], index[bulk] = index[bulk], index[byte]
    path = tmp_path / "pages.txt"
    path.write_text("".join(f"{key} {url}\n" for key, url in index.items()))
    with pytest.raises(ValueError, match="--parse-docs"):
        generate(replace(offline, ri_sdk_pages_file_path=path))
    assert not offline.output_py_script.exists()


def test_wrapper_cannot_replace_the_offline_index(offline, tmp_path):
    path = tmp_path / "pages.txt"
    original = offline.ri_sdk_pages_file_path.read_bytes()
    path.write_bytes(original)
    params = replace(offline, ri_sdk_pages_file_path=path, output_py_script=path)
    with pytest.raises(ValueError, match="destination"):
        generate(params)
    assert path.read_bytes() == original
