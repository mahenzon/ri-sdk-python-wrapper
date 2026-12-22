class BaseRiSDKException(Exception):
    pass


class MethodCallError(BaseRiSDKException):
    def __init__(
        self,
        error_code: int,
        error_message: bytes,
        method_name: str,
    ) -> None:
        stripped_error_message = self.stripped_bytes(error_message)
        super().__init__(error_code, stripped_error_message, method_name)
        self.original_error_message = error_message
        self.error_message = stripped_error_message
        self.error_code = error_code
        self.method_name = method_name

    @classmethod
    def stripped_bytes(cls, error: bytes) -> bytes:
        """Return the message before the first NUL in the SDK error buffer."""
        return error.partition(b"\0")[0]

    @property
    def message_as_text(self) -> str:
        return self.error_message.decode(errors="replace")

    def __str__(self) -> str:
        return f"{self.method_name} failed ({self.error_code}): {self.message_as_text}"
