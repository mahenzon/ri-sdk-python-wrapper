import json
from pathlib import Path

import pytest
import requests

from ri_sdk_codegen.check_header import check_header
from ri_sdk_codegen.codegen_params import CodegenParams, get_params
from ri_sdk_codegen.crawl_for_urls import discover_methods
from ri_sdk_codegen.doc_page_crawler import DocPageCrawler
from ri_sdk_codegen.generate import check_inventory, generate, publish, read_pages
from ri_sdk_codegen.types import MethodSDK
from testing.contract import API

PAGES = CodegenParams().ri_sdk_pages_file_path


def test_cli_preserves_defaults_and_explicit_paths(tmp_path):
    assert get_params([]) == get_params(["--sort-methods"]) == CodegenParams()
    pages = tmp_path / "pages.txt"
    wrapper = tmp_path / "sdk.py"
    params = get_params(
        [
            "--generate-sdk",
            "--base-url",
            "https://example.org/",
            "--docs-entry-path",
            "/api",
            "--pages-urls-filepath",
            str(pages),
            "--output-py-script",
            str(wrapper),
        ]
    )
    assert params.docs_crawl_start_url == "https://example.org/api"
    assert params.generate_sdk
    assert not params.parse_docs
    assert params.ri_sdk_pages_file_path == pages
    assert params.output_py_script == wrapper


def response(html, code=200):
    result = requests.Response()
    result.url = "https://robointellect.ru/docs/172"
    result.status_code = code
    result._content = html.encode()
    return result


def test_discovery_uses_final_host_and_deduplicates_menu(mocker):
    link = '<a href="/docs/174">RI_SDK_InitSDK</a>'
    html = link * 2 + '<a href="/docs/search">Search</a>'
    mocker.patch("requests.get", return_value=response(html))
    assert discover_methods("https://old.example.org") == {
        "RI_SDK_InitSDK": "https://robointellect.ru/docs/174",
    }


@pytest.mark.parametrize(
    ("html", "code", "error"),
    [
        ("", 200, ValueError),
        ("", 503, requests.HTTPError),
        (
            '<a href="/docs/1">RI_SDK_A</a><a href="/docs/1">RI_SDK_B</a>',
            200,
            ValueError,
        ),
    ],
)
def test_invalid_index(mocker, html, code, error):
    mocker.patch("requests.get", return_value=response(html, code))
    with pytest.raises(error):
        discover_methods("https://example.org")


def test_whitespace_and_incorrect_summary(mocker):
    html = """
    <meta charset="utf-8"><h1>RI_SDK_InitSDK</h1>
    <pre>RI_SDK_InitSDK(errorTex)</pre>
    <h2 id="описание-метода"></h2>
    <p>Initialize.</p>
    <p>Second paragraph.</p>
    <h2 id="параметры-и-возвращаемые-значения"></h2>
    <table><tr><th>name</th></tr>
    <tr><td>logLevel</td><td>int (тип C)</td><td>int</td><td>Level</td></tr>
    </table>"""
    mocker.patch("requests.get", return_value=response(html))
    method = DocPageCrawler("https://example.org").prepare_method_sdk_info()
    assert [b.values for b in method.description_blocks] == [
        ["Initialize."],
        ["Second paragraph."],
    ]
    assert method.params[0].name == "logLevel"


def test_reject_duplicate_even_if_method_count_matches():
    names = list(API)
    names[-1] = names[0]
    with pytest.raises(ValueError, match="API mismatch"):
        check_inventory(names, API)


@pytest.mark.parametrize(
    ("description", "error"),
    [
        ("", "Empty method description"),
        ("<p>Initialize.</p>", "Missing parameter table"),
    ],
)
def test_missing_content_cannot_come_from_a_later_section(mocker, description, error):
    html = f"""
    <meta charset="utf-8"><h1>RI_SDK_InitSDK</h1>
    <h2 id="описание-метода"></h2>{description}
    <h2 id="параметры-и-возвращаемые-значения"></h2>
    <h2>Examples</h2><p>Example.</p><table></table>
    """
    mocker.patch("requests.get", return_value=response(html))
    with pytest.raises(ValueError, match=error):
        DocPageCrawler("https://example.org").prepare_method_sdk_info()


