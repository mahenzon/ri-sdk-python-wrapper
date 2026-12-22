from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup


def discover_methods(url: str) -> dict[str, str]:
    """The API sidebar lists every method, often twice for desktop and mobile."""
    response = requests.get(url, timeout=15)
    response.raise_for_status()
    soup = BeautifulSoup(response.content, "html.parser")
    pages: dict[str, str] = {}
    for link in soup.select('a[href^="/docs/"]'):
        name = link.get_text(strip=True)
        href = link["href"]
        if not name.startswith("RI_SDK_") or not isinstance(href, str):
            continue
        target = urljoin(response.url, href)
        if urlsplit(target).netloc != urlsplit(response.url).netloc:
            raise ValueError(target)
        if pages.setdefault(name, target) != target:
            msg = f"Conflicting URLs for {name}"
            raise ValueError(msg)
    if not pages or len(set(pages.values())) != len(pages):
        msg = "Expected a distinct URL for every API method"
        raise ValueError(msg)
    return pages
