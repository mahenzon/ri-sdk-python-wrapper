"""Validate the entire SDK before publishing any generated files."""

import json
import logging
import subprocess
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

import yaml
from mako.template import Template

from ri_sdk_codegen.codegen_params import BASE_DIR, CodegenParams
from ri_sdk_codegen.crawl_for_urls import discover_methods
from ri_sdk_codegen.doc_page_crawler import DocPageCrawler
from ri_sdk_codegen.types import MethodSDK, MethodsOptions
from ri_sdk_codegen.types.options_override import MethodOptions

log = logging.getLogger(__name__)
Inventory = dict[str, dict[str, str]]


def check_inventory(names: list[str], api: Inventory) -> None:
    actual = set(names)
    if not actual or len(actual) != len(names) or actual != api.keys():
        msg = (
            f"API mismatch: {len(names)} entries, {len(actual)} distinct. "
            f"Missing {sorted(api.keys() - actual)}, extra {sorted(actual - api.keys())}"
        )
        raise ValueError(msg)


def read_pages(path: Path) -> dict[str, str]:
    pages: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        name, sep, url = line.strip().partition(" ")
        if not sep:  # Previous URL-only format included the method in the path.
            url = name
            name = url.rstrip("/").rsplit("/", 1)[-1]
        if name in pages or url in pages.values():
            msg = f"Duplicate page for {name}"
            raise ValueError(msg)
        pages[name] = url
    return pages


def validate_method(method: MethodSDK, spec: dict[str, str]) -> None:
    table = ", ".join(
        f"{p.name}:{p.shared_object_type.split(' (')[0]}" for p in method.params
    )
    if table != spec["table"]:
        msg = f"Parameter table changed for {method.name}: {table}"
        raise ValueError(msg)
    for name, opt in method.options.params.items():
        if name not in method.params_by_names or (
            opt.auto_len and opt.auto_len not in method.params_by_names
        ):
            msg = f"Stale override for {method.name}.{name}"
            raise ValueError(msg)
    method.abi = spec["abi"].split(", ")
    method.error_index = int(spec.get("error_index", len(method.func_sdk_call_args)))
    method.legacy_output = spec.get("legacy_output", "")
    method.buffer_size = int(spec.get("buffer_size", 0))
    method.bulk_read = spec.get("bulk_read", "")
    if (
        len(method.abi) != len(method.func_sdk_call_args) + 1
        or not 0 <= method.error_index < len(method.abi)
        or method.abi[method.error_index] != "char*"
    ):
        msg = f"Invalid native signature for {method.name}"
        raise ValueError(msg)
    if (
        any(p.python_type == "str" for p in method.func_sdk_receivers)
        and method.buffer_size <= 0
    ):
        msg = f"Missing output buffer size for {method.name}"
        raise ValueError(msg)
    inputs = [p.py_name for p in method.func_call_params]
    outputs = ["error_code", *(p.py_name for p in method.func_sdk_receivers)]
    if (
        method.py_method_name != spec["method"]
        or inputs != spec["inputs"].split()
        or outputs != spec["outputs"].split()
    ):
        msg = f"Unexpected Python signature for {method.name}: {inputs} -> {outputs}"
        raise ValueError(msg)
    # Documentation text is embedded in Python docstrings.
    for text in [
        method.url,
        *(p.description for p in method.params),
        *(value for block in method.description_blocks for value in block.values),
    ]:
        if '"""' in text or "\\" in text:
            msg = f"Unescaped documentation in {method.name}"
            raise ValueError(msg)


def resolve_pages(
    params: CodegenParams,
    api: Inventory,
    rules: MethodsOptions,
    files: dict[Path, str | None],
) -> tuple[dict[str, str], list[str]]:
    pages_path = params.ri_sdk_pages_file_path
    pages = (
        discover_methods(params.docs_crawl_start_url)
        if params.update_links
        else read_pages(pages_path)
    )
    symbols = [rules.names_overrides.get(label, label) for label in pages]
    check_inventory(symbols, api)
    if (
        rules.names_overrides.keys() - pages.keys()
        or rules.descriptions.keys() - api.keys()
    ):
        msg = "Unused method override"
        raise ValueError(msg)
    if params.update_links:
        files[pages_path] = "".join(f"{key} {url}\n" for key, url in pages.items())
    return pages, symbols