@pytest.mark.parametrize(
    ("expected", "received"),
    [
        ("RI_SDK_connector_i2c_ExtendToModel", "RI_SDK_connector_i2c_Extend"),
        ("RI_SDK_connector_i2c_CloseAll", "RI_SDK_connector_i2c_Close"),
        ("RI_SDK_connector_i2c_ReadBytes", "RI_SDK_connector_i2c_ReadByte"),
        ("RI_SDK_connector_i2c_WriteBytes", "RI_SDK_connector_i2c_WriteByte"),
        ("RI_SDK_sigmod_PWM_ExtendToModel", "RI_SDK_sigmod_PWM_Extend"),
        ("RI_SDK_exec_ServoDrive_ExtendToModel", "RI_SDK_exec_ServoDrive_Extend"),
        ("RI_SDK_exec_ServoDrive_TurnWithRelativeSpeed", "RI_SDK_exec_ServoDrive_Turn"),
        (
            "RI_SDK_exec_ServoDrive_RotateWithRelativeSpeed",
            "RI_SDK_exec_ServoDrive_Rotate",
        ),
        ("RI_SDK_exec_RServoDrive_ExtendToModel", "RI_SDK_exec_RServoDrive_Extend"),
        (
            "RI_SDK_exec_RServoDrive_RotateByPulseOverTime",
            "RI_SDK_exec_RServoDrive_RotateByPulse",
        ),
        (
            "RI_SDK_exec_RServoDrive_RotateWithRelativeSpeedOverTime",
            "RI_SDK_exec_RServoDrive_RotateWithRelativeSpeed",
        ),
        ("RI_SDK_exec_RGB_LED_ExtendToModel", "RI_SDK_exec_RGB_LED_Extend"),
        (
            "RI_SDK_sensor_VoltageSensor_ExtendToModel",
            "RI_SDK_sensor_VoltageSensor_Extend",
        ),
    ],
)
def test_wrong_heading_cannot_prune_cache(tmp_path, mocker, expected, received):
    cache = tmp_path / "methods"
    for name in (expected, "RI_SDK_Obsolete"):
        directory = cache / name
        directory.mkdir(parents=True)
        (directory / "method.json").write_text("original")
        (directory / "options.yaml").write_text("params: {}")
    params = CodegenParams(
        ri_sdk_codegen_methods_cache_dir=cache,
        parse_docs=True,
        remove_unknown_methods_cache=True,
    )
    files = {path: path.read_bytes() for path in cache.rglob("*") if path.is_file()}
    pages = read_pages(PAGES)
    mocker.patch(
        "ri_sdk_codegen.generate.read_pages",
        return_value={expected: pages[expected], **pages},
    )
    method = mocker.Mock(name="redirect")
    method.name = received
    mocker.patch.object(DocPageCrawler, "prepare_method_sdk_info", return_value=method)
    with pytest.raises(ValueError, match=f"expected {expected}, received {received}"):
        generate(params)
    assert files == {
        path: path.read_bytes() for path in cache.rglob("*") if path.is_file()
    }


def test_cache_pruning_skips_symlinks_and_preserves_overrides(tmp_path, mocker):
    name = "RI_SDK_InitSDK"
    original = CodegenParams().ri_sdk_codegen_methods_cache_dir / name / "method.json"
    method = MethodSDK.model_validate_json(original.read_bytes())
    mocker.patch.object(DocPageCrawler, "prepare_method_sdk_info", return_value=method)
    (tmp_path / "api.json").write_text(json.dumps({name: API[name]}))
    (tmp_path / "pages.txt").write_text(f"{name} {method.url}")
    (tmp_path / "options.yaml").write_text("methods: {}")
    cache = tmp_path / "methods"
    stale = cache / "RI_SDK_Stale"
    stale.mkdir(parents=True)
    (stale / "method.json").write_text("stale")
    (stale / "options.yaml").write_text("preserve")
    outside = tmp_path / "method.json"
    outside.write_text("unrelated")
    (cache / "RI_SDK_LinkedDir").symlink_to(tmp_path, target_is_directory=True)
    linked = cache / "RI_SDK_LinkedFile" / "method.json"
    linked.parent.mkdir()
    linked.symlink_to(outside)

    generate(
        CodegenParams(
            parse_docs=True,
            remove_unknown_methods_cache=True,
            ri_sdk_codegen_dir=tmp_path,
            ri_sdk_codegen_methods_cache_dir=cache,
            methods_options_filepath=tmp_path / "options.yaml",
            ri_sdk_pages_file_path=tmp_path / "pages.txt",
        )
    )
    assert outside.read_text() == "unrelated"
    assert linked.is_symlink()
    assert not (stale / "method.json").exists()
    assert (stale / "options.yaml").read_text() == "preserve"
    assert (cache / name / "method.json").is_file()


