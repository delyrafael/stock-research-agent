"""Yahoo Finance public JSON endpoints: price history, fundamentals and a resolver probe.

Unofficial and undocumented; prices are delayed.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import httpx

from research_agent.data.http import get
from research_agent.errors import DataUnavailable
from research_agent.models import Fundamentals, Metric, PriceSeries, SourceRef

SOURCE = "Yahoo Finance"
CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
SUMMARY_URL = "https://query2.finance.yahoo.com/v10/finance/quoteSummary/{symbol}"
COOKIE_URL = "https://fc.yahoo.com"
CRUMB_URL = "https://query2.finance.yahoo.com/v1/test/getcrumb"
PAGE_URL = "https://finance.yahoo.com/quote/{symbol}"


def _market_tz(meta: dict[str, Any]) -> timezone:
    return timezone(timedelta(seconds=int(meta.get("gmtoffset") or 0)))


def parse_chart(symbol: str, data: dict[str, Any]) -> PriceSeries:
    result = ((data.get("chart") or {}).get("result") or [None])[0]
    if not result:
        raise DataUnavailable(SOURCE, f"no price data for {symbol}")
    meta = result.get("meta") or {}
    tz = _market_tz(meta)
    closes = ((result.get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
    dates, values = [], []
    for ts, close in zip(result.get("timestamp") or [], closes, strict=False):
        if close is None:
            continue
        dates.append(datetime.fromtimestamp(ts, UTC).astimezone(tz).date())
        values.append(float(close))
    if not values:
        raise DataUnavailable(SOURCE, f"no closing prices for {symbol}")
    return PriceSeries(
        dates=dates,
        closes=values,
        currency=meta.get("currency") or "",
        source=SourceRef(name=SOURCE, url=PAGE_URL.format(symbol=symbol)),
    )


async def history(client: httpx.AsyncClient, symbol: str, range_: str = "2y") -> PriceSeries:
    resp = await get(
        client, SOURCE, CHART_URL.format(symbol=symbol),
        params={"range": range_, "interval": "1d"},
    )
    if resp.status_code == 404:
        raise DataUnavailable(SOURCE, f"{symbol} not found")
    resp.raise_for_status()
    return parse_chart(symbol, resp.json())


async def probe(client: httpx.AsyncClient, symbol: str) -> tuple[bool, str | None]:
    """Resolver check without retries: (exists, display name)."""
    resp = await get(
        client, SOURCE, CHART_URL.format(symbol=symbol),
        params={"range": "5d", "interval": "1d"}, retry=False,
    )
    if resp.status_code == 404:
        return False, None
    if resp.status_code != 200:
        raise DataUnavailable(SOURCE, f"HTTP {resp.status_code}")
    result = ((resp.json().get("chart") or {}).get("result") or [None])[0]
    if not result:
        return False, None
    meta = result.get("meta") or {}
    has_price = meta.get("regularMarketPrice") is not None
    return has_price, meta.get("longName") or meta.get("shortName")


def _raw(value: Any) -> float | None:  # noqa: ANN401 - Yahoo mixes {"raw": x} and plain numbers
    if isinstance(value, dict):
        value = value.get("raw")
    return float(value) if isinstance(value, int | float) else None


def parse_fundamentals(data: dict[str, Any]) -> Fundamentals:
    result = ((data.get("quoteSummary") or {}).get("result") or [None])[0] or {}
    price = result.get("price") or {}
    detail = result.get("summaryDetail") or {}
    stats = result.get("defaultKeyStatistics") or {}
    fin = result.get("financialData") or {}
    currency = price.get("currency") or fin.get("financialCurrency") or ""
    growth = _raw(fin.get("revenueGrowth"))
    return Fundamentals(
        kind="stock",
        currency=currency,
        metrics={
            "pe": Metric(value=_raw(detail.get("trailingPE"))),
            "eps": Metric(value=_raw(stats.get("trailingEps")), unit=currency),
            "market_cap": Metric(value=_raw(detail.get("marketCap")), unit=currency),
            "revenue_growth": Metric(
                value=None if growth is None else growth * 100, unit="%"
            ),
        },
    )


class YahooSession:
    """Holds the cookie + crumb pair that the fundamentals endpoint requires."""

    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client
        self.crumb: str | None = None

    async def _crumb(self, refresh: bool) -> str:
        if self.crumb and not refresh:
            return self.crumb
        await get(self.client, SOURCE, COOKIE_URL)  # 404 is expected; it sets the cookie
        resp = await get(self.client, SOURCE, CRUMB_URL)
        crumb = resp.text.strip()
        if resp.status_code != 200 or not crumb or "<" in crumb:
            raise DataUnavailable(SOURCE, "could not open a session for fundamentals")
        self.crumb = crumb
        return crumb

    async def fundamentals(self, symbol: str) -> tuple[Fundamentals, SourceRef]:
        modules = "price,summaryDetail,defaultKeyStatistics,financialData"
        for refresh in (False, True):
            crumb = await self._crumb(refresh)
            resp = await get(
                self.client, SOURCE, SUMMARY_URL.format(symbol=symbol),
                params={"modules": modules, "crumb": crumb},
            )
            if resp.status_code == 401 and not refresh:
                continue
            if resp.status_code != 200:
                raise DataUnavailable(SOURCE, f"fundamentals HTTP {resp.status_code}")
            return parse_fundamentals(resp.json()), SourceRef(
                name=SOURCE, url=PAGE_URL.format(symbol=symbol)
            )
        raise DataUnavailable(SOURCE, "session rejected")
