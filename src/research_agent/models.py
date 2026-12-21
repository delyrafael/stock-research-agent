"""Data passed between data sources, agent tools, the run store and the renderer."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

AssetType = Literal["idx", "us", "crypto"]
Lang = Literal["id", "en"]
SectionName = Literal["news", "technical", "fundamental", "sentiment"]
SECTIONS: tuple[SectionName, ...] = ("news", "technical", "fundamental", "sentiment")
Label = Literal["positive", "neutral", "negative"]


def utcnow() -> datetime:
    return datetime.now(UTC)


class ResolvedAsset(BaseModel):
    input_symbol: str
    canonical: str  # BBCA.JK, AAPL, BTC
    asset_type: AssetType
    type_source: Literal["flag", "suffix", "probe"]
    display_name: str
    coingecko_id: str | None = None
    ambiguity_note: str | None = None


class SourceRef(BaseModel):
    name: str
    url: str
    fetched_at: datetime = Field(default_factory=utcnow)
    used: bool = True
    note: str | None = None


class PriceSeries(BaseModel):
    dates: list[date]
    closes: list[float]
    currency: str
    source: SourceRef


class TechnicalSnapshot(BaseModel):
    period_start: date
    period_end: date
    bars: int
    last_close: float
    currency: str
    sma50: float | None
    sma200: float | None
    rsi14: float | None
    macd: float | None
    macd_signal: float | None
    macd_hist: float | None


class Metric(BaseModel):
    value: float | None
    unit: str | None = None


class Fundamentals(BaseModel):
    """Stock: pe, eps, market_cap, revenue_growth. Crypto: market_cap,
    circulating_supply, volume_24h, rank."""

    kind: Literal["stock", "crypto"]
    currency: str
    metrics: dict[str, Metric]


class NewsItem(BaseModel):
    id: str
    title: str
    published_at: datetime
    url: str
    publisher: str


class FearGreed(BaseModel):
    value: int
    classification: str


# --- what the specialists submit -------------------------------------------------------


class NewsPick(BaseModel):
    id: str
    relevance: str = ""


class NewsSection(BaseModel):
    picks: list[NewsPick]
    catalysts: list[str] = []
    risks: list[str] = []
    narrative: str
    tone: Literal["positive", "neutral", "negative", "mixed"]


class TechnicalSection(BaseModel):
    trend: Literal["bullish", "bearish", "sideways"]
    narrative: str


class FundamentalSection(BaseModel):
    assessment: Literal["strong", "moderate", "weak", "unclear"]
    narrative: str


class ItemLabel(BaseModel):
    id: str
    label: Label


class SentimentSection(BaseModel):
    item_labels: list[ItemLabel]
    basis: str


class SentimentResult(BaseModel):
    label: Label
    counts: dict[str, int]
    analyzed_count: int
    fear_greed: FearGreed | None = None


class SummarySection(BaseModel):
    points: list[str]
    conflict_statement: str | None = None

    @field_validator("points")
    @classmethod
    def _points(cls, v: list[str]) -> list[str]:
        if not 3 <= len(v) <= 6:
            raise ValueError("summary needs 3 to 6 points")
        if any(len(p) > 300 for p in v):
            raise ValueError("each point must be at most 300 characters")
        return v


# --- run results -----------------------------------------------------------------------


class SectionResult(BaseModel):
    name: SectionName
    status: Literal["pending", "ok", "partial", "failed"] = "pending"
    started_at: datetime | None = None
    finished_at: datetime | None = None
    failure_reason: str | None = None
    # data computed by code
    news_items: list[NewsItem] = []
    technical: TechnicalSnapshot | None = None
    fundamentals: Fundamentals | None = None
    sentiment: SentimentResult | None = None
    # narrative written by the model
    narrative: NewsSection | TechnicalSection | FundamentalSection | SentimentSection | None = None

    @property
    def duration_s(self) -> float | None:
        if self.started_at and self.finished_at:
            return (self.finished_at - self.started_at).total_seconds()
        return None


class Conflict(BaseModel):
    a: SectionName
    b: SectionName
    a_signal: str
    b_signal: str


class ModelTokens(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0


class UsageReport(BaseModel):
    per_model: dict[str, ModelTokens] = {}
    cost_usd: float | None = None
    cost_basis: Literal["openrouter", "estimate", "unknown"] = "unknown"

    @property
    def total_tokens(self) -> int:
        return sum(
            t.input_tokens + t.output_tokens + t.cache_read_tokens + t.cache_write_tokens
            for t in self.per_model.values()
        )


class Redaction(BaseModel):
    field_path: str
    pattern_id: str


class RunReport(BaseModel):
    asset: ResolvedAsset
    lang: Lang
    generated_at: datetime
    sections: dict[SectionName, SectionResult]
    summary: SummarySection | None = None
    summary_is_automatic: bool = False
    conflicts: list[Conflict] = []
    sources: list[SourceRef] = []
    redactions: list[Redaction] = []
    usage: UsageReport = UsageReport()
    models: dict[str, str] = {}

    @property
    def is_partial(self) -> bool:
        return self.summary_is_automatic or any(
            s.status == "failed" for s in self.sections.values()
        )
