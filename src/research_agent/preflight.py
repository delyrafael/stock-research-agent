"""Check the OpenRouter key before any model call (AC-21). Never prints the key."""

from __future__ import annotations

import httpx

from research_agent.errors import ConfigError

TIMEOUT_S = 4.0


async def probe_key(client: httpx.AsyncClient, base_url: str, key: str) -> float:
    """Return the key's usage so far (the cost baseline) or raise ``ConfigError``."""
    try:
        resp = await client.get(
            f"{base_url}/v1/key", headers={"Authorization": f"Bearer {key}"}, timeout=TIMEOUT_S
        )
    except httpx.HTTPError as exc:
        raise ConfigError(
            f"OpenRouter tidak dapat dihubungi (timeout {TIMEOUT_S:.0f} s); periksa koneksi"
        ) from exc
    if resp.status_code in (401, 403):
        raise ConfigError(f"OPENROUTER_API_KEY ditolak oleh OpenRouter (HTTP {resp.status_code})")
    if resp.status_code == 402:
        raise ConfigError("Kredit OpenRouter untuk OPENROUTER_API_KEY tidak cukup (HTTP 402)")
    if resp.status_code != 200:
        raise ConfigError(f"OpenRouter tidak dapat dihubungi (HTTP {resp.status_code})")
    data = resp.json().get("data") or {}
    remaining = data.get("limit_remaining")
    if remaining is not None and remaining <= 0:
        raise ConfigError(
            "Limit kredit OPENROUTER_API_KEY habis (limit_remaining=0). "
            "Tambah kredit atau naikkan limit key di OpenRouter"
        )
    return float(data.get("usage") or 0.0)


async def key_usage(client: httpx.AsyncClient, base_url: str, key: str) -> float | None:
    try:
        resp = await client.get(
            f"{base_url}/v1/key", headers={"Authorization": f"Bearer {key}"}, timeout=TIMEOUT_S
        )
        resp.raise_for_status()
        return float(resp.json()["data"]["usage"])
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        return None
