import ctypes
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from ri_sdk import RoboIntellectSDK, utils
from ri_sdk.exceptions import MethodCallError


@pytest.fixture(scope="module")
def native(tmp_path_factory):
    compiler = shutil.which("cc")
    if not compiler or sys.platform == "win32":
        pytest.skip("This fixture needs a Unix C compiler")
    library = tmp_path_factory.mktemp("native") / "fixture.so"
    source = Path(__file__).with_name("fixture.c")
    subprocess.run(  # noqa: S603
        [compiler, "-shared", "-fPIC", str(source), "-o", str(library)],
        check=True,
    )
    return ctypes.CDLL(str(library))


@pytest.fixture()
def sdk(native):
    instance = RoboIntellectSDK(native)
    try:
        yield instance
    finally:
        instance.destroy_sdk(is_force=True)


def test_partial_library(sdk):
    descriptor = 42
    assert sdk.create_basic().descriptor == descriptor
    with pytest.raises(AttributeError, match="RI_SDK_InitSDK"):
        sdk.init_sdk(0)
    assert sdk.create_basic().descriptor == descriptor


def test_output_parameters_and_legacy_placeholders(sdk):
    for result in (
        sdk.device_model_list("servodrive"),
        sdk.device_model_list("servodrive", model_list="old"),
    ):
        assert result.model_list == "mg90s,a0090"
    for result in (
        sdk.sensor_voltage_sensor_voltage(1),
        sdk.sensor_voltage_sensor_voltage(1, voltage=1.0),
    ):
        assert result.voltage == pytest.approx(12.25)


def test_error_before_registers(sdk):
    init = sdk.sensor_voltage_sensor_custom_device_init
    assert init(1, 1.0, 2.0, 3.0, 3, 7).error_code == 0
    with pytest.raises(MethodCallError) as err:
        init(-1, 1.0, 2.0, 3.0, 3, 7)
    assert (err.value.error_code, err.value.message_as_text) == (17, "invalid sensor")


@pytest.mark.parametrize("device", ["connector_i2c", "sigmod_pwm"])
@pytest.mark.parametrize("data", [b"\x00", b"\xff"])
def test_one_byte(sdk, device, data):
    write = getattr(sdk, device + "_write_byte")
    read = getattr(sdk, device + "_read_byte")
    with pytest.raises(ValueError, match="exactly one byte"):
        read(1, 0)
    write(1, 0, data)
    assert read(1, 0).value == data
    for invalid in (b"", b"ab"):
        with pytest.raises(ValueError, match="exactly one byte"):
            write(1, 0, invalid)


@pytest.mark.parametrize(
    ("read", "write"),
    [
        ("connector_i2c_read_bytes", "connector_i2c_write_bytes"),
        ("sigmod_pwm_read_reg_bytes", "sigmod_pwm_write_reg_bytes"),
        (
            "sensor_voltage_sensor_read_reg_bytes",
            "sensor_voltage_sensor_write_reg_bytes",
        ),
    ],
)
@pytest.mark.parametrize(
    "data", [b"\0", b"12345678", b"a\0cdefgh\xff", bytes(range(16))]
)
def test_native_buffers(sdk, read, write, data):
    send = getattr(sdk, write)
    receive = getattr(sdk, read)
    assert receive(1, 0, 1).buf == b""
    assert send(1, 0, data).wrote_bytes_len == len(data)
    result = receive(1, 0, len(data) + 1)
    assert (result.buf, result.read_bytes_len) == (data, len(data))
    assert send(-3, 0, b"overwrite").wrote_bytes_len == len(b"overwrite") - 1
    assert result.buf == data


@pytest.mark.parametrize("length", [0, -1, 2**31, True, 1.5])
def test_invalid_length(sdk, length):
    with pytest.raises(ValueError, match="length"):
        sdk.connector_i2c_read_bytes(1, 0, length)


def test_invalid_buffers(sdk):
    with pytest.raises(ValueError, match="length"):
        sdk.connector_i2c_write_bytes(1, 0, b"")
    with pytest.raises(TypeError, match="bytes"):
        sdk.connector_i2c_write_bytes(1, 0, "data")
    for descriptor in (-1, -2):
        with pytest.raises(ValueError, match="invalid transfer count"):
            sdk.connector_i2c_write_bytes(descriptor, 0, b"a")
        with pytest.raises(ValueError, match="invalid transfer count"):
            sdk.connector_i2c_read_bytes(descriptor, 0, 1)
    with pytest.raises(ValueError, match="null buffer"):
        sdk.connector_i2c_read_bytes(-3, 0, 1)


def test_legacy_integer_helpers():
    assert utils.convert_c_ulonglong_to_python_bytes(ctypes.c_ulonglong()) == b"\0"
    with pytest.raises(OverflowError):
        utils.convert_python_bytes_to_c_ulonglong(b"123456789")


@pytest.mark.parametrize(("descriptor", "reg"), [(-(2**31), 0), (2**31 - 1, 255)])
def test_native_integer_boundaries(sdk, descriptor, reg):
    sdk.sigmod_pwm_write_byte(descriptor, reg, b"z")
    assert sdk.sigmod_pwm_read_byte(descriptor, reg).value == b"z"


def test_invalid_address_and_descriptor_do_not_overwrite_data(sdk):
    sdk.connector_i2c_write_bytes(7, 0x40, b"original")
    for descriptor, addr in [(7, 320), (7, -1), (2**32 + 7, 0x40)]:
        with pytest.raises(ValueError, match="descriptor|addr"):
            sdk.connector_i2c_write_bytes(descriptor, addr, b"changed")
    assert sdk.connector_i2c_read_bytes(7, 0x40, 8).buf == b"original"
