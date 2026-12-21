import pytest

from research_agent.analysis import indicators as ind
from research_agent.analysis.signals import aggregate_sentiment, find_conflicts
from research_agent.models import FearGreed, ItemLabel, PriceSeries, SourceRef


def test_sma_and_short_history():
    assert ind.sma([1, 2, 3, 4, 5], 5) == 3
    assert ind.sma([1, 2], 5) is None


def test_rsi_reference_value():
    # Wilder's worked example: the first RSI(14) is about 70.46.
    closes = [44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42, 45.84,
              46.08, 45.89, 46.03, 45.61, 46.28, 46.28]
    assert ind.rsi(closes, 14) == pytest.approx(70.46, abs=0.05)


def test_rsi_edges_without_division_by_zero():
    assert ind.rsi([float(i) for i in range(1, 40)]) == 100.0
    assert ind.rsi([5.0] * 20) == 50.0
    assert ind.rsi([1.0] * 10) is None


def test_macd_flat_and_trending():
    assert ind.macd([100.0] * 60) == (0.0, 0.0, 0.0)
    line, _, _ = ind.macd([float(i) for i in range(1, 80)])
    assert line > 0
    assert ind.macd([1.0] * 30) is None


def test_snapshot_marks_missing_sma200():
    from datetime import date, timedelta
    days = [date(2026, 1, 1) + timedelta(days=i) for i in range(100)]
    series = PriceSeries(dates=days, closes=[float(i) for i in range(100)], currency="IDR",
                         source=SourceRef(name="x", url="https://x"))
    snap = ind.build_snapshot(series)
    assert snap.sma200 is None and snap.sma50 is not None
    assert snap.bars == 100 and snap.period_end == days[-1]


def labels(*pairs):
    return [ItemLabel(id=i, label=lbl) for i, lbl in pairs]


@pytest.mark.parametrize("pos,neg,neu,expected", [
    (3, 0, 2, "positive"),   # +0.6
    (1, 0, 4, "neutral"),    # exactly +0.2 is not above the threshold
    (0, 1, 4, "neutral"),    # exactly -0.2
    (0, 3, 2, "negative"),
])
def test_sentiment_thresholds(pos, neg, neu, expected):
    items = ([(f"p{i}", "positive") for i in range(pos)] + [(f"n{i}", "negative")
             for i in range(neg)] + [(f"u{i}", "neutral") for i in range(neu)])
    result = aggregate_sentiment(labels(*items), {i for i, _ in items})
    assert result.label == expected
    assert result.analyzed_count == pos + neg + neu


@pytest.mark.parametrize("fg,expected", [(25, "negative"), (26, "neutral"),
                                         (74, "neutral"), (75, "positive")])
def test_fear_greed_shifts_one_level(fg, expected):
    result = aggregate_sentiment(labels(("a", "neutral")), {"a"},
                                 FearGreed(value=fg, classification="x"))
    assert result.label == expected


def test_sentiment_rejects_unknown_ids_and_counts_duplicates_once():
    with pytest.raises(ValueError, match="unknown"):
        aggregate_sentiment(labels(("zzz", "positive")), {"a"})
    result = aggregate_sentiment(labels(("a", "positive"), ("a", "negative")), {"a"})
    assert result.analyzed_count == 1


def test_conflicts_only_for_opposite_signals():
    conflicts = find_conflicts({"news": "mixed", "technical": "bullish",
                                "fundamental": "unclear", "sentiment": "negative"})
    assert [(c.a, c.b) for c in conflicts] == [("technical", "sentiment")]
    assert find_conflicts({"news": "positive", "technical": "bullish",
                           "fundamental": "strong", "sentiment": "positive"}) == []
    assert find_conflicts({"news": None, "technical": "bearish",
                           "fundamental": None, "sentiment": None}) == []
