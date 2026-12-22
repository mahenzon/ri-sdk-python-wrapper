import ctypes

import pytest

from ri_sdk.exceptions import MethodCallError
from ri_sdk.sdk_wrapper.robointellect_base_sdk import RoboIntellectBaseSDK


@pytest.fixture()
def sdk(mocker):
    return RoboIntellectBaseSDK(mocker.MagicMock())


def test_error_buffer_follows_arguments_by_default(sdk):
    def native(a, b, c, error) -> int:
        assert (a, b, c) == (1, 2, 3)
        assert ctypes.sizeof(error) == sdk.error_string_buffer_size
        assert error.value == b""
        return 0

    assert sdk.call_sdk_method(native, 1, 2, 3) == 0


def test_error_buffer_at_explicit_index_preserves_native_details(sdk):
    def native(descriptor, error, register) -> int:
        assert (descriptor, register) == (7, 42)
        error.value = b"invalid register"
        return 1

    with pytest.raises(MethodCallError) as exc:
        sdk.call_sdk_method(native, 7, 42, error_index=1)
    assert exc.value.error_code == 1
    assert exc.value.method_name == "native"
    assert exc.value.message_as_text == "invalid register"
    assert len(exc.value.original_error_message) == sdk.error_string_buffer_size
