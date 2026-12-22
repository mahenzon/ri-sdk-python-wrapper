"""Store the vendor's declaration and derive its Python representation."""

from functools import cached_property
from typing import Literal, NamedTuple

from pydantic import BaseModel, field_validator

from ri_sdk_codegen.rendering.render_helpers import create_param_python_name

PythonType = Literal["bool", "int", "float", "str", "bytes"]
CType = Literal["c_bool", "c_uint8", "c_int", "c_float", "c_char_p", "c_ulonglong"]


class BindingType(NamedTuple):
    python: PythonType
    ctype: CType


# Documentation types describe the public inputs and results. The reviewed
# inventory separately specifies the actual native ABI, including exceptions.
BINDINGS = {
    "bool (тип C)": BindingType("bool", "c_bool"),
    "uint8_t (тип C)": BindingType("int", "c_uint8"),
    "int (тип C)": BindingType("int", "c_int"),
    "*int (тип C)": BindingType("int", "c_int"),
    "float (тип C)": BindingType("float", "c_float"),
    "*float (тип C)": BindingType("float", "c_float"),
    "char[] (тип C)": BindingType("str", "c_char_p"),
    "char[1000] (тип C)": BindingType("str", "c_char_p"),
    "*long long unsigned (тип C)": BindingType("bytes", "c_ulonglong"),
    "*long long unsigned[len] (тип C)": BindingType("bytes", "c_ulonglong"),
}


class MethodParamSDK(BaseModel, extra="forbid"):
    name: str
    shared_object_type: str
    description: str

    @field_validator("shared_object_type")
    @classmethod
    def validate_shared_type(cls, value: str) -> str:
        if value not in BINDINGS:
            msg = f"Unrecognized shared_object_type: {value!r}"
            raise ValueError(msg)
        return value

    @property
    def python_type(self) -> PythonType:
        return BINDINGS[self.shared_object_type].python

    @property
    def py_ctype(self) -> CType:
        return BINDINGS[self.shared_object_type].ctype

    @property
    def is_pointer(self) -> bool:
        return self.shared_object_type.startswith("*")

    @cached_property
    def py_name(self) -> str:
        return create_param_python_name(self.name)

    @property
    def is_service_param(self) -> bool:
        return self.name in {"errorCode", "errorText"}
