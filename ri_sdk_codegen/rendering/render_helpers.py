import textwrap

from ri_sdk_codegen.rendering.render_configs import (
    DEFAULT_MAX_WIDTH,
    METHOD_BODY_INDENT,
    METHOD_PARAM_SUBSEQUENT_INDENT,
    REGULAR_INDENT,
)
from ri_sdk_codegen.types import MethodParamSDK, MethodSDK


def comment_ctype_param(p: MethodParamSDK) -> str:
    return f"# name: {p.name}; object type: {p.shared_object_type}"


def lib_ctype_param(abi: str) -> str:
    types = {
        "int": "ctypes.c_int",
        "float": "ctypes.c_float",
        "uint8_t": "ctypes.c_uint8",
        "uint64_t": "ctypes.c_ulonglong",
        "_Bool": "ctypes.c_bool",
        "char*": "ctypes.c_char_p",
    }
    if abi.endswith("*") and abi != "char*":
        return f"ctypes.POINTER({types[abi[:-1]]})"
    return types[abi]


def legacy_default(m: MethodSDK, p: MethodParamSDK) -> str:
    if p.py_name == m.legacy_output:
        return {"str": ' = ""', "float": " = 0.0"}[p.python_type]
    return ""


def function_param(p: MethodParamSDK) -> str:
    line = f"{p.py_name}: {p.python_type}"
    if p.name == "async":
        line += " = False"
    return line


def param_text_doc(p: MethodParamSDK) -> str:
    return textwrap.fill(
        p.description,
        width=DEFAULT_MAX_WIDTH,
        initial_indent=f"{METHOD_BODY_INDENT}:param {p.py_name}: ",
        subsequent_indent=METHOD_PARAM_SUBSEQUENT_INDENT,
        fix_sentence_endings=True,
    )


def receiver_var_comment(p: MethodParamSDK, indent_size: int = 2) -> str:
    indent = REGULAR_INDENT * indent_size
    return textwrap.fill(
        p.description,
        width=DEFAULT_MAX_WIDTH,
        initial_indent=f"{indent}# {p.name} - ",
        subsequent_indent=f"{indent}#{REGULAR_INDENT}",
        fix_sentence_endings=True,
    )


def input_check(m: MethodSDK, p: MethodParamSDK) -> str:
    if p.py_name == m.legacy_output or p.python_type == "bytes":
        return ""
    if m.reads_buffer and p.name == "len":
        return f"utils.check_length({p.py_name})"
    check = {
        "c_int": "check_int32",
        "c_uint8": "check_uint8",
        "c_bool": "check_bool",
        "c_float": "check_float32",
        "c_char_p": "check_string",
    }[p.py_ctype]
    return f'utils.{check}("{p.py_name}", {p.py_name})'


def prepare_param_for_sdk_call(m: MethodSDK, p: MethodParamSDK) -> str:
    if p.py_name == m.legacy_output:
        return f"out_{p.py_name}"
    if buffer := m.length_sources.get(p.name):
        return f"len({buffer.py_name})"
    if p.py_ctype in ("c_uint8", "c_bool"):
        return f"ctypes.{p.py_ctype}({p.py_name})"
    if p.python_type == "str":
        return f"{p.py_name}.encode()"
    if p.python_type == "bytes" and not m.is_receive_type(p):
        return "ctypes.addressof(write_buffer)"
    return p.py_name


def prepare_param_for_sdk_call_result(
    m: MethodSDK,
    p: MethodParamSDK,
) -> str:
    if p.py_name == m.legacy_output:
        value = f"out_{p.py_name}.value"
        return value + '.decode(errors="replace")' if p.python_type == "str" else value
    if p.name == "wroteBytesLen":
        return f"utils.checked_count({p.py_name}.value, len(buf))"
    if p.python_type == "bytes":
        return "data"
    if p.python_type == "bool":
        return f"bool({p.py_name})"
    return f"{p.py_name}.value"


def method_description(
    m: MethodSDK,
    max_width: int = DEFAULT_MAX_WIDTH,
) -> str:
    return "\n\n".join(block.process(max_width) for block in m.description_blocks)
