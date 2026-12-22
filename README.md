# RI SDK for Python

Typed Python bindings for the [RoboIntellect API](https://robointellect.ru/docs/172).
The wrapper has no third-party Python runtime dependencies.

[![PyPI - Version](https://img.shields.io/pypi/v/ri-sdk?style=for-the-badge&logo=pypi)](https://pypi.org/project/ri-sdk/)
[![PyPI - Status](https://img.shields.io/pypi/status/ri-sdk?style=for-the-badge)](https://pypi.org/project/ri-sdk/)
[![PyPI - Python Version](https://img.shields.io/pypi/pyversions/ri-sdk?style=for-the-badge&logo=python)](https://pypi.org/project/ri-sdk/)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json&style=for-the-badge)](https://docs.astral.sh/ruff/)
[![mypy](https://img.shields.io/badge/mypy-checked-1F5082?style=for-the-badge)](https://mypy.readthedocs.io/)
[![codecov](https://img.shields.io/codecov/c/github/mahenzon/ri-sdk-python-wrapper?token=K736Q6JF26&style=for-the-badge&logo=codecov)](https://codecov.io/gh/mahenzon/ri-sdk-python-wrapper)

## Install

```sh
python -m pip install ri-sdk
```

For hardware, install the [native RI SDK and drivers](https://robointellect.ru/docs/html/download)
for your OS and CPU. The Python wheel does not include them. On Linux, adapter
discovery also needs `i2cdetect` from `i2c-tools` on PATH and permission to use
the I²C bus.

| Environment | Support |
| --- | --- |
| Python | 3.7 and newer for the runtime, 3.11 and newer for development |
| Linux | SDK 1.0.0.405 headers checked on amd64 and ARM64, runtime smoke tested on ARM64 |
| Windows | DLL discovery supported, hardware and native ABI unverified |
| macOS | Simulation and development, no automatic native library discovery |

`contrib.get_lib()` searches `LIB_RISDK_DIR` then the vendor's `LIB_RISDK` directory,
then the platform defaults. Linux searches `/usr/local/robointellect_sdk/ri_sdk`
and `/usr/local/robohand_remote_control`. On Windows, the default is
`C:\Program Files (x86)\RoboIntellect\ri_sdk\ri_sdk_x64`. Override the filename
with `LIB_RISDK_SO_FILENAME` or `LIB_RISDK_DLL_FILENAME`. They accept a filename
without any directory components. To require a particular
installation, pass `library_dir=` or a full `library_filepath=`. An explicit file
takes priority. Missing explicit paths raise `FileNotFoundError` without fallback.

## Try a RoboHand without hardware

```python
from ri_sdk import RoboHand

with RoboHand.simulated() as hand:
    hand.led.color = (255, 0, 255)
    hand.base.turn(angle=75, speed=30)
    hand.arm.turn(angle=-40, speed=50)
    hand.claw.open()
    hand.claw.close()
    print(hand.base.angle, hand.arm.angle, hand.claw.angle)
```

Both [examples](https://github.com/mahenzon/ri-sdk-python-wrapper/tree/master/examples)
default to simulation. You can also pass a `SimulatedSDK()` instance to
`RoboHand.connect(sdk=...)` and inspect its `commands` list. The simulator
records commands and tracks requested positions. It cannot predict collisions,
mechanical stops or actual servo feedback.

When using `SimulatedSDK` directly, both components must exist before you link
them. As in Linux RI SDK 1.0.0.405, once a session has created a component,
`destroy_sdk(is_force=False)` raises `MethodCallError` 110005 even after you
destroy the component. The session remains active. Use `is_force=True` to
clear the registry and shut down. `RoboHand.close()` does this automatically.

## Connect a robot

**Check the assembly, wiring and calibration before moving any servo.** The
defaults are starting points from the example arm. They cannot guarantee clearance.
Each joint's first movement goes to its neutral pulse first. The same applies
after an interrupted movement. Neutral positioning uses the SDK's direct pulse
command, independent of the requested turn speed.

| Joint | PWM port | Neutral pulse (µs) | Limits from neutral (degrees) |
| --- | --- | --- | --- |
| `base` | 0 | 1500 | −90 to 90 |
| `claw` | 1 | 1500 | −15 to 15 |
| `pull` | 2 | 2000 | −45 to 45 |
| `arm` | 3 | 1000 | −45 to 45 |

`RoboHand.connect()` tries CH341 then CP2112 at PCA9685 address `0x40`.
Use `adapter="cp2112"` or `address=...` to select explicitly. Connection links
the four MG90S servos and the KY016 RGB LED on ports 15, 14 and 13.
If both adapters fail, the second error retains the first as its cause.
Simulation is always explicit.

```python
from ri_sdk import Calibration, HandCalibration, RoboHand

limits = HandCalibration(base=Calibration(1500, -20, 20))
with RoboHand.connect(calibration=limits) as hand:
    hand.base.turn(angle=10, speed=20)
    hand.base.move_to(angle=0, speed=20)
```

`turn` adds signed degrees to the commanded position. `move_to` targets an
angle from neutral. Both check cumulative limits before moving and take a
percentage of maximum speed (1 to 100). A relative `turn(0)` sends no command
and leaves the position unchanged. Use `home()` to set the neutral pulse or
`move_to(0)` to target the neutral angle. Claw open and close target its maximum
and minimum angles.

Commands on one hand run one at a time, including calls from different threads.
Each turn checks the position after the preceding command finishes. A callback
that tries to issue another command or close the hand during a command gets
`RuntimeError`. Share the original hand and joint objects across callers.
Copying a live handle raises `TypeError`. Supply a `HandCalibration` containing
one `Calibration` per joint. Connection validates a snapshot of all four joints
before SDK access, including values supplied by subclasses.

Use one hardware session at a time and give it exclusive control of the SDK
and PWM board. Closing waits for an in-flight command, stops the LED, resets **all**
PWM channels and releases the SDK, including when a command raises an exception.
If cleanup also fails, the original exception remains in the traceback.
The examples require the full `--hardware` flag to move a real robot.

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
Generated methods check integer inputs before calling the native library.
Byte arguments such as `addr` and `reg` must fit in 0–255. Signed integer
arguments, including descriptors, must fit in 32 bits. Passing a boolean,
a non-integer or an out-of-range value for these inputs raises `ValueError`.
The device may have stricter limits. For example, `RoboHand.connect()`
accepts I²C addresses from `0x08` through `0x77`.

Use `True` or `False` for `is_force` and `run_async`. Strings such as `"false"`
and integer flags raise `ValueError`. Text inputs cannot contain a NUL character.
Sensor calibration values must stay finite when converted to a C float, and
nonzero values must remain nonzero.

A failed SDK call raises `ri_sdk.exceptions.MethodCallError` with the method,
numeric code and vendor message. The original bytes remain available.

The [low-level example](https://github.com/mahenzon/ri-sdk-python-wrapper/blob/master/examples/robohand-example.py)
shows how to link a CH341, a PCA9685, an RGB LED and a base servo.
With `--hardware` it moves the robot. Verify port assignments, clear the workspace and check
the neutral pulse before running it. Relative speed is a percentage of maximum
speed. The lower-level `exec_servo_drive_turn` takes degrees per second.
See also the [GUI example](https://github.com/mahenzon/robohand-gui-control).

## Development

Install [uv](https://docs.astral.sh/uv/) and use Python 3.11 or newer for development.
The runtime has no third-party Python dependencies. Hatchling builds both distributions.
The generator and pre-commit use the same locked Ruff version for formatting.

CI runs the full suite on Python 3.11–3.15 and the runtime tests on 3.7–3.10.
It also runs both simulated examples in clean installations of the wheel and
source distribution without installing any runtime dependencies.
When adding a Python version, update both the test matrix and the PyPI classifiers.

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
Check native declarations with
`uv run python -m ri_sdk_codegen.check_header /path/to/librisdk.h`.
The inventory records types in native order. When a C type appears more than
once, `native_order` also records the exact header parameter names. Review
spelling changes as well as reordered arguments before updating that field.
Two extra Linux exports,
`RI_SDK_FreeMemorySDK` and `RI_SDK_connector_i2c_Check_Connection`, have no
public binding. The byte readers copy borrowed buffers immediately and do not
free them. The single-byte readers use the matching bulk operation with length
one, so they require that symbol on partial installations.

Keep spelling corrections and description overrides in
`.ri_sdk_codegen/options.yaml` and per-method input overrides next to the cached JSON.
For buffer writes, set `auto_len` on the byte input to the integer length
named in its declaration. Only one buffer can supply each length.
The cache retains the vendor's original descriptions and C parameter types.
The generator derives Python types, ctypes and pointer flags at load time.
Both offline and online generation apply the current overrides. If method URLs
change or you have an older local cache, refresh it with `--parse-docs`
before generating offline. Cleanup only removes
obsolete result modules that carry the generator's marker.
Only use `--remove-unknown-methods-cache` after reviewing intentional removals.
Pruning skips symlinked entries and preserves handwritten options. Refreshes
reject symlinked cache roots and active method entries. Keep the page index
separate from Python outputs even when running `--update-links` alone.
Run pre-commit separately to check the final tree.
