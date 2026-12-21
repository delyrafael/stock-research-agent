"""SMA, Wilder RSI and MACD from daily closes. Pure functions: the model never computes them."""

from __future__ import annotations

from collections.abc import Sequence

from research_agent.models import PriceSeries, TechnicalSnapshot


def sma(values: Sequence[float], period: int) -> float | None:
    if period <= 0 or len(values) < period:
        return None
    return sum(values[-period:]) / period


def ema_series(values: Sequence[float], period: int) -> list[float]:
    """EMA seeded with the SMA of the first ``period`` values (one value per bar from
    index ``period - 1``)."""
    if period <= 0 or len(values) < period:
        return []
    k = 2 / (period + 1)
    out = [sum(values[:period]) / period]
    for v in values[period:]:
        out.append(v * k + out[-1] * (1 - k))
    return out


def rsi(values: Sequence[float], period: int = 14) -> float | None:
    """Wilder's RSI; needs ``period + 1`` closes."""
    if len(values) <= period:
        return None
    changes = [b - a for a, b in zip(values[:-1], values[1:], strict=True)]
    gains = [max(c, 0.0) for c in changes]
    losses = [max(-c, 0.0) for c in changes]
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for g, loss in zip(gains[period:], losses[period:], strict=True):
        avg_gain = (avg_gain * (period - 1) + g) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0
    return 100 - 100 / (1 + avg_gain / avg_loss)


def macd(
    values: Sequence[float], fast: int = 12, slow: int = 26, signal: int = 9
) -> tuple[float, float, float] | None:
    """(MACD, signal, histogram) for the latest bar; needs ``slow + signal - 1`` closes."""
    if len(values) < slow + signal - 1:
        return None
    fast_ema = ema_series(values, fast)[slow - fast :]
    line = [f - s for f, s in zip(fast_ema, ema_series(values, slow), strict=True)]
    sig = ema_series(line, signal)
    return line[-1], sig[-1], line[-1] - sig[-1]


def build_snapshot(series: PriceSeries) -> TechnicalSnapshot:
    closes = series.closes
    m = macd(closes)
    return TechnicalSnapshot(
        period_start=series.dates[0],
        period_end=series.dates[-1],
        bars=len(closes),
        last_close=closes[-1],
        currency=series.currency,
        sma50=sma(closes, 50),
        sma200=sma(closes, 200),
        rsi14=rsi(closes, 14),
        macd=m[0] if m else None,
        macd_signal=m[1] if m else None,
        macd_hist=m[2] if m else None,
    )
