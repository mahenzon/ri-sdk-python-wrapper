from functools import cached_property

from pydantic import BaseModel, Field

from ri_sdk_codegen.codegen_params import TYPES_MODULE_NAME
from ri_sdk_codegen.rendering.text_blocks import DescriptionBlock
from ri_sdk_codegen.types.options_override import MethodOptions
from ri_sdk_codegen.types.sdk_method_param import MethodParamSDK
from ri_sdk_codegen.utils import (
    method_name_to_upper_camel_case,
    ri_sdk_method_name_wo_prefix,
)


class MethodSDK(BaseModel):
    name: str
    url: str
    description_blocks: list[DescriptionBlock]
    params: list[MethodParamSDK]

    # Reviewed ABI and compatibility exceptions, independent of scraped tables.
    abi: list[str] = Field(default_factory=list, exclude=True)
    error_index: int = Field(default=-1, exclude=True)
    legacy_output: str = Field(default="", exclude=True)
    buffer_size: int = Field(default=0, exclude=True)
    bulk_read: str = Field(default="", exclude=True)

    options: MethodOptions = Field(default_factory=MethodOptions, exclude=True)

    @cached_property
    def params_by_names(self) -> dict[str, MethodParamSDK]:
        return {param.name: param for param in self.params}

    @cached_property
    def length_sources(self) -> dict[str, MethodParamSDK]:
        """Map each implicit length argument to the buffer it measures."""
        sources = {}
        for name, option in self.options.params.items():
            if option.auto_len is None:
                continue
            buffer = self.params_by_names[name]
            length = self.params_by_names[option.auto_len]
            if (
                length.name in sources
                or buffer.python_type != "bytes"
                or option.direction != "input"
                or f"[{length.name}]" not in buffer.shared_object_type
                or length.py_ctype != "c_int"
                or length.is_pointer
                or self.is_receive_type(length)
            ):
                msg = f"Invalid auto_len for {self.name}.{name}: {length.name}"
                raise ValueError(msg)
            sources[length.name] = buffer
        return sources

    def is_receive_type(self, param: MethodParamSDK) -> bool:
        if param.py_name == self.legacy_output:
            return True
        override = self.options.params.get(param.name)
        return override.direction == "output" if override else param.is_pointer

    @cached_property
    def write_buffer(self) -> MethodParamSDK | None:
        return next((p for p in self.func_call_params if p.python_type == "bytes"), None)

    @cached_property
    def reads_buffer(self) -> bool:
        return "readBytesLen" in self.params_by_names

    @cached_property
    def func_sdk_call_args(self) -> list[MethodParamSDK]:
        return [p for p in self.params if not p.is_service_param]

    @cached_property
    def func_call_params(self) -> list[MethodParamSDK]:
        """Legacy output placeholders remain optional Python arguments."""
        return [
            p
            for p in self.func_sdk_call_args
            if p.name not in self.length_sources
            and (p.py_name == self.legacy_output or not self.is_receive_type(p))
        ]

    @cached_property
    def func_sdk_receivers(self) -> list[MethodParamSDK]:
        return [p for p in self.func_sdk_call_args if self.is_receive_type(p)]

    @cached_property
    def py_method_name(self) -> str:
        return ri_sdk_method_name_wo_prefix(self.name)

    @cached_property
    def py_module_name(self) -> str:
        return f"{self.py_method_name}_result"

    @cached_property
    def py_module_filename(self) -> str:
        return f"{self.py_module_name}.py"

    @cached_property
    def py_return_type_cls_name(self) -> str:
        return f"{method_name_to_upper_camel_case(self.name)}Result"

    @cached_property
    def py_method_return_type(self) -> str:
        return f"{TYPES_MODULE_NAME}.{self.py_return_type_cls_name}"
