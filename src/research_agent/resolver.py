"""Ticker -> asset type, without the model and without retries (design 5.3, order D-07).

Without --type: .JK suffix -> idx; top-100 coin -> crypto; probe SYM.JK and SYM in
parallel (idx wins); coin outside the top 100 -> exit 3; otherwise exit 2.
"""

from __future__ import annotations

import asyncio
from typing import Literal

import httpx

from research_agent.data import yahoo
from research_agent.data.coingecko import CoinGecko
from research_agent.errors import DataUnavailable, OutOfScopeCryptoError, UnknownTickerError
from research_agent.models import AssetType, ResolvedAsset

STEP_TIMEOUT_S = 3.0
AMBIGUOUS_CRYPTO = "ambiguous_crypto"  # rendered per language by the report
HINT = "Coba --type idx|us|crypto"


def _unknown(sym: str) -> UnknownTickerError:
    return UnknownTickerError(f"ticker tidak dikenal: {sym}. {HINT}")


def _unavailable(source: str, reason: str) -> UnknownTickerError:
    return UnknownTickerError(
        f"ticker tidak bisa diresolusi: {source} tidak merespons ({reason}). "
        f"Coba lagi atau gunakan --type idx|us|crypto"
    )


async def _probe(client: httpx.AsyncClient, symbol: str) -> tuple[str, str | None]:
    """('found' | 'not_found' | 'unavailable', display name or reason)."""
    try:
        found, name = await asyncio.wait_for(yahoo.probe(client, symbol), STEP_TIMEOUT_S)
    except (TimeoutError, DataUnavailable, httpx.HTTPError) as exc:
        return "unavailable", type(exc).__name__ if not str(exc) else str(exc)
    return ("found", name) if found else ("not_found", None)


async def _step(coro: object, source: str) -> object:
    try:
        return await asyncio.wait_for(coro, STEP_TIMEOUT_S)  # type: ignore[arg-type]
    except (TimeoutError, DataUnavailable, httpx.HTTPError) as exc:
        raise _unavailable(source, str(exc) or type(exc).__name__) from exc


async def resolve(
    raw: str,
    client: httpx.AsyncClient,
    coingecko: CoinGecko,
    forced: AssetType | None = None,
) -> ResolvedAsset:
    sym = raw.strip().upper()
    if not sym or len(sym) > 15 or not sym.replace(".", "").replace("-", "").isalnum():
        raise _unknown(raw)

    async def stock(symbol: str, kind: AssetType, source: Literal["flag", "suffix", "probe"]
                    ) -> ResolvedAsset:
        status, info = await _probe(client, symbol)
        if status == "unavailable":
            raise _unavailable("Yahoo Finance", info or "")
        if status == "not_found":
            raise _unknown(sym)
        return ResolvedAsset(input_symbol=raw, canonical=symbol, asset_type=kind,
                             type_source=source, display_name=info or symbol)

    async def crypto(coin: dict, source: Literal["flag", "probe"], note: str | None = None
                     ) -> ResolvedAsset:
        return ResolvedAsset(
            input_symbol=raw, canonical=coin["symbol"].upper(), asset_type="crypto",
            type_source=source, display_name=coin.get("name") or coin["symbol"].upper(),
            coingecko_id=coin["id"], ambiguity_note=note,
        )

    base = sym.removesuffix(".JK")
    if forced == "idx":
        return await stock(f"{base}.JK", "idx", "flag")
    if forced == "us":
        return await stock(sym, "us", "flag")
    if forced == "crypto":
        coin = await _step(coingecko.find_top100(sym), "CoinGecko")
        if coin:
            return await crypto(coin, "flag")  # type: ignore[arg-type]
        if await _step(coingecko.in_full_list(sym), "CoinGecko"):
            raise OutOfScopeCryptoError(f"{sym} di luar cakupan (top 100 CoinGecko)")
        raise _unknown(sym)

    # 1. explicit .JK suffix
    if sym.endswith(".JK"):
        return await stock(sym, "idx", "suffix")
    # 2. top-100 coin
    coin = await _step(coingecko.find_top100(sym), "CoinGecko")
    if coin:
        return await crypto(coin, "probe", AMBIGUOUS_CRYPTO)  # type: ignore[arg-type]
    # 3+4. probe SYM.JK and SYM in parallel; IDX wins
    (jk_status, jk_info), (us_status, us_info) = await asyncio.gather(
        _probe(client, f"{sym}.JK"), _probe(client, sym)
    )
    if jk_status == "found":
        return ResolvedAsset(input_symbol=raw, canonical=f"{sym}.JK", asset_type="idx",
                             type_source="probe", display_name=jk_info or f"{sym}.JK")
    if us_status == "found":
        return ResolvedAsset(input_symbol=raw, canonical=sym, asset_type="us",
                             type_source="probe", display_name=us_info or sym)
    if "unavailable" in (jk_status, us_status):
        raise _unavailable("Yahoo Finance", jk_info or us_info or "")
    # 5. a coin, but outside the top 100
    if await _step(coingecko.in_full_list(sym), "CoinGecko"):
        raise OutOfScopeCryptoError(f"{sym} di luar cakupan (top 100 CoinGecko)")
    raise _unknown(sym)
