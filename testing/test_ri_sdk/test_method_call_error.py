import pytest

from ri_sdk.exceptions import MethodCallError


@pytest.mark.parametrize(
    ("raw", "message", "text"),
    [
        (b"no terminator", b"no terminator", "no terminator"),
        (b"failed\0padding", b"failed", "failed"),
        (b"invalid \xff\0padding", b"invalid \xff", "invalid \ufffd"),
        (b"\0padding", b"", ""),
        (b"", b"", ""),
    ],
)
def test_sdk_error_preserves_raw_buffer_and_displays_only_the_message(
    raw, message, text
):
    code = 13
    error = MethodCallError(code, raw, "RI_SDK_InitSDK")
    assert error.error_code == code
    assert error.method_name == "RI_SDK_InitSDK"
    assert error.original_error_message == raw
    assert error.error_message == message
    assert error.message_as_text == text
    assert str(error) == f"RI_SDK_InitSDK failed (13): {text}"
