"""Competitor page fetcher tests."""

from __future__ import annotations

import httpx

from research_panel.providers.page_meta import MAX_BYTES, PageMetaProvider
from tests.provider_utils import mock_client

HTML = """<!doctype html>
<html>
<head>
  <title>  Наш заголовок  </title>
  <meta name="description" content="Описание страницы">
  <link rel="canonical" href="https://example.ru/page">
</head>
<body><h1>Первый H1</h1><h1>Второй H1</h1></body>
</html>
"""


async def test_page_meta_is_parsed() -> None:
    async with mock_client(
        lambda request: httpx.Response(200, text=HTML, headers={"content-type": "text/html; charset=utf-8"})
    ) as client:
        provider = PageMetaProvider(client=client)
        meta = await provider.fetch("https://example.ru/page")

    assert meta.title == "Наш заголовок"
    assert meta.description == "Описание страницы"
    assert meta.h1 == "Первый H1"
    assert meta.canonical == "https://example.ru/page"
    assert meta.error is None


async def test_http_error_is_not_fatal() -> None:
    async with mock_client(lambda request: httpx.Response(404)) as client:
        provider = PageMetaProvider(client=client)
        meta = await provider.fetch("https://example.ru/missing")

    assert meta.error == "HTTP 404"
    assert meta.title is None


async def test_non_html_page_is_reported() -> None:
    async with mock_client(
        lambda request: httpx.Response(200, content=b"%PDF", headers={"content-type": "application/pdf"})
    ) as client:
        provider = PageMetaProvider(client=client)
        meta = await provider.fetch("https://example.ru/file.pdf")

    assert meta.error == "Страница не является HTML"


async def test_too_large_page_is_reported() -> None:
    body = b"<html><title>x</title>" + b"a" * (MAX_BYTES + 10)

    async with mock_client(
        lambda request: httpx.Response(200, content=body, headers={"content-type": "text/html"})
    ) as client:
        provider = PageMetaProvider(client=client)
        meta = await provider.fetch("https://example.ru/huge")

    assert meta.error == "Страница больше 2 МБ"


async def test_redirects_are_followed() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/old":
            return httpx.Response(302, headers={"location": "https://example.ru/new"})
        return httpx.Response(200, text=HTML, headers={"content-type": "text/html"})

    async with mock_client(handler) as client:
        provider = PageMetaProvider(client=client)
        meta = await provider.fetch("https://example.ru/old")

    assert meta.title == "Наш заголовок"


async def test_user_agent_is_set_by_default() -> None:
    provider = PageMetaProvider()
    try:
        assert "ResearchPanelBot/1.0" in provider._client.headers["user-agent"]
    finally:
        await provider.aclose()


async def test_fetch_many_returns_metas_by_url() -> None:
    async with mock_client(
        lambda request: httpx.Response(200, text=HTML, headers={"content-type": "text/html"})
    ) as client:
        provider = PageMetaProvider(client=client)
        metas = await provider.fetch_many(["https://a.ru", "https://b.ru", "https://a.ru"])

    assert set(metas) == {"https://a.ru", "https://b.ru"}
    assert metas["https://a.ru"].title == "Наш заголовок"