@pytest.mark.parametrize("linked", [".", "RI_SDK_InitSDK", "RI_SDK_InitSDK/method.json"])
def test_refresh_rejects_symlinked_cache_entries_before_fetching(
    tmp_path, mocker, linked
):
    cache = tmp_path / "cache"
    link = cache / linked
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(tmp_path / "outside", target_is_directory=link.suffix != ".json")
    fetch = mocker.patch("requests.get", side_effect=AssertionError)
    with pytest.raises(ValueError, match="symlinked cache"):
        generate(CodegenParams(parse_docs=True, ri_sdk_codegen_methods_cache_dir=cache))
    fetch.assert_not_called()
    assert link.is_symlink()


def test_rollback(tmp_path, mocker):
    original = tmp_path / "original"
    original.write_text("before")
    second = tmp_path / "failure"
    replace_file = Path.replace

    def fail(source, target) -> Path:
        if target == second:
            raise PermissionError
        return replace_file(source, target)

    mocker.patch.object(Path, "replace", fail)
    with pytest.raises(PermissionError):
        publish({original: "after", second: "fail"})
    assert original.read_text() == "before"
    assert not second.exists()


def test_committed_index_has_one_reviewed_alias():
    labels = set(read_pages(PAGES))
    assert labels - API.keys() == {"RI_SDK_sensor_VoltageSensor_Shunt"}
    assert API.keys() - labels == {"RI_SDK_sensor_VoltageSensor_VoltageShunt"}


def test_header_comparison_catches_output_pointer_changes():
    name = "RI_SDK_connector_i2c_ReadBytes"
    api = {name: API[name]}
    header = (
        f"extern int {name}(int descriptorC, uint8_t addrC, "
        "long long unsigned int* bufferPtrC, int lengthC, "
        "int* readedBytesLengthC, char* errorTextC);\n"
        "extern void RI_SDK_FreeMemorySDK(char* pointer);"
    )
    assert check_header(header, api) == ["RI_SDK_FreeMemorySDK"]
    with pytest.raises(ValueError, match="Unexpected declaration"):
        check_header(header.replace("int* bufferPtrC", "int bufferPtrC"), api)
    with pytest.raises(ValueError, match="Missing declarations"):
        check_header("", api)


def test_repeated_abi_types_have_a_reviewed_native_order():
    for symbol, spec in API.items():
        types = spec["abi"].split(", ")
        if len(types) != len(set(types)):
            names = spec["native_order"].split()
            assert len(set(names)) == len(names) == len(types), symbol


def test_header_comparison_rejects_reordered_integer_arguments():
    name = "RI_SDK_exec_ServoDrive_TurnWithRelativeSpeed"
    api = {name: API[name]}
    header = (
        f"extern int {name}(int descriptor, int angle, int speed, "
        "_Bool async, char* errorTextC);"
    )
    assert check_header(header, api) == []
    with pytest.raises(ValueError, match="order.*TurnWithRelativeSpeed"):
        check_header(header.replace("int angle, int speed", "int speed, int angle"), api)


def test_duplicate_after_alias_is_rejected(mocker, tmp_path):
    pages = read_pages(PAGES)
    pages["RI_SDK_sensor_VoltageSensor_VoltageShunt"] = "https://example.org/copy"
    mocker.patch("ri_sdk_codegen.generate.discover_methods", return_value=pages)
    with pytest.raises(ValueError, match="API mismatch"):
        generate(
            CodegenParams(
                update_links=True, ri_sdk_pages_file_path=tmp_path / "pages.txt"
            )
        )


def test_unexpected_columns(mocker):
    html = """
    <meta charset="utf-8"><h1>RI_SDK_InitSDK</h1>
    <h2 id="описание-метода"></h2><p>Initialize.</p>
    <h2 id="параметры-и-возвращаемые-значения"></h2>
    <table><tr><th>name</th></tr><tr><td>missing type</td></tr></table>"""
    mocker.patch("requests.get", return_value=response(html))
    with pytest.raises(ValueError, match="Unexpected parameter columns"):
        DocPageCrawler("https://example.org").prepare_method_sdk_info()
