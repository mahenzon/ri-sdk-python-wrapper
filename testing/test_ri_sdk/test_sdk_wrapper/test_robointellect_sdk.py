import ctypes
import inspect

import pytest

from ri_sdk import RoboIntellectSDK
from testing.conftest import (
    ALL_METHOD_CALL_NAMES,
    ALL_SETUP_METHODS_NAMES,
    API,
    RI_SDK_METHOD_NAMES,
)


@pytest.fixture()
def sdk_lib(mocker):
    return mocker.MagicMock(name="lib")


@pytest.fixture()
def sdk(sdk_lib):
    return RoboIntellectSDK(sdk_lib)


@pytest.fixture()
def sdk_method(request, sdk):
    name = request.param
    bulk = API[name].get("bulk_read")
    if bulk:
        name = next(key for key, spec in API.items() if spec["method"] == bulk)
    method = getattr(sdk.lib, name)
    if "read_bytes_len" in API[name]["outputs"]:
        data = ctypes.create_string_buffer(b"a")

        def read(_descriptor, _reg, buf, length, count, _error) -> int:
            assert length == 1
            buf.value = ctypes.addressof(data)
            count.value = 1
            return 0

        method.side_effect = read
    method.__name__ = name
    # successful result status code
    method.return_value = 0
    return method


class TestSetupArgsRoboIntellectSDK:
    def test_setup_all_methods_args_types(self, mocker, sdk):
        # watch for cls methods
        spy_methods = [
            # spy for each
            mocker.spy(sdk, name)
            # in known
            for name in ALL_SETUP_METHODS_NAMES
        ]

        # prepare methods args types prop (set None)
        for ri_sdk_method_name in RI_SDK_METHOD_NAMES:
            method = getattr(sdk.lib, ri_sdk_method_name)
            method.argtypes = None

        # call the method
        sdk.setup_all_methods_args_types()

        # assert all methods were called
        for meth in spy_methods:
            meth.assert_called_once()

        # assert argtypes prop is configured
        for ri_sdk_method_name in RI_SDK_METHOD_NAMES:
            method = getattr(sdk.lib, ri_sdk_method_name)
            assert hasattr(method, "argtypes")
            assert isinstance(method.argtypes, list)
            assert len(method.argtypes) > 0

    @pytest.mark.parametrize("setup_method_name", ALL_SETUP_METHODS_NAMES)
    def test_sdk_has_all_setup_methods_args(self, sdk, setup_method_name):
        assert hasattr(sdk, setup_method_name)

    def test_auto_setup_all_methods_args_types_on_init(self, mocker, sdk_lib):
        spy_setup_all_methods_args_types = mocker.spy(
            RoboIntellectSDK,
            "setup_all_methods_args_types",
        )
        sdk = RoboIntellectSDK(sdk_lib, setup_methods_args=True)
        # check called w/ sdk self
        spy_setup_all_methods_args_types.assert_called_once_with(sdk)


class TestCallMethodsRoboIntellectSDK:
    @pytest.mark.parametrize(
        ("method_name", "sdk_method"),
        list(zip(ALL_METHOD_CALL_NAMES, RI_SDK_METHOD_NAMES)),
        indirect=["sdk_method"],
    )
    def test_call_sdk_method(
        self,
        sdk,
        method_name,
        sdk_method,
    ):
        method = getattr(sdk, method_name)
        # get method return type using inspect
        return_type = inspect.signature(method).return_annotation

        # create values from args types, only for those who don't have defaults
        # noinspection PyUnresolvedReferences
        args_values = {
            name: {"length": 1, "buf": b"a", "value": b"a"}.get(name, param.annotation())
            for name, param in inspect.signature(method).parameters.items()
            if param.default is inspect._empty
        }
        result = method(**args_values)
        assert isinstance(result, return_type)
        sdk_method.assert_called_once()
        assert sdk_method.restype is ctypes.c_int
        assert len(sdk_method.argtypes) == len(sdk_method.call_args[0])


def test_all_native_signatures(sdk):
    sdk.setup_all_methods_args_types()
    types = {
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
    for name, spec in API.items():
        native = getattr(sdk.lib, name)
        assert native.restype is ctypes.c_int
        assert [types[t] for t in native.argtypes] == spec["abi"].split(", "), name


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
    args = {
        name: {"length": 1, "buf": b"a", "value": b"a"}.get(name, param.annotation())
        for name, param in inspect.signature(method).parameters.items()
    }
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
    ],
)
def test_signed_inputs_never_wrap(sdk, mocker, method_name, args, parameter):
    dispatch = mocker.patch.object(sdk, "call_sdk_method", side_effect=AssertionError)
    with pytest.raises(ValueError, match=parameter):
        getattr(sdk, method_name)(*args)
    dispatch.assert_not_called()


@pytest.mark.parametrize(
    ("method_name", "args", "parameter"),
    [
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
def test_invalid_flags_and_strings_never_reach_sdk(
    sdk, mocker, method_name, args, parameter
):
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
