# RI SDK for Python

Typed Python bindings for the [RoboIntellect API](https://robointellect.ru/docs/172).
The wrapper has no third-party Python runtime dependencies.

[![PyPI - Version](https://img.shields.io/pypi/v/ri-sdk?style=for-the-badge&logo=pypi)](https://pypi.org/project/ri-sdk/)
[![PyPI - Status](https://img.shields.io/pypi/status/ri-sdk?style=for-the-badge)](https://pypi.org/project/ri-sdk/)
[![PyPI - Python Version](https://img.shields.io/pypi/pyversions/ri-sdk?style=for-the-badge&logo=python)](https://pypi.org/project/ri-sdk/)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json&style=for-the-badge)](https://docs.astral.sh/ruff/)
[![Code style: black](https://img.shields.io/badge/code%20style-black-000000?style=for-the-badge)](https://black.readthedocs.io/)
[![mypy](https://img.shields.io/badge/mypy-checked-1F5082?style=for-the-badge)](https://mypy.readthedocs.io/)
[![codecov](https://img.shields.io/codecov/c/github/mahenzon/ri-sdk-python-wrapper?token=K736Q6JF26&style=for-the-badge&logo=codecov)](https://codecov.io/gh/mahenzon/ri-sdk-python-wrapper)

## Install

```sh
python -m pip install ri-sdk
```

For hardware, install the [native RI SDK and drivers](https://robointellect.ru/docs/html/download)
for your OS and CPU. The Python wheel does not include them.

| Environment | Support |
| --- | --- |
| Python | 3.7 and newer for the runtime, 3.11 and newer for development |
| Linux | SDK 1.0.0.405 headers checked on amd64 and ARM64, runtime smoke tested on ARM64 |
| Windows | DLL discovery supported, hardware and native ABI unverified |
| macOS | No automatic native library discovery |

`contrib.get_lib()` searches `LIB_RISDK_DIR` then the vendor's `LIB_RISDK` directory,
then the platform defaults. Linux searches `/usr/local/robointellect_sdk/ri_sdk`
and `/usr/local/robohand_remote_control`. On Windows, the default is
`C:\Program Files (x86)\RoboIntellect\ri_sdk\ri_sdk_x64`. Override the filename
with `LIB_RISDK_SO_FILENAME` or `LIB_RISDK_DLL_FILENAME`. To require a particular
installation, pass `library_dir=` or a full `library_filepath=`. An explicit file
takes priority. Missing explicit paths raise `FileNotFoundError` without fallback.

## Check the native installation

This example requires the native library but no connected robot.

```python
from ri_sdk import RoboIntellectSDK, contrib

sdk = RoboIntellectSDK(contrib.get_lib())
sdk.init_sdk(log_level=0)
try:
    descriptor = sdk.create_basic().descriptor
    print(sdk.device_model_list("servodrive").model_list)
    sdk.destroy_component(descriptor)
finally:
    sdk.destroy_sdk(is_force=True)
```

Each method configures its native signature on first use. Pass
`setup_methods_args=True` to check all 86 symbols on construction.
A failed SDK call raises `ri_sdk.exceptions.MethodCallError` with the method,
numeric code and vendor message. The original bytes remain available.

The [low-level example](https://github.com/mahenzon/ri-sdk-python-wrapper/blob/master/examples/robohand-example.py)
shows how to link a CH341, a PCA9685, an RGB LED and a base servo.
It moves hardware. Verify port assignments, clear the arm's workspace and check
the neutral pulse before running it. Relative speed is a percentage of maximum
speed. The lower-level `exec_servo_drive_turn` takes degrees per second.
See also the [GUI example](https://github.com/mahenzon/robohand-gui-control).

## Development

Install [uv](https://docs.astral.sh/uv/) and use Python 3.11 or newer for development.
The runtime has no third-party Python dependencies. Hatchling builds both distributions.

```sh
uv sync --locked
uv run python main.py --generate-sdk
uv run pytest
uv run pre-commit run --all-files
uv build
```

Generation uses the committed cache by default. To refresh it from the
[API index](https://robointellect.ru/docs/172), run

```sh
uv run python main.py --update-links --parse-docs --generate-sdk
```

The index stores a heading and URL per line. The generator verifies each page and
parameter table against `.ri_sdk_codegen/api.json` before updating files.
Review changes against the matching vendor header. Keep spelling corrections in
`.ri_sdk_codegen/options.yaml` and per-method input overrides next to the cached JSON.
Only use `--remove-unknown-methods-cache` after reviewing intentional removals.
The flag preserves handwritten options. Run pre-commit separately to check the final tree.
