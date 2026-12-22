"""Handwritten corrections to method names, descriptions and parameter directions."""

from typing import Literal

from pydantic import BaseModel, Field

from ri_sdk_codegen.rendering.text_blocks import DescriptionBlock


class ParamOptions(BaseModel, extra="forbid"):
    direction: Literal["input", "output"] | None = None
    auto_len: str | None = Field(
        default=None,
        description="Name of the native length parameter derived from this buffer.",
    )


class MethodOptions(BaseModel, extra="forbid"):
    params: dict[str, ParamOptions] = Field(default_factory=dict)


class MethodsOptions(BaseModel, extra="forbid"):
    names_overrides: dict[str, str] = Field(default_factory=dict)
    descriptions: dict[str, list[DescriptionBlock]] = Field(default_factory=dict)
