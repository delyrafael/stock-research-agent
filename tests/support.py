"""Builders shared by the offline tests."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from research_agent.models import (
    SECTIONS,
    Fundamentals,
    FundamentalSection,
    Metric,
    NewsItem,
    NewsPick,
    NewsSection,
    ResolvedAsset,
    RunReport,
    SectionResult,
    SentimentResult,
    SentimentSection,
    TechnicalSection,
    TechnicalSnapshot,
)

NOW = datetime(2026, 12, 21, 8, 0, tzinfo=UTC)


def asset(kind: str = "idx") -> ResolvedAsset:
    canonical = {"idx": "BBCA.JK", "us": "AAPL", "crypto": "BTC"}[kind]
    return ResolvedAsset(input_symbol=canonical, canonical=canonical, asset_type=kind,
                         type_source="probe", display_name="PT Contoh Tbk",
                         coingecko_id="bitcoin" if kind == "crypto" else None)


def news_item(i: int, title: str = "Judul berita") -> NewsItem:
    return NewsItem(id=f"id{i}", title=f"{title} {i}", published_at=NOW - timedelta(days=1),
                    url=f"https://example.com/{i}", publisher="Kontan")


def full_report(lang: str = "id", **overrides) -> RunReport:
    sections = {s: SectionResult(name=s, status="ok") for s in SECTIONS}
    sections["news"].news_items = [news_item(i) for i in range(3)]
    sections["news"].narrative = NewsSection(
        picks=[NewsPick(id=f"id{i}") for i in range(3)], catalysts=["laba naik"],
        risks=["suku bunga"], narrative="Berita minggu ini beragam.", tone="mixed")
    sections["technical"].technical = TechnicalSnapshot(
        period_start=date(2025, 1, 1), period_end=date(2026, 12, 21), bars=480,
        last_close=5950.0, currency="IDR", sma50=5559.1, sma200=6120.4, rsi14=54.85,
        macd=52.1, macd_signal=78.2, macd_hist=-26.1)
    sections["technical"].narrative = TechnicalSection(trend="bullish",
                                                       narrative="Harga di atas SMA50.")
    sections["fundamental"].fundamentals = Fundamentals(kind="stock", currency="IDR", metrics={
        "pe": Metric(value=12.3), "eps": Metric(value=483.0, unit="IDR"),
        "market_cap": Metric(value=7.3e14, unit="IDR"),
        "revenue_growth": Metric(value=None, unit="%")})
    sections["fundamental"].narrative = FundamentalSection(assessment="moderate",
                                                           narrative="Valuasi wajar.")
    sections["sentiment"].sentiment = SentimentResult(
        label="negative", counts={"positive": 0, "neutral": 1, "negative": 2}, analyzed_count=3)
    sections["sentiment"].narrative = SentimentSection(item_labels=[], basis="Judul negatif.")
    report = RunReport(asset=asset(), lang=lang, generated_at=NOW, sections=sections)
    return report.model_copy(update=overrides)