def load_methods(
    params: CodegenParams,
    api: Inventory,
    files: dict[Path, str | None],
) -> list[MethodSDK]:
    cache = params.ri_sdk_codegen_methods_cache_dir
    options = yaml.safe_load(params.methods_options_filepath.read_text(encoding="utf-8"))
    rules = MethodsOptions.model_validate(options["methods"])
    pages, symbols = resolve_pages(params, api, rules, files)
    methods = []
    for (label, url), symbol in zip(pages.items(), symbols, strict=True):
        directory = cache / symbol
        source = directory / "method.json"
        if params.parse_docs:
            method = DocPageCrawler(url).prepare_method_sdk_info()
            if method.name != label:
                msg = f"{url}: expected {label}, received {method.name}"
                raise ValueError(msg)
            method.name = symbol
            if symbol in rules.descriptions:
                method.description_blocks = rules.descriptions[symbol]
            files[source] = method.model_dump_json(indent=2) + "\n"
        else:
            method = MethodSDK.model_validate_json(source.read_bytes())
            if method.name != symbol:
                raise ValueError(source)
        override = directory / "options.yaml"
        if override.exists():
            method.options = MethodOptions.model_validate(
                yaml.safe_load(override.read_text(encoding="utf-8")),
            )
        validate_method(method, api[symbol])
        methods.append(method)

    if len({m.py_method_name for m in methods}) != len(methods) or len(
        {m.py_return_type_cls_name for m in methods},
    ) != len(methods):
        msg = "Duplicate Python method or result name"
        raise ValueError(msg)
    if params.parse_docs and params.remove_unknown_methods_cache:
        for path in cache.glob("RI_SDK_*/method.json"):
            if path.parent.name not in api:
                files[path] = None  # Never delete a directory or handwritten overrides.
    return sorted(methods, key=lambda m: m.name)


def render(params: CodegenParams, methods: list[MethodSDK]) -> dict[Path, str | None]:
    target = params.ri_sdk_python_types_dir
    wrapper = Template(filename=str(params.sdk_template_filepath))
    result = Template(filename=str(params.method_return_type_template_filepath))
    init = Template(filename=str(params.method_return_types_init_filepath))
    files = {target / m.py_module_filename: result.render(method=m) for m in methods}
    files[target / "__init__.py"] = init.render(
        sdk_methods=sorted(methods, key=lambda m: m.py_method_name),
    )
    files[params.output_py_script] = wrapper.render(sdk_methods=methods)
    with TemporaryDirectory() as tmp:
        for path, content in files.items():
            (Path(tmp) / path.name).write_text(content, encoding="utf-8")
        for args in (["check", "--select", "I", "--fix"], ["format"]):
            subprocess.run(  # noqa: S603
                [
                    sys.executable,
                    "-m",
                    "ruff",
                    *args,
                    "--config",
                    str(BASE_DIR / "pyproject.toml"),
                    tmp,
                ],
                check=True,
            )
        output: dict[Path, str | None] = {}
        for path in files:
            text = (Path(tmp) / path.name).read_text(encoding="utf-8")
            compile(text, str(path), "exec")
            output[path] = text
    if params.remove_existing_types:
        for path in target.glob("*_result.py"):
            if path not in files:
                output[path] = None
    return output


def replace_file(path: Path, data: bytes | None) -> None:
    if data is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        handle.write(data)
    try:
        temp.chmod(0o644)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def publish(files: dict[Path, str | None]) -> None:
    originals: dict[Path, bytes | None] = {}
    try:
        for path, content in files.items():
            old = path.read_bytes() if path.exists() else None
            new = content.encode() if content is not None else None
            if old != new:
                originals[path] = old
                replace_file(path, new)
    except BaseException:
        for path, original in originals.items():
            replace_file(path, original)
        raise
    log.info("Updated %d files", len(originals))


def generate(params: CodegenParams) -> None:
    files: dict[Path, str | None] = {}
    api: Inventory = json.loads((params.ri_sdk_codegen_dir / "api.json").read_bytes())
    methods = load_methods(params, api, files)
    if params.generate_sdk:
        files.update(render(params, methods))
    publish(files)
