"""CoinGecko public API: top 100 by market cap, full coin list, market data, price history."""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from research_agent.data.http import get
from research_agent.errors import DataUnavailable
from research_agent.models import Fundamentals, Metric, PriceSeries, SourceRef

SOURCE = "CoinGecko"
BASE_URL = "https://api.coingecko.com/api/v3"
LIST_TTL_S = 24 * 3600


class CoinGecko:
    def __init__(
        self, client: httpx.AsyncClient, cache_dir: Path | None = None, demo_key: str | None = None
    ) -> None:
        self.client = client
        self.cache_dir = cache_dir
        self.headers = {"x-cg-demo-api-key": demo_key} if demo_key else None

    async def _json(self, path: str, params: dict[str, Any], *, retry: bool = True) -> Any:  # noqa: ANN401
        resp = await get(
            self.client, SOURCE, f"{BASE_URL}{path}", params=params,
            headers=self.headers, retry=retry,
        )
        if resp.status_code != 200:
            raise DataUnavailable(SOURCE, f"HTTP {resp.status_code}")
        return resp.json()

    async def _cached(self, name: str, path: str, params: dict[str, Any]) -> Any:  # noqa: ANN401
        file = self.cache_dir / f"coingecko-{name}.json" if self.cache_dir else None
        if file and file.is_file() and time.time() - file.stat().st_mtime < LIST_TTL_S:
            return json.loads(file.read_text(encoding="utf-8"))
        data = await self._json(path, params, retry=False)
        if file:
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(json.dumps(data), encoding="utf-8")
        return data

    async def top100(self) -> list[dict[str, Any]]:
        return await self._cached(
            "top100", "/coins/markets",
            {"vs_currency": "usd", "order": "market_cap_desc", "per_page": 100, "page": 1},
        )

    async def coin_list(self) -> list[dict[str, Any]]:
        return await self._cached("list", "/coins/list", {})

    async def find_top100(self, symbol: str) -> dict[str, Any] | None:
        """Best-ranked top-100 coin with this symbol."""
        matches = [c for c in await self.top100() if c.get("symbol", "").upper() == symbol]
        return min(matches, key=lambda c: c.get("market_cap_rank") or 10**9) if matches else None

    async def in_full_list(self, symbol: str) -> bool:
        return any(c.get("symbol", "").upper() == symbol for c in await self.coin_list())

    async def history(self, coin_id: str, days: int = 365) -> PriceSeries:
        data = await self._json(
            f"/coins/{coin_id}/market_chart",
            {"vs_currency": "usd", "days": days, "interval": "daily"},
        )
        by_day: dict[Any, float] = {}
        for ts, price in data.get("prices") or []:
            by_day[datetime.fromtimestamp(ts / 1000, UTC).date()] = float(price)
        if not by_day:
            raise DataUnavailable(SOURCE, f"no price history for {coin_id}")
        days_sorted = sorted(by_day)
        return PriceSeries(
            dates=days_sorted,
            closes=[by_day[d] for d in days_sorted],
            currency="USD",
            source=SourceRef(name=SOURCE, url=f"https://www.coingecko.com/en/coins/{coin_id}"),
        )

    async def fundamentals(self, coin_id: str) -> tuple[Fundamentals, SourceRef]:
        rows = await self._json("/coins/markets", {"vs_currency": "usd", "ids": coin_id})
        if not rows:
            raise DataUnavailable(SOURCE, f"no market data for {coin_id}")
        row = rows[0]

        def num(key: str) -> float | None:
            v = row.get(key)
            return float(v) if isinstance(v, int | float) else None

        return (
            Fundamentals(
                kind="crypto",
                currency="USD",
                metrics={
                    "market_cap": Metric(value=num("market_cap"), unit="USD"),
                    "circulating_supply": Metric(
                        value=num("circulating_supply"), unit=row.get("symbol", "").upper()
                    ),
                    "volume_24h": Metric(value=num("total_volume"), unit="USD"),
                    "rank": Metric(value=num("market_cap_rank")),
                },
            ),
            SourceRef(name=SOURCE, url=f"https://www.coingecko.com/en/coins/{coin_id}"),
        )
