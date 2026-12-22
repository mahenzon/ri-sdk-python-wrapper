import json
import sys
from pathlib import Path

LOWER_THAN_39 = sys.version_info < (3, 9)
# This reviewed snapshot is independent of the cache the generator refreshes.
API = json.loads(
    (Path(__file__).resolve().parents[1] / ".ri_sdk_codegen/api.json").read_bytes(),
)
RI_SDK_METHOD_NAMES = tuple(API)
ALL_METHOD_CALL_NAMES = tuple(spec["method"] for spec in API.values())
ALL_SETUP_METHODS_NAMES = tuple(
    "setup_arg_types_for_" + name for name in ALL_METHOD_CALL_NAMES
)
