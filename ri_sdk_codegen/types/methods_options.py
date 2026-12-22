from pydantic import BaseModel

from ri_sdk_codegen.rendering.text_blocks import DescriptionBlock


class MethodsOptions(BaseModel, extra="forbid"):
    names_overrides: dict[str, str] = {}
    descriptions: dict[str, list[DescriptionBlock]] = {}
