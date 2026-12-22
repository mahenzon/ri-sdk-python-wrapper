"""Reviewed native and Python signatures, independent of scraped documentation."""

import json
from pathlib import Path

API = json.loads(
    (Path(__file__).resolve().parents[1] / ".ri_sdk_codegen/api.json").read_bytes()
)
