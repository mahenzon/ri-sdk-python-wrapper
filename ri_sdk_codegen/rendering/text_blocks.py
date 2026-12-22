from __future__ import annotations

import textwrap
from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, Field

from ri_sdk_codegen.rendering.render_configs import (
    METHOD_BODY_INDENT,
    METHOD_PARAM_SUBSEQUENT_INDENT,
)


class DescriptionBlock(BaseModel):
    values: list[str]
    type: Literal[
        "block", "list-block", "unordered-list-block", "ordered-list-block"
    ] = "block"
    separator: str = Field("\n", exclude=True)

    @classmethod
    def from_table_rows(
        cls,
        rows: Sequence[Sequence[str]],
        first_row_is_header: bool = False,
    ) -> DescriptionBlock:
        lines = [" | ".join(row) for row in rows]
        if first_row_is_header and lines:
            lines[0] = "# " + lines[0]
        return cls(values=lines, type="list-block")

    def process(self, max_width: int) -> str:
        wrapper = textwrap.TextWrapper(
            width=max_width,
            initial_indent=METHOD_BODY_INDENT,
            subsequent_indent=(
                METHOD_BODY_INDENT
                if self.type == "block"
                else METHOD_PARAM_SUBSEQUENT_INDENT
            ),
            fix_sentence_endings=True,
        )
        lines = self.values
        if self.type == "unordered-list-block":
            lines = [f"- {value}" for value in self.values]
        elif self.type == "ordered-list-block":
            lines = [f"{i}. {value}" for i, value in enumerate(self.values, start=1)]
        return self.separator.join(map(wrapper.fill, lines))
