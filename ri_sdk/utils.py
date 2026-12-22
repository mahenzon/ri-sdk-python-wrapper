from __future__ import annotations

import ctypes
import math

_INT32_MAX = (1 << 31) - 1
_UINT8_MAX = (1 << 8) - 1


def _check_integer(name: str, value: int, minimum: int, maximum: int) -> None:
    # ctypes silently truncates integers to the native argument width.
    if (
        not isinstance(value, int)
        or isinstance(value, bool)
        or not minimum <= value <= maximum
    ):
        msg = f"{name} must be an integer between {minimum} and {maximum}"
        raise ValueError(msg)


def check_int32(name: str, value: int) -> None:
    _check_integer(name, value, -_INT32_MAX - 1, _INT32_MAX)


def check_uint8(name: str, value: int) -> None:
    _check_integer(name, value, 0, _UINT8_MAX)


def check_bool(name: str, value: bool) -> None:
    if not isinstance(value, bool):
        msg = f"{name} must be a boolean"
        raise ValueError(msg)


def check_string(name: str, value: str) -> None:
    if not isinstance(value, str) or "\0" in value:
        msg = f"{name} must be a string without NUL characters"
        raise ValueError(msg)


def check_float32(name: str, value: float) -> None:
    msg = f"{name} must be a finite number in the float32 range"
    if isinstance(value, bool) or not isinstance(value, (float, int)):
        raise ValueError(msg)
    try:
        converted = ctypes.c_float(value).value
    except OverflowError as exc:
        raise ValueError(msg) from exc
    if not math.isfinite(converted) or (converted == 0 and value != 0):
        raise ValueError(msg)


def check_length(length: int) -> None:
    if type(length) is not int or not 1 <= length <= _INT32_MAX:
        msg = "Transfer length must be a positive signed 32-bit integer"
        raise ValueError(msg)


def checked_count(count: int, length: int) -> int:
    if not 0 <= count <= length:
        msg = f"SDK returned an invalid transfer count {count} for {length} bytes"
        raise ValueError(msg)
    return count


def single_byte(data: bytes) -> bytes:
    if len(data) != 1:
        msg = "Expected exactly one byte"
        raise ValueError(msg)
    return data


def prepare_write(data: bytes, *, single: bool) -> ctypes.Array[ctypes.c_char]:
    if not isinstance(data, bytes):
        msg = "Expected bytes"
        raise TypeError(msg)
    if single:
        single_byte(data)
    check_length(len(data))
    return ctypes.create_string_buffer(data, len(data))


def copy_read(address: int, count: int, length: int) -> bytes:
    """Copy the SDK-owned buffer immediately. Never free it from Python."""
    if not checked_count(count, length):
        return b""
    if not address:
        msg = "SDK returned a null buffer for a non-empty read"
        raise ValueError(msg)
    return ctypes.string_at(address, count)


# Legacy helpers for packed integers. Native byte transfers use addresses.
def convert_python_bytes_to_c_ulonglong(value: bytes) -> ctypes.c_ulonglong:
    if len(value) > ctypes.sizeof(ctypes.c_ulonglong):
        msg = "Data does not fit in an unsigned long long"
        raise OverflowError(msg)
    return ctypes.c_ulonglong(int.from_bytes(value, "little"))


def convert_c_ulonglong_to_python_bytes(value: ctypes.c_ulonglong) -> bytes:
    return value.value.to_bytes(max(1, (value.value.bit_length() + 7) // 8), "big")


def convert_c_ulonglong_of_len_to_python_bytes(
    value: ctypes.c_ulonglong,
    read_bytes_len: ctypes.c_int,
) -> bytes:
    length = checked_count(read_bytes_len.value, ctypes.sizeof(value))
    return value.value.to_bytes(length, "little")
