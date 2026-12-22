from __future__ import annotations

import ctypes
from threading import Lock
from typing import TYPE_CHECKING, Union

from ri_sdk import loggers
from ri_sdk.exceptions import MethodCallError

if TYPE_CHECKING:
    from typing import Protocol

    ErrorBufferType = ctypes.Array[ctypes.c_char]

    class MethodProtocol(Protocol):
        __name__: str

        def __call__(self, *args: ArgsType | ErrorBufferType) -> int: ...


ArgsType = Union[
    int,
    bool,
    float,
    bytes,
    ctypes.c_uint8,
    ctypes.c_int,
    ctypes.c_bool,
    ctypes.c_float,
    ctypes.c_char_p,
    ctypes.c_ulonglong,
]


log = loggers.wrapper


class RoboIntellectBaseSDK:
    error_string_buffer_size = 1000
    _read_lock = Lock()  # Copy borrowed read buffers before another read.

    def __init__(self, lib: ctypes.CDLL) -> None:
        self.lib = lib
        log.debug("Initialized RI SDK")

    @classmethod
    def process_result(
        cls,
        error_code: int,
        error_text_c: ErrorBufferType,
        method_name: str,
    ) -> None:
        """Preserve the complete native error buffer on failure."""
        if not error_code:
            return

        log.debug("Non-zero error code %s for method %r", error_code, method_name)
        raise MethodCallError(
            error_code=error_code,
            error_message=error_text_c.raw,
            method_name=method_name,
        )

    def call_sdk_method(
        self,
        method: MethodProtocol,
        *args: ArgsType | ErrorBufferType,
        error_index: int | None = None,
    ) -> int:
        """Insert the writable error buffer in the slot specified by the native ABI."""
        error_text_c = ctypes.create_string_buffer(self.error_string_buffer_size)
        index = len(args) if error_index is None else error_index
        error_code = method(*args[:index], error_text_c, *args[index:])
        self.process_result(
            error_code=error_code,
            error_text_c=error_text_c,
            method_name=method.__name__,
        )
        return error_code
