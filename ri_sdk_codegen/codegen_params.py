import argparse
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
RI_SDK_CODEGEN_DIR = BASE_DIR / ".ri_sdk_codegen"
SDK_DIR = BASE_DIR / "ri_sdk"
TEMPLATES = Path(__file__).resolve().parent / "templates"
TYPES_MODULE_NAME = "types"


@dataclass
class CodegenParams:
    update_links: bool = False
    parse_docs: bool = False
    generate_sdk: bool = False
    verbose: bool = False
    remove_unknown_methods_cache: bool = False
    remove_existing_types: bool = True
    base_url: str = "https://robointellect.ru"
    docs_entry_path: str = "/docs/172"
    ri_sdk_pages_file_path: Path = RI_SDK_CODEGEN_DIR / "ri_sdk_pages.txt"
    output_py_script: Path = SDK_DIR / "sdk_wrapper/robointellect_sdk.py"
    sdk_template_filepath: Path = TEMPLATES / "ri_sdk_wrapper.py.template.mako"
    method_return_type_template_filepath: Path = (
        TEMPLATES / "ri_sdk_method_return_type.py.template.mako"
    )
    method_return_types_init_filepath: Path = (
        TEMPLATES / "ri_sdk_types_init.py.template.mako"
    )
    ri_sdk_codegen_dir: Path = RI_SDK_CODEGEN_DIR
    ri_sdk_codegen_methods_cache_dir: Path = RI_SDK_CODEGEN_DIR / "methods"
    ri_sdk_python_types_dir: Path = SDK_DIR / TYPES_MODULE_NAME
    methods_options_filepath: Path = RI_SDK_CODEGEN_DIR / "options.yaml"

    @property
    def docs_crawl_start_url(self) -> str:
        return self.base_url.rstrip("/") + "/" + self.docs_entry_path.lstrip("/")


def get_params(argv: Sequence[str] | None = None) -> CodegenParams:
    # Let the dataclass supply defaults for every omitted argument.
    parser = argparse.ArgumentParser(
        description="Generate the RI SDK Python bindings from vendor documentation.",
        argument_default=argparse.SUPPRESS,
    )
    parser.add_argument(
        "--update-links", action="store_true", help="Refresh the API index."
    )
    parser.add_argument(
        "--parse-docs", action="store_true", help="Refresh the method cache."
    )
    parser.add_argument(
        "--generate-sdk", action="store_true", help="Regenerate Python bindings."
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Show debug logs.")
    parser.add_argument(
        "--remove-unknown-methods-cache",
        action="store_true",
        help="Remove obsolete method JSON files after a successful refresh.",
    )
    parser.add_argument(
        "--base-url", help=f"Documentation host (default: {CodegenParams.base_url})."
    )
    parser.add_argument(
        "--docs-entry-path",
        help=f"API index path (default: {CodegenParams.docs_entry_path}).",
    )
    parser.add_argument(
        "--pages-urls-filepath",
        dest="ri_sdk_pages_file_path",
        type=Path,
        help=f"Method index (default: {CodegenParams.ri_sdk_pages_file_path}).",
    )
    parser.add_argument(
        "--output-py-script",
        type=Path,
        help=f"Generated wrapper (default: {CodegenParams.output_py_script}).",
    )
    # Older scripts may pass this flag. Output is always sorted.
    parser.add_argument("--sort-methods", action="store_true", help=argparse.SUPPRESS)
    options = vars(parser.parse_args(argv))
    options.pop("sort_methods", None)
    return CodegenParams(**options)
