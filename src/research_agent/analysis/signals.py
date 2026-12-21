"""Sentiment aggregation (AC-07) and cross-section conflict detection (AC-09).

The model labels individual headlines; the overall label and every conflict are computed
here so they are reproducible.
"""

from __future__ import annotations

from itertools import combinations

from research_agent.models import (
    SECTIONS,
    Conflict,
    FearGreed,
    ItemLabel,
    Label,
    SectionName,
    SentimentResult,
)

THRESHOLD = 0.2
_ORDER: list[Label] = ["negative", "neutral", "positive"]


def aggregate_sentiment(
    labels: list[ItemLabel], known_ids: set[str], fear_greed: FearGreed | None = None
) -> SentimentResult:
    unknown = [lbl.id for lbl in labels if lbl.id not in known_ids]
    if unknown:
        raise ValueError(f"unknown item ids: {', '.join(unknown[:5])}")
    counts = {"positive": 0, "neutral": 0, "negative": 0}
    seen: set[str] = set()
    for lbl in labels:
        if lbl.id in seen:
            continue
        seen.add(lbl.id)
        counts[lbl.label] += 1
    n = len(seen)
    score = (counts["positive"] - counts["negative"]) / n if n else 0.0
    label: Label = (
        "positive" if score > THRESHOLD else "negative" if score < -THRESHOLD else "neutral"
    )
    if fear_greed is not None:
        idx = _ORDER.index(label)
        if fear_greed.value <= 25:
            idx = max(0, idx - 1)
        elif fear_greed.value >= 75:
            idx = min(2, idx + 1)
        label = _ORDER[idx]
    return SentimentResult(label=label, counts=counts, analyzed_count=n, fear_greed=fear_greed)


_SIGNAL: dict[str, int] = {
    "bullish": 1, "bearish": -1, "sideways": 0,
    "positive": 1, "negative": -1, "neutral": 0, "mixed": 0,
    "strong": 1, "weak": -1, "moderate": 0, "unclear": 0,
}


def find_conflicts(signals: dict[SectionName, str | None]) -> list[Conflict]:
    """Every pair of sections pointing in opposite directions (+1 vs -1)."""
    out = []
    present = [s for s in SECTIONS if signals.get(s) is not None]
    for a, b in combinations(present, 2):
        sa, sb = signals[a], signals[b]
        if sa is not None and sb is not None and _SIGNAL.get(sa, 0) * _SIGNAL.get(sb, 0) == -1:
            out.append(Conflict(a=a, b=b, a_signal=sa, b_signal=sb))
    return out
