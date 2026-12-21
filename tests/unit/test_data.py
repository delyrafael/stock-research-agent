"""Data sources, resolver and preflight with HTTP mocked by respx."""

from datetime import UTC, datetime

import httpx
import pytest
import respx

from research_agent import preflight, resolver
from research_agent.data import http as http_mod
from research_agent.data import news, yahoo
from research_agent.data.coingecko import BASE_URL, CoinGecko
from research_agent.errors import (
    ConfigError,
    DataUnavailable,
    OutOfScopeCryptoError,
    UnknownTickerError,
)


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    async def instant(_):
        return None
    monkeypatch.setattr(http_mod.asyncio, "sleep", instant)


def chart(symbol, closes, name="PT Contoh Tbk"):
    return {"chart": {"result": [{
        "meta": {"currency": "IDR", "gmtoffset": 25200, "regularMarketPrice": closes[-1],
                 "longName": name, "symbol": symbol},
        "timestamp": [1797811200 + 86400 * i for i in range(len(closes))],
        "indicators": {"quote": [{"close": closes}]},
    }]}}


# --- http retry ----------------------------------------------------------------------------

@respx.mock
async def test_retry_then_success():
    route = respx.get("https://x.test/a").mock(side_effect=[
        httpx.Response(503), httpx.Response(503), httpx.Response(200, text="ok")])
    async with http_mod.make_client() as c:
        resp = await http_mod.get(c, "X", "https://x.test/a")
    assert resp.text == "ok" and route.call_count == 3


@respx.mock
async def test_retry_exhausted_raises_data_unavailable():
    respx.get("https://x.test/a").mock(return_value=httpx.Response(503))
    async with http_mod.make_client() as c:
        with pytest.raises(DataUnavailable, match="HTTP 503"):
            await http_mod.get(c, "X", "https://x.test/a")


@respx.mock
async def test_404_is_not_retried():
    route = respx.get("https://x.test/a").mock(return_value=httpx.Response(404))
    async with http_mod.make_client() as c:
        assert (await http_mod.get(c, "X", "https://x.test/a")).status_code == 404
    assert route.call_count == 1


# --- parsers -------------------------------------------------------------------------------

def test_parse_chart_skips_missing_closes_and_uses_market_dates():
    series = yahoo.parse_chart("BBCA.JK", chart("BBCA.JK", [100.0, None, 102.0]))
    assert series.closes == [100.0, 102.0]
    assert series.currency == "IDR"
    assert series.dates[0].isoformat() == "2026-12-21"  # 00:00 UTC is 07:00 WIB


def test_parse_fundamentals_missing_pe_is_none():
    data = {"quoteSummary": {"result": [{
        "price": {"currency": "IDR"},
        "summaryDetail": {"marketCap": {"raw": 7.3e14}},
        "defaultKeyStatistics": {"trailingEps": {"raw": 483.0}},
        "financialData": {"revenueGrowth": {"raw": 0.077}},
    }]}}
    f = yahoo.parse_fundamentals(data)
    assert f.metrics["pe"].value is None
    assert f.metrics["revenue_growth"].value == pytest.approx(7.7)
    assert f.metrics["eps"].unit == "IDR"


RSS = """<?xml version="1.0"?><rss><channel>
<item><title>Lama - Kontan</title><link>https://a.test/old</link>
  <pubDate>Mon, 07 Dec 2026 01:00:00 GMT</pubDate><source url="x">Kontan</source></item>
<item><title>Baru - Kontan</title><link>https://a.test/new</link>
  <pubDate>Sun, 20 Dec 2026 01:00:00 GMT</pubDate><source url="x">Kontan</source></item>
<item><title>Kemarin</title><link>https://a.test/y</link>
  <pubDate>Sat, 19 Dec 2026 01:00:00 GMT</pubDate></item>
<item><title>Bad link</title><link>javascript:alert(1)</link>
  <pubDate>Sat, 19 Dec 2026 01:00:00 GMT</pubDate></item>
</channel></rss>"""


def test_parse_rss_keeps_last_7_days_newest_first():
    items = news.parse_rss(RSS, datetime(2026, 12, 21, tzinfo=UTC))
    assert [i.title for i in items] == ["Baru", "Kemarin"]
    assert items[0].publisher == "Kontan"
    assert len(items[0].id) == 10


def test_news_query_per_asset_type():
    assert news.news_query("BBCA.JK", "BCA", "idx") == "BBCA saham"
    assert news.news_query("AAPL", "Apple", "us") == "AAPL stock"
    assert news.news_query("BTC", "Bitcoin", "crypto") == "Bitcoin crypto"


# --- resolver ------------------------------------------------------------------------------

TOP = [{"id": "bitcoin", "symbol": "btc", "name": "Bitcoin", "market_cap_rank": 1},
       {"id": "fake-btc", "symbol": "btc", "name": "Fake", "market_cap_rank": 90}]
CHART = "https://query1.finance.yahoo.com/v8/finance/chart/"


