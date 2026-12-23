"""HTTP client factory; tests inject transport via set_test_transport."""
from __future__ import annotations

import httpx

_test_transport: httpx.AsyncBaseTransport | None = None


def set_test_transport(transport: httpx.AsyncBaseTransport | None) -> None:
    global _test_transport
    _test_transport = transport


def make_async_client(*, timeout: float) -> httpx.AsyncClient:
    if _test_transport is not None:
        transport = _test_transport
    else:
        transport = httpx.AsyncHTTPTransport()
    return httpx.AsyncClient(
        transport=transport,
        follow_redirects=False,
        timeout=httpx.Timeout(timeout),
    )