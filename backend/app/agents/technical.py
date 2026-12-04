"""Technical agent: trend, momentum, volatility, and predefined condition rules on daily closes.
Every rule adds or subtracts a fixed amount, so the score is easy to explain."""
from __future__ import annotations

import pandas as pd

from ..analysis.technical import MIN_REQUIRED_DAYS, analyze_technical, compute_rsi
from ..data.prices import PriceData
from .base import AgentResult, clip, stance, unavailable

NAME = "Technical"


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    return compute_rsi(close, period=n)


def analyze(
    prices: PriceData,
    days: int,
    market: str = "",
    ticker: str = "",
    period_label: str | None = None,
) -> AgentResult:
    if len(prices.frame["close"]) < MIN_REQUIRED_DAYS:
        return unavailable(
            NAME,
            f"Only {len(prices.frame['close'])} days of prices; at least {MIN_REQUIRED_DAYS} are needed.",
        )

    ta = analyze_technical(
        prices,
        days,
        market=market,
        ticker=ticker or prices.symbol,
        period_label=period_label,
    )
    score = clip(ta.score)
    metrics = {
        **ta.indicators,
        "period_return": ta.trend_metrics["period_return"],
        "range_position": ta.trend_metrics["range_position"],
        "historical_volatility": ta.volatility["period_annual_volatility"],
        "rolling_volatility_20d": ta.volatility["rolling_20d_volatility"],
        "trend_signal": ta.trend_signal,
        "analysis": ta.to_dict(),
    }

    return AgentResult(
        NAME,
        score,
        stance(score),
        ta.summary_points,
        [f"{prices.source}, {prices.symbol}"],
        ta.warnings,
        metrics,
    )
