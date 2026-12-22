"""Compare the reviewed inventory with a vendor librisdk.h without loading it."""

import argparse
import json
import re
from pathlib import Path

from ri_sdk_codegen.codegen_params import RI_SDK_CODEGEN_DIR

DECLARATION = re.compile(r"extern (\w+) (RI_SDK_\w+)\((.*)\);")


def check_header(header: str, api: dict[str, dict[str, str]]) -> list[str]:
    found = set()
    for line in header.splitlines():
        if not (line.startswith("extern ") and "RI_SDK_" in line):
            continue
        declaration = DECLARATION.fullmatch(line.strip())
        if not declaration:
            raise ValueError(line)
        result, name, args = declaration.groups()
        if name in found:
            msg = f"Duplicate declaration for {name}"
            raise ValueError(msg)
        found.add(name)
        if name not in api:
            continue
        types = []
        labels = []
        for arg in args.split(","):
            ctype, label = arg.rsplit(None, 1)
            types.append(ctype.strip().replace("long long unsigned int", "uint64_t"))
            labels.append(label)
        abi = ", ".join(types)
        if result != "int" or abi != api[name]["abi"]:
            msg = f"Unexpected declaration for {name}: {result} ({abi})"
            raise ValueError(msg)
        # Types alone cannot distinguish e.g. (angle, speed) from (speed, angle).
        if len(set(types)) != len(types):
            order = " ".join(labels)
            if order != api[name].get("native_order"):
                msg = f"Unexpected parameter order for {name}: {order}"
                raise ValueError(msg)
    if missing := api.keys() - found:
        msg = f"Missing declarations: {sorted(missing)}"
        raise ValueError(msg)
    return sorted(found - api.keys())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("header", type=Path)
    header = parser.parse_args().header
    api = json.loads((RI_SDK_CODEGEN_DIR / "api.json").read_bytes())
    extra = check_header(header.read_text(encoding="utf-8"), api)
    print(f"Matched {len(api)} declarations. Header only: {extra}")  # noqa: T201


if __name__ == "__main__":
    main()
