"""Shared HTTP client with the retry rule from AC-12: 1 try + 2 retries on transient errors."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Awaitable, Callable
from typing import Any

import httpx

from research_agent.errors import DataUnavailable

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
TRANSIENT_STATUS = {429, 500, 502, 503, 504}
BACKOFF_S = (0.5, 1.0)

Sleep = Callable[[float], Awaitable[None]]


def make_client(timeout: float = 10.0) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        headers={"User-Agent": USER_AGENT}, timeout=timeout, follow_redirects=True
    )


async def get(
    client: httpx.AsyncClient,
    source: str,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    retry: bool = True,
    sleep: Sleep = asyncio.sleep,
) -> httpx.Response:
    """GET with retries on timeouts, connection errors and 429/5xx.

    Other 4xx responses are returned to the caller unchanged; the final failure of a
    transient error raises ``DataUnavailable``.
    """
    attempts = 1 + (len(BACKOFF_S) if retry else 0)
    reason = ""
    for attempt in range(attempts):
        try:
            resp = await client.get(url, params=params, headers=headers)
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            reason = type(exc).__name__
        else:
            if resp.status_code not in TRANSIENT_STATUS:
                return resp
            reason = f"HTTP {resp.status_code}"
        if attempt < attempts - 1:
            await sleep(BACKOFF_S[attempt] + random.uniform(0, 0.2))
    raise DataUnavailable(source, reason)
