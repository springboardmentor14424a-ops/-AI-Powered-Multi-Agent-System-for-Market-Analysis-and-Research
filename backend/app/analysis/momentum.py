"""RSI and MACD interpretation (Module 4, subtasks 4 and 5)."""
import math
from typing import Literal

import pandas as pd
from pydantic import BaseModel

from .indicators import add_momentum

OVERBOUGHT = 70.0
OVERSOLD = 30.0


class RSIReading(BaseModel):
    value: float | None = None
    zone: Literal["overbought", "oversold", "neutral", "unavailable"]
    change_5d: float | None = None
    detail: str


class MACDCross(BaseModel):
    date: str
    kind: Literal["bullish crossover", "bearish crossover"]
    days_ago: int


class MACDReading(BaseModel):
    macd: float | None = None
    signal: float | None = None
    histogram: float | None = None
    state: Literal["bullish", "bearish", "unavailable"]
    above_zero: bool | None = None
    histogram_trend: Literal["strengthening", "weakening", "flat", "unavailable"] = "unavailable"
    latest_cross: MACDCross | None = None
    detail: str


class MomentumAnalysis(BaseModel):
    rsi: RSIReading
    macd: MACDReading
    summary: list[str]
    limitations: list[str]


def _f(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) or math.isinf(x) else x


def _rsi_reading(df: pd.DataFrame) -> RSIReading:
    s = df["rsi_14"].dropna()
    if s.empty:
        return RSIReading(zone="unavailable", detail="Fewer than 15 trading days of data.")
    v = float(s.iloc[-1])
    zone = "overbought" if v >= OVERBOUGHT else "oversold" if v <= OVERSOLD else "neutral"
    change = float(s.iloc[-1] - s.iloc[-6]) if len(s) > 5 else None
    meaning = {
        "overbought": "above 70: the price rose strongly and may be stretched, a pullback is possible.",
        "oversold": "below 30: the price fell strongly and may be stretched, a bounce is possible.",
        "neutral": "between 30 and 70: no extreme buying or selling pressure.",
    }[zone]
    return RSIReading(value=round(v, 2), zone=zone,
                      change_5d=None if change is None else round(change, 2),
                      detail=f"14-day RSI is {v:.1f}, {meaning}")


def _macd_reading(df: pd.DataFrame) -> MACDReading:
    both = df[["macd", "macd_signal", "macd_hist"]].dropna()
    if both.empty:
        return MACDReading(state="unavailable", detail="Fewer than 34 trading days of data.")
    last = both.iloc[-1]
    line, sig, hist = float(last["macd"]), float(last["macd_signal"]), float(last["macd_hist"])
    state = "bullish" if line > sig else "bearish"

    if len(both) > 3:
        prev = float(both["macd_hist"].iloc[-4])
        # simple, readable rule: is the histogram moving further from zero?
        trend = "flat" if abs(hist - prev) < 1e-12 else ("strengthening" if abs(hist) > abs(prev) else "weakening")
    else:
        trend = "unavailable"

    sign = (both["macd_hist"] > 0).astype(int)
    change = sign.diff().fillna(0)
    flips = change[change != 0]
    cross = None
    if not flips.empty:
        d = flips.index[-1]
        cross = MACDCross(
            date=str(d)[:10],
            kind="bullish crossover" if sign.loc[d] == 1 else "bearish crossover",
            days_ago=int(len(both) - 1 - both.index.get_loc(d)),
        )

    where = "above" if line > 0 else "below"
    detail = (f"MACD line ({line:.3f}) is {'above' if state == 'bullish' else 'below'} its signal line "
              f"({sig:.3f}); the MACD line is {where} zero.")
    return MACDReading(macd=round(line, 4), signal=round(sig, 4), histogram=round(hist, 4), state=state,
                       above_zero=line > 0, histogram_trend=trend, latest_cross=cross, detail=detail)


def analyze_momentum(df: pd.DataFrame) -> tuple[MomentumAnalysis, pd.DataFrame]:
    """df needs a 'close' column, sorted oldest first. Returns the analysis and df with indicator columns."""
    if df.empty:
        raise ValueError("No price data to analyze")
    df = add_momentum(df)
    r, m = _rsi_reading(df), _macd_reading(df)

    summary = [r.detail, m.detail]
    if m.state != "unavailable":
        summary.append(f"The MACD histogram is {m.histogram_trend}, so momentum is "
                       f"{'building' if m.histogram_trend == 'strengthening' else 'fading' if m.histogram_trend == 'weakening' else 'steady'}.")
    if m.latest_cross:
        c = m.latest_cross
        summary.append(f"Latest MACD signal-line cross: {c.kind} on {c.date} ({c.days_ago} trading days ago).")

    limitations = [
        "RSI and MACD describe past momentum and are not guaranteed predictions.",
        "In a strong trend, RSI can stay overbought or oversold for a long time, so extreme values are not automatic reversal signals.",
        "MACD is built from moving averages, so it lags the price and gives false signals in sideways markets.",
    ]
    return MomentumAnalysis(rsi=r, macd=m, summary=summary, limitations=limitations), df
