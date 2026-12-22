from __future__ import annotations

import ctypes

_MAX_LENGTH = (1 << 31) - 1


def check_length(length: int) -> None:
    if type(length) is not int or not 1 <= length <= _MAX_LENGTH:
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