def mock_markets():
    respx.get(f"{BASE_URL}/coins/markets").mock(return_value=httpx.Response(200, json=TOP))
    respx.get(f"{BASE_URL}/coins/list").mock(return_value=httpx.Response(
        200, json=[{"id": "tiny", "symbol": "tiny", "name": "Tiny"}]))


async def resolve(sym, forced=None):
    async with http_mod.make_client() as c:
        return await resolver.resolve(sym, c, CoinGecko(c), forced)


@respx.mock
async def test_resolve_idx_without_suffix():
    mock_markets()
    respx.get(CHART + "BBCA.JK").mock(return_value=httpx.Response(200, json=chart("BBCA.JK",
                                                                                   [1.0])))
    respx.get(CHART + "BBCA").mock(return_value=httpx.Response(404))
    a = await resolve("bbca")
    assert (a.canonical, a.asset_type, a.type_source) == ("BBCA.JK", "idx", "probe")


@respx.mock
async def test_resolve_us_when_jk_missing():
    mock_markets()
    respx.get(CHART + "AAPL.JK").mock(return_value=httpx.Response(404))
    respx.get(CHART + "AAPL").mock(return_value=httpx.Response(200, json=chart("AAPL", [1.0])))
    a = await resolve("AAPL")
    assert (a.canonical, a.asset_type) == ("AAPL", "us")


@respx.mock
async def test_resolve_crypto_picks_best_rank_with_note():
    mock_markets()
    a = await resolve("btc")
    assert (a.canonical, a.coingecko_id, a.ambiguity_note) == (
        "BTC", "bitcoin", resolver.AMBIGUOUS_CRYPTO)


@respx.mock
async def test_resolve_crypto_outside_top100_exits_3():
    mock_markets()
    respx.get(CHART + "TINY.JK").mock(return_value=httpx.Response(404))
    respx.get(CHART + "TINY").mock(return_value=httpx.Response(404))
    with pytest.raises(OutOfScopeCryptoError):
        await resolve("TINY")


@respx.mock
async def test_resolve_unknown_exits_2():
    mock_markets()
    respx.get(CHART + "ZZZZQ.JK").mock(return_value=httpx.Response(404))
    respx.get(CHART + "ZZZZQ").mock(return_value=httpx.Response(404))
    with pytest.raises(UnknownTickerError, match="ticker tidak dikenal: ZZZZQ"):
        await resolve("ZZZZQ")


@respx.mock
async def test_forced_idx_adds_suffix_and_probe_has_no_retry():
    route = respx.get(CHART + "BBCA.JK").mock(return_value=httpx.Response(503))
    with pytest.raises(UnknownTickerError, match="tidak bisa diresolusi"):
        await resolve("BBCA", "idx")
    assert route.call_count == 1


@respx.mock
async def test_coingecko_down_without_cache_stops_resolution():
    respx.get(f"{BASE_URL}/coins/markets").mock(return_value=httpx.Response(503))
    with pytest.raises(UnknownTickerError, match="CoinGecko"):
        await resolve("BBCA")


@pytest.mark.parametrize("bad", ["", "BB CA", "../etc", "X" * 20])
async def test_garbage_input_rejected_without_network(bad):
    with respx.mock(assert_all_called=False) as mock:
        with pytest.raises(UnknownTickerError):
            await resolve(bad)
        assert not mock.calls


# --- preflight -----------------------------------------------------------------------------

KEY_URL = "https://openrouter.test/api/v1/key"


@respx.mock
@pytest.mark.parametrize("status,body,msg", [
    (401, {}, "ditolak"), (403, {}, "ditolak"), (402, {}, "tidak cukup"),
    (200, {"data": {"limit_remaining": 0, "usage": 1}}, "habis"),
    (200, {"data": {"limit_remaining": -1, "usage": 1}}, "habis"),
    (503, {}, "tidak dapat dihubungi"),
])
async def test_preflight_failures(status, body, msg):
    respx.get(KEY_URL).mock(return_value=httpx.Response(status, json=body))
    async with httpx.AsyncClient() as c:
        with pytest.raises(ConfigError, match=msg) as info:
            await preflight.probe_key(c, "https://openrouter.test/api", "sk-or-v1-SECRET")
    assert "SECRET" not in str(info.value)


@respx.mock
@pytest.mark.parametrize("remaining", [None, 5.0])
async def test_preflight_ok_returns_usage_baseline(remaining):
    route = respx.get(KEY_URL).mock(return_value=httpx.Response(
        200, json={"data": {"limit_remaining": remaining, "usage": 6.5}}))
    async with httpx.AsyncClient() as c:
        assert await preflight.probe_key(c, "https://openrouter.test/api", "k") == 6.5
    assert route.calls[0].request.headers["Authorization"] == "Bearer k"


@respx.mock
async def test_preflight_network_error():
    respx.get(KEY_URL).mock(side_effect=httpx.ConnectTimeout("slow"))
    async with httpx.AsyncClient() as c:
        with pytest.raises(ConfigError, match="tidak dapat dihubungi"):
            await preflight.probe_key(c, "https://openrouter.test/api", "k")
