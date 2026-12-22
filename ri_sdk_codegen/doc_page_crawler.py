import logging
import re
from collections.abc import Iterator
from dataclasses import dataclass

import requests
from bs4 import BeautifulSoup, PageElement, Tag

from ri_sdk_codegen.rendering.text_blocks import DescriptionBlock
from ri_sdk_codegen.types import MethodParamSDK, MethodSDK

log = logging.getLogger(__name__)
METHOD_HEADING = re.compile("^RI_SDK_")
DESCRIPTION_ID = "описание-метода"
PARAMETERS_ID = "параметры-и-возвращаемые-значения"
PARAMETER_COLUMNS = 4


def description_block(tag: Tag) -> DescriptionBlock | None:
    if tag.name in ("p", "h3"):
        return DescriptionBlock(values=tag.text.split("\n"))
    if tag.name in ("ol", "ul"):
        return DescriptionBlock(
            values=[item.text for item in tag.find_all("li")],
            type="ordered-list-block" if tag.name == "ol" else "unordered-list-block",
        )
    if tag.name == "table":
        rows = [
            [cell.text.strip() for cell in row.find_all(["th", "td"])]
            for row in tag.find_all("tr")
        ]
        return DescriptionBlock.from_table_rows(
            rows, first_row_is_header=tag.find("th") is not None
        )
    log.warning("Unexpected description tag %s", tag.name)
    return None


@dataclass
class DocPageCrawler:
    url: str
    request_timeout: int = 10

    def _require_tag(self, element: PageElement | None, label: str) -> Tag:
        if not isinstance(element, Tag):
            msg = f"Missing {label} on {self.url}"
            raise ValueError(msg)
        return element

    def _section(self, soup: BeautifulSoup, section_id: str) -> Iterator[Tag]:
        heading = self._require_tag(soup.find("h2", id=section_id), section_id)
        for tag in heading.next_siblings:
            if not isinstance(tag, Tag):
                continue
            if tag.name == "h2":
                return
            yield tag

    def _get_description_blocks(self, soup: BeautifulSoup) -> list[DescriptionBlock]:
        blocks = []
        for tag in self._section(soup, DESCRIPTION_ID):
            block = description_block(tag)
            if block:
                blocks.append(block)
        if not blocks:
            msg = f"Empty method description on {self.url}"
            raise ValueError(msg)
        return blocks

    def _get_params(self, soup: BeautifulSoup) -> list[MethodParamSDK]:
        section = self._section(soup, PARAMETERS_ID)
        table = self._require_tag(
            next((tag for tag in section if tag.name == "table"), None),
            "parameter table",
        )
        params = []
        for row in table.find_all("tr")[1:]:  # Skip the header.
            cells = row.find_all("td")
            if len(cells) != PARAMETER_COLUMNS:
                msg = f"Unexpected parameter columns on {self.url}"
                raise ValueError(msg)
            name, c_type, _grpc_type, description = cells
            params.append(
                MethodParamSDK(
                    name=name.get_text(strip=True),
                    shared_object_type=c_type.get_text(strip=True),
                    description=description.get_text(strip=True),
                )
            )
        return params

    def prepare_method_sdk_info(self) -> MethodSDK:
        log.debug("Read URL %s", self.url)
        response = requests.get(self.url, timeout=self.request_timeout)
        response.raise_for_status()
        soup = BeautifulSoup(response.content, "html.parser")
        heading = self._require_tag(
            soup.find("h1", string=METHOD_HEADING), "RI_SDK_ heading"
        )
        return MethodSDK(
            name=heading.get_text(),
            url=self.url,
            description_blocks=self._get_description_blocks(soup),
            params=self._get_params(soup),
        )
