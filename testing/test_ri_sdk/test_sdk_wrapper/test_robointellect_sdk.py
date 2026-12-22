import ctypes
import inspect

import pytest

from ri_sdk import RoboIntellectSDK
from testing.contract import API

NATIVE_NAMES = {spec["method"]: name for name, spec in API.items()}
ABI_TYPES = {
    ctypes.c_int: "int",
    ctypes.c_float: "float",
    ctypes.c_uint8: "uint8_t",
    ctypes.c_char_p: "char*",
    ctypes.c_bool: "_Bool",
    ctypes.c_ulonglong: "uint64_t",
    ctypes.POINTER(ctypes.c_int): "int*",
    ctypes.POINTER(ctypes.c_float): "float*",
    ctypes.POINTER(ctypes.c_ulonglong): "uint64_t*",
}


@pytest.fixture()
def sdk(mocker):
    return RoboIntellectSDK(mocker.MagicMock(spec=list(API)))


def assert_native_signature(sdk, name):
    native = getattr(sdk.lib, name)
    assert native.restype is ctypes.c_int, name
    assert [ABI_TYPES[t] for t in native.argtypes] == API[name]["abi"].split(", "), name


@pytest.mark.parametrize("name", API)
def test_individual_setup_configures_reviewed_signature(sdk, name):
    setup = getattr(sdk, "setup_arg_types_for_" + API[name]["method"])
    setup()
    assert_native_signature(sdk, name)


def test_constructor_configures_every_signature_when_requested(mocker):
    sdk = RoboIntellectSDK(mocker.MagicMock(spec=list(API)), setup_methods_args=True)
    for name in API:
        assert_native_signature(sdk, name)


def required_arguments(method):
    samples = {"length": 1, "buf": b"a", "value": b"a"}
    return {
        name: samples[name] if name in samples else param.annotation()
        for name, param in inspect.signature(method).parameters.items()
        if param.default is inspect.Parameter.empty
    }


def prepare_native_call(sdk, name):
    native = getattr(sdk.lib, name)
    native.__name__ = name
    native.return_value = 0
    if "read_bytes_len" in API[name]["outputs"].split():
        data = ctypes.create_string_buffer(b"a")

        def read(_descriptor, _reg, buf, length, count, _error) -> int:
            assert length == 1
            buf.value = ctypes.addressof(data)
            count.value = 1
            return 0

        native.side_effect = read
    return native


@pytest.mark.parametrize("name", API)
def test_lazy_dispatch_uses_reviewed_symbol_and_signature(sdk, name):
    spec = API[name]
    method = getattr(sdk, spec["method"])
    # Single-byte reads deliberately use the corresponding bulk reader.
    target = NATIVE_NAMES[spec["bulk_read"]] if "bulk_read" in spec else name
    native = prepare_native_call(sdk, target)
    assert not isinstance(native.argtypes, list)
    result = method(**required_arguments(method))
    assert isinstance(result, inspect.signature(method).return_annotation)
    native.assert_called_once()
    assert_native_signature(sdk, target)
    assert len(native.argtypes) == len(native.call_args[0])


@pytest.mark.parametrize(
    ("method_name", "parameter"),
    [
        (spec["method"], name)
        for spec in API.values()
        for name in spec["inputs"].split()
        if name in {"addr", "reg", "reg_voltage_shunt", "reg_voltage_bus"}
    ],
)
def test_byte_inputs_never_wrap(sdk, mocker, method_name, parameter):
    method = getattr(sdk, method_name)
    args = required_arguments(method)
    dispatch = mocker.patch.object(sdk, "call_sdk_method", side_effect=AssertionError)
    for invalid in (-1, 256, 320, True, 1.5):
        args[parameter] = invalid
        with pytest.raises(ValueError, match=parameter):
            method(**args)
    dispatch.assert_not_called()


@pytest.mark.parametrize(
    ("method_name", "args", "parameter"),
    [
        ("connector_i2c_write_bytes", (2**32 + 7, 0x40, b"data"), "descriptor"),
        ("link_pwm_to_controller", (1, 2**31, 0x40), "to"),
        ("exec_servo_drive_turn", (1, -(2**31) - 1, 50), "angle"),
        ("destroy_sdk", ("false",), "is_force"),
        ("exec_servo_drive_turn", (1, 90, 30, "False"), "run_async"),
        ("exec_rgb_led_single_pulse", (1, 0, 0, 0, 0, 2), "run_async"),
        (
            "create_model_component",
            ("executor", "servodrive", "mg90s\0wrong"),
            "model_name",
        ),
        ("device_model_list", ("servo\0drive",), "device_type"),
        ("create_group_component", (b"connector",), "group"),
    ],
)
def test_invalid_inputs_never_reach_sdk(sdk, mocker, method_name, args, parameter):
    dispatch = mocker.patch.object(sdk, "call_sdk_method", side_effect=AssertionError)
    with pytest.raises(ValueError, match=parameter):
        getattr(sdk, method_name)(*args)
    dispatch.assert_not_called()


@pytest.mark.parametrize(
    "value", [float("inf"), float("nan"), -3.5e38, 1e-50, 10**400, True, "1"]
)
def test_invalid_sensor_values_never_reach_sdk(sdk, mocker, value):
    dispatch = mocker.patch.object(sdk, "call_sdk_method", side_effect=AssertionError)
    with pytest.raises(ValueError, match="lsb_bus"):
        sdk.sensor_voltage_sensor_custom_device_init(1, value, 2, 3, 3, 7)
    dispatch.assert_not_called()


def test_valid_non_integer_inputs_and_output_placeholders(sdk, mocker):
    dispatch = mocker.patch.object(sdk, "call_sdk_method", return_value=0)
    sdk.create_group_component("Модель")
    assert dispatch.call_args[0][1] == "Модель".encode()
    sdk.destroy_sdk(False)
    assert dispatch.call_args[0][1].value is False
    sdk.sensor_voltage_sensor_custom_device_init(1, 1, -0.5, 1e-40, 3, 7)
    sdk.device_model_list("servodrive", model_list="ignored\0value")
    sdk.sensor_voltage_sensor_voltage(1, voltage=float("nan"))
