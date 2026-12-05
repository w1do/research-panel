"""Fetch and parse meta tags of competitor pages."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from html.parser import HTMLParser
from typing import Any

import httpx

from research_panel.core.logging import get_logger
from research_panel.providers.base import PageMeta
from research_panel.providers.http import ConcurrencyLimiter
from research_panel.providers.redaction import redact_text

logger = get_logger(__name__)

NAME = "page_meta"
TIMEOUT = 10.0
MAX_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 5
CONCURRENCY = 5
USER_AGENT = "Mozilla/5.0 (compatible; ResearchPanelBot/1.0)"


class PageMetaProvider:
    """Downloads pages and extracts title, description, h1 and canonical."""

    name = NAME

    def __init__(
        self,
        *,
        proxy_url: str | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._client = client or httpx.AsyncClient(
            timeout=httpx.Timeout(TIMEOUT),
            headers={"User-Agent": USER_AGENT},
            follow_redirects=True,
            max_redirects=MAX_REDIRECTS,
            proxy=proxy_url,
        )
        self._limiter = ConcurrencyLimiter(CONCURRENCY)

    async def aclose(self) -> None:
        await self._client.aclose()

    async def fetch(self, url: str) -> PageMeta:
        """Fetch one page; failures are reported in ``error``."""
        await self._limiter.acquire()
        try:
            try:
                async with self._client.stream(
                    "GET",
                    url,
                    timeout=TIMEOUT,
                    follow_redirects=True,
                ) as response:
                    if response.status_code >= 400:
                        return PageMeta(url=url, error=f"HTTP {response.status_code}")
                    content_type = response.headers.get("content-type", "")
                    if content_type and "html" not in content_type.casefold():
                        return PageMeta(url=url, error="Страница не является HTML")
                    chunks: list[bytes] = []
                    total = 0
                    async for chunk in response.aiter_bytes():
                        total += len(chunk)
                        if total > MAX_BYTES:
                            return PageMeta(url=url, error="Страница больше 2 МБ")
                        chunks.append(chunk)
                    encoding = response.encoding or "utf-8"
                raw = b"".join(chunks).decode(encoding, errors="replace")
            except httpx.TooManyRedirects:
                return PageMeta(url=url, error=f"Слишком много редиректов (больше {MAX_REDIRECTS})")
            except httpx.TimeoutException:
                return PageMeta(url=url, error="Превышено время ожидания страницы")
            except httpx.HTTPError as error:
                logger.warning("page fetch failed: %s", url)
                return PageMeta(url=url, error=f"Не удалось загрузить страницу: {redact_text(str(error))}")
        finally:
            self._limiter.release()
        return _parse(url, raw)

    async def fetch_many(self, urls: Iterable[str]) -> dict[str, PageMeta]:
        """Fetch several pages in parallel and return them by URL."""
        unique = [url for url in dict.fromkeys(urls) if url]
        results = await asyncio.gather(*(self.fetch(url) for url in unique))
        return {meta.url: meta for meta in results}


class _MetaParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.description: str | None = None
        self.h1_parts: list[str] = []
        self.canonical: str | None = None
        self._in_title = False
        self._in_h1 = False
        self._h1_found = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {name.lower(): value for name, value in attrs}
        if tag == "title":
            self._in_title = True
        elif tag == "meta":
            name = (attributes.get("name") or "").casefold()
            content = attributes.get("content")
            if name == "description" and content and self.description is None:
                self.description = content.strip()
        elif tag == "h1" and not self._h1_found:
            self._in_h1 = True
            self._h1_found = True
        elif tag == "link":
            rel = (attributes.get("rel") or "").casefold()
            href = attributes.get("href")
            if rel == "canonical" and href and self.canonical is None:
                self.canonical = href.strip()

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag == "h1":
            self._in_h1 = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)
        if self._in_h1:
            self.h1_parts.append(data)

    def title(self) -> str | None:
        return _clean(" ".join(self.title_parts))

    def h1(self) -> str | None:
        return _clean(" ".join(self.h1_parts))


def _clean(value: str) -> str | None:
    text = " ".join(value.split())
    return text or None


def _parse(url: str, html_text: str) -> PageMeta:
    parser = _MetaParser()
    try:
        parser.feed(html_text)
    except (ValueError, AssertionError) as error:
        logger.warning("page parse failed: %s", redact_text(str(error)))
        return PageMeta(url=url, error="Не удалось разобрать HTML страницы")
    return PageMeta(
        url=url,
        title=parser.title(),
        description=parser.description,
        h1=parser.h1(),
        canonical=parser.canonical,
    )


def page_meta_payload(meta: PageMeta) -> dict[str, Any]:
    """Serialise page meta for snapshots."""
    return {
        "title": meta.title,
        "description": meta.description,
        "h1": meta.h1,
        "canonical": meta.canonical,
        "error": meta.error,
    }
