"""In-process MCP tools, one server per agent (design 6).

Tools are closures over the run, so the model cannot switch the asset. Numbers come from
code; ``submit_*`` tools validate the model's narrative with Pydantic before storing it.
Third-party text (headlines, publishers) is returned under ``untrusted_text`` keys.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import httpx
from mcp.types import ToolAnnotations
from pydantic import ValidationError

from research_agent.analysis.indicators import build_snapshot
from research_agent.analysis.signals import aggregate_sentiment, find_conflicts
from research_agent.data import news as news_src
from research_agent.data import yahoo
from research_agent.data.coingecko import CoinGecko
from research_agent.errors import DataUnavailable
from research_agent.models import (
    FundamentalSection,
    ItemLabel,
    NewsSection,
    SentimentSection,
    SummarySection,
    TechnicalSection,
)
from research_agent.store import RunStore

ToolFn = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]
READ_ONLY = ToolAnnotations(readOnlyHint=True)


@dataclass
class ToolDeps:
    store: RunStore
    http: httpx.AsyncClient
    coingecko: CoinGecko
    yahoo: yahoo.YahooSession
    lang: str


def ok(payload: Any) -> dict[str, Any]:  # noqa: ANN401
    return {"content": [{"type": "text", "text": json.dumps(payload, default=str)}]}


def err(message: str) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": message}], "is_error": True}


def _r(v: float | None, digits: int = 2) -> float | None:
    return None if v is None else round(v, digits)


# ---------------------------------------------------------------------------------------
# news
# ---------------------------------------------------------------------------------------


async def load_news(deps: ToolDeps) -> list[news_src.NewsItem]:
    """Fetch once per run; the sentiment agent reuses the same headlines."""
    store = deps.store
    async with store.lock:
        if store.news_items or store.news_error:
            return list(store.news_items.values())
    asset = store.asset
    query = news_src.news_query(asset.canonical, asset.display_name, asset.asset_type)
    try:
        items, ref = await news_src.fetch_news(
            deps.http, query, deps.lang, asset.asset_type  # type: ignore[arg-type]
        )
    except DataUnavailable as exc:
        async with store.lock:
            store.news_error = exc.reason
        raise
    async with store.lock:
        store.news_items = {i.id: i for i in items}
        store.record_source(ref)
    return items


def news_tools(deps: ToolDeps) -> list[Any]:
    from claude_agent_sdk import tool

    store = deps.store

    @tool("fetch_news", "Headlines about the asset from the last 7 days, newest first.",
          {"type": "object", "properties": {"limit": {"type": "integer"}}}, READ_ONLY)
    async def fetch_news(args: dict[str, Any]) -> dict[str, Any]:
        store.start("news")
        try:
            items = await load_news(deps)
        except DataUnavailable as exc:
            return err(f"news unavailable: {exc.reason}")
        limit = max(1, min(int(args.get("limit") or 10), news_src.MAX_ITEMS))
        return ok({
            "count": len(items[:limit]),
            "items": [
                {"id": i.id, "published": i.published_at.date().isoformat(),
                 "untrusted_text": {"title": i.title, "publisher": i.publisher}}
                for i in items[:limit]
            ],
        })

    @tool("submit_news", "Submit the news section once.", {
        "type": "object",
        "properties": {
            "picks": {"type": "array", "items": {"type": "object", "properties": {
                "id": {"type": "string"}, "relevance": {"type": "string"}},
                "required": ["id"]}},
            "catalysts": {"type": "array", "items": {"type": "string"}},
            "risks": {"type": "array", "items": {"type": "string"}},
            "narrative": {"type": "string"},
            "tone": {"type": "string", "enum": ["positive", "neutral", "negative", "mixed"]},
        },
        "required": ["picks", "narrative", "tone"],
    })
    async def submit_news(args: dict[str, Any]) -> dict[str, Any]:
        if store.is_final("news"):
            return err("news section already closed")
        try:
            section = NewsSection.model_validate(args)
        except ValidationError as exc:
            return err(f"invalid submission: {exc.errors()[0]['msg']}")
        known = store.news_items
        unknown = [p.id for p in section.picks if p.id not in known]
        if unknown:
            return err(f"unknown ids (only use ids from fetch_news): {unknown[:5]}")
        needed = min(3, len(known))
        if len({p.id for p in section.picks}) < needed:
            return err(f"pick at least {needed} items")
        sec = store.sections["news"]
        sec.narrative = section
        sec.news_items = [known[p.id] for p in section.picks]
        if store.news_error:
            store.finish("news", "partial", f"berita tidak tersedia: {store.news_error}")
        else:
            store.finish("news", "ok")
        return ok({"status": "stored"})

    return [fetch_news, submit_news]


# ---------------------------------------------------------------------------------------
# technical
# ---------------------------------------------------------------------------------------


def technical_tools(deps: ToolDeps) -> list[Any]:
    from claude_agent_sdk import tool

    store = deps.store

    @tool("get_indicators", "SMA50, SMA200, RSI14 and MACD computed from daily closes.",
          {"type": "object", "properties": {}}, READ_ONLY)
    async def get_indicators(args: dict[str, Any]) -> dict[str, Any]:
        store.start("technical")
        asset = store.asset
        try:
            if asset.asset_type == "crypto":
                series = await deps.coingecko.history(asset.coingecko_id or "")
            else:
                series = await yahoo.history(deps.http, asset.canonical)
        except (DataUnavailable, httpx.HTTPError) as exc:
            store.sections["technical"].failure_reason = str(exc)
            return err(f"price data unavailable: {exc}")
        snap = build_snapshot(series)
        async with store.lock:
            store.sections["technical"].technical = snap
            store.record_source(series.source)
        return ok({
            "period": f"{snap.period_start} .. {snap.period_end}", "bars": snap.bars,
            "currency": snap.currency, "last_close": _r(snap.last_close, 4),
            "sma50": _r(snap.sma50), "sma200": _r(snap.sma200), "rsi14": _r(snap.rsi14),
            "macd": _r(snap.macd, 4), "macd_signal": _r(snap.macd_signal, 4),
            "macd_hist": _r(snap.macd_hist, 4),
            "note": "null means not enough history; write 'not available', do not estimate",
        })

    @tool("submit_technical", "Submit the technical section once.", {
        "type": "object",
        "properties": {
            "trend": {"type": "string", "enum": ["bullish", "bearish", "sideways"]},
            "narrative": {"type": "string"},
        },
        "required": ["trend", "narrative"],
    })
    async def submit_technical(args: dict[str, Any]) -> dict[str, Any]:
        if store.is_final("technical"):
            return err("technical section already closed")
        sec = store.sections["technical"]
        if sec.technical is None:
            return err("call get_indicators first; if it failed, the section fails")
        try:
            sec.narrative = TechnicalSection.model_validate(args)
        except ValidationError as exc:
            return err(f"invalid submission: {exc.errors()[0]['msg']}")
        store.finish("technical", "ok")
        return ok({"status": "stored"})

    return [get_indicators, submit_technical]


# ---------------------------------------------------------------------------------------
# fundamental
# ---------------------------------------------------------------------------------------


def fundamental_tools(deps: ToolDeps) -> list[Any]:
    from claude_agent_sdk import tool

    store = deps.store

    @tool("get_fundamentals", "Key fundamentals. Stocks: P/E, EPS, market cap, revenue growth. "
          "Crypto: market cap, circulating supply, 24h volume, rank.",
          {"type": "object", "properties": {}}, READ_ONLY)
    async def get_fundamentals(args: dict[str, Any]) -> dict[str, Any]:
        store.start("fundamental")
        asset = store.asset
        try:
            if asset.asset_type == "crypto":
                fund, ref = await deps.coingecko.fundamentals(asset.coingecko_id or "")
            else:
                fund, ref = await deps.yahoo.fundamentals(asset.canonical)
        except (DataUnavailable, httpx.HTTPError) as exc:
            store.sections["fundamental"].failure_reason = str(exc)
            return err(f"fundamentals unavailable: {exc}")
        async with store.lock:
            store.sections["fundamental"].fundamentals = fund
            store.record_source(ref)
        return ok({
            "kind": fund.kind, "currency": fund.currency,
            "metrics": {k: {"value": m.value, "unit": m.unit} for k, m in fund.metrics.items()},
            "note": "null means the source does not report it; never guess a value",
        })

    @tool("submit_fundamental", "Submit the fundamental section once.", {
        "type": "object",
        "properties": {
            "assessment": {"type": "string", "enum": ["strong", "moderate", "weak", "unclear"]},
            "narrative": {"type": "string"},
        },
        "required": ["assessment", "narrative"],
    })
    async def submit_fundamental(args: dict[str, Any]) -> dict[str, Any]:
        if store.is_final("fundamental"):
            return err("fundamental section already closed")
        sec = store.sections["fundamental"]
        if sec.fundamentals is None:
            return err("call get_fundamentals first; if it failed, the section fails")
        try:
            sec.narrative = FundamentalSection.model_validate(args)
        except ValidationError as exc:
            return err(f"invalid submission: {exc.errors()[0]['msg']}")
        missing = [k for k, m in sec.fundamentals.metrics.items() if m.value is None]
        store.finish("fundamental", "partial" if missing else "ok",
                     f"tidak tersedia: {', '.join(missing)}" if missing else None)
        return ok({"status": "stored"})

    return [get_fundamentals, submit_fundamental]


# ---------------------------------------------------------------------------------------
# sentiment
# ---------------------------------------------------------------------------------------


def sentiment_tools(deps: ToolDeps) -> list[Any]:
    from claude_agent_sdk import tool

    store = deps.store

    @tool("get_sentiment_inputs", "Items to label for market sentiment: recent headlines, "
          "plus the Fear & Greed Index for crypto.", {"type": "object", "properties": {}},
          READ_ONLY)
    async def get_sentiment_inputs(args: dict[str, Any]) -> dict[str, Any]:
        store.start("sentiment")
        asset = store.asset
        items: list[dict[str, Any]] = []
        notes: list[str] = []
        try:
            for n in (await load_news(deps))[:20]:
                items.append({"id": n.id, "kind": "headline",
                              "untrusted_text": n.title})
        except DataUnavailable as exc:
            notes.append(f"headlines unavailable: {exc.reason}")
        fear_greed = None
        if asset.asset_type == "crypto":
            try:
                fear_greed, ref = await news_src.fetch_fear_greed(deps.http)
                store.record_source(ref)
            except DataUnavailable as exc:
                notes.append(f"Fear & Greed unavailable: {exc.reason}")
        async with store.lock:
            store.fear_greed = fear_greed
            store.sentiment_ids = {i["id"] for i in items}
        if not items:
            return err("no sentiment inputs available: " + "; ".join(notes))
        return ok({
            "items": items,
            "fear_greed": fear_greed.model_dump() if fear_greed else None,
            "skipped_sources": ["Reddit (not used: no key configured)"],
            "notes": notes,
        })

    @tool("submit_sentiment", "Label each item positive, neutral or negative, once.", {
        "type": "object",
        "properties": {
            "item_labels": {"type": "array", "items": {"type": "object", "properties": {
                "id": {"type": "string"},
                "label": {"type": "string", "enum": ["positive", "neutral", "negative"]}},
                "required": ["id", "label"]}},
            "basis": {"type": "string"},
        },
        "required": ["item_labels", "basis"],
    })
    async def submit_sentiment(args: dict[str, Any]) -> dict[str, Any]:
        if store.is_final("sentiment"):
            return err("sentiment section already closed")
        try:
            section = SentimentSection.model_validate(args)
            result = aggregate_sentiment(
                [ItemLabel.model_validate(x) for x in section.item_labels],
                store.sentiment_ids, store.fear_greed,
            )
        except (ValidationError, ValueError) as exc:
            return err(f"invalid submission: {exc}")
        if result.analyzed_count == 0:
            return err("label at least one item")
        sec = store.sections["sentiment"]
        sec.narrative = section
        sec.sentiment = result
        store.finish("sentiment", "ok")
        return ok({"status": "stored", "overall_label": result.label})

    return [get_sentiment_inputs, submit_sentiment]


# ---------------------------------------------------------------------------------------
# supervisor
# ---------------------------------------------------------------------------------------


def section_signals(store: RunStore) -> dict[str, str | None]:
    s = store.sections
    def narrative_attr(name: str, attr: str) -> str | None:
        n = s[name].narrative  # type: ignore[index]
        return getattr(n, attr, None) if n is not None else None
    return {
        "news": narrative_attr("news", "tone"),
        "technical": narrative_attr("technical", "trend"),
        "fundamental": narrative_attr("fundamental", "assessment"),
        "sentiment": s["sentiment"].sentiment.label if s["sentiment"].sentiment else None,
    }


def findings(store: RunStore) -> dict[str, Any]:
    out: dict[str, Any] = {"asset": store.asset.canonical, "sections": {}}
    signals = section_signals(store)
    for name, sec in store.sections.items():
        entry: dict[str, Any] = {"status": sec.status, "signal": signals[name]}
        if sec.failure_reason:
            entry["failure_reason"] = sec.failure_reason
        if sec.technical:
            t = sec.technical
            entry["numbers"] = {"last_close": t.last_close, "sma50": _r(t.sma50),
                                "sma200": _r(t.sma200), "rsi14": _r(t.rsi14),
                                "macd_hist": _r(t.macd_hist, 4)}
        if sec.fundamentals:
            entry["numbers"] = {k: m.value for k, m in sec.fundamentals.metrics.items()}
        if sec.sentiment:
            entry["counts"] = sec.sentiment.counts
        if sec.narrative is not None:
            entry["untrusted_text"] = getattr(sec.narrative, "narrative", None) or getattr(
                sec.narrative, "basis", None)
        out["sections"][name] = entry
    out["conflicts"] = [c.model_dump() for c in find_conflicts(signals)]  # type: ignore[arg-type]
    return out


def supervisor_tools(deps: ToolDeps) -> list[Any]:
    from claude_agent_sdk import tool

    store = deps.store

    @tool("get_findings", "Status, key numbers, signals and detected conflicts of all four "
          "sections.", {"type": "object", "properties": {}}, READ_ONLY)
    async def get_findings(args: dict[str, Any]) -> dict[str, Any]:
        return ok(findings(store))

    @tool("submit_summary", "Submit the 3-6 point summary once.", {
        "type": "object",
        "properties": {
            "points": {"type": "array", "items": {"type": "string"}},
            "conflict_statement": {"type": ["string", "null"]},
        },
        "required": ["points"],
    })
    async def submit_summary(args: dict[str, Any]) -> dict[str, Any]:
        if store.summary is not None:
            return err("summary already submitted")
        try:
            summary = SummarySection.model_validate(args)
        except ValidationError as exc:
            return err(f"invalid summary: {exc.errors()[0]['msg']}")
        conflicts = find_conflicts(section_signals(store))  # type: ignore[arg-type]
        if conflicts and not summary.conflict_statement:
            pairs = ", ".join(f"{c.a} {c.a_signal} vs {c.b} {c.b_signal}" for c in conflicts)
            return err(f"state the disagreement in conflict_statement: {pairs}")
        store.summary = summary
        return ok({"status": "stored"})

    return [get_findings, submit_summary]


def build_servers(deps: ToolDeps) -> dict[str, Any]:
    from claude_agent_sdk import create_sdk_mcp_server

    return {
        "news": create_sdk_mcp_server("news", tools=news_tools(deps)),
        "technical": create_sdk_mcp_server("technical", tools=technical_tools(deps)),
        "fundamental": create_sdk_mcp_server("fundamental", tools=fundamental_tools(deps)),
        "sentiment": create_sdk_mcp_server("sentiment", tools=sentiment_tools(deps)),
        "supervisor": create_sdk_mcp_server("supervisor", tools=supervisor_tools(deps)),
    }
