"""Volatility reading and predefined technical conditions (Module 4, subtasks 6 and 8)."""
import math

import pandas as pd
from pydantic import BaseModel

from .indicators import historical_volatility, add_moving_averages, add_momentum


class VolatilityReading(BaseModel):
    window: int
    annualized_pct: float | None = None
    percentile_1y: float | None = None  # where today's value ranks within the last year (0-100)
    level: str  # low / normal / high / unavailable
    daily_move_pct: float | None = None  # typical one-day move implied by the annual figure
    detail: str


class Condition(BaseModel):
    id: str
    name: str
    category: str
    triggered: bool | None  # None = could not be evaluated (not enough data)
    detail: str


class SignalReport(BaseModel):
    volatility: VolatilityReading
    conditions: list[Condition]
    triggered_count: int
    limitations: list[str]


def _f(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) or math.isinf(x) else x


def volatility_reading(df: pd.DataFrame, window: int = 20) -> VolatilityReading:
    vol = historical_volatility(df["close"], window).dropna()
    if vol.empty:
        return VolatilityReading(window=window, level="unavailable",
                                 detail=f"Fewer than {window + 1} trading days of data.")
    now = float(vol.iloc[-1])
    last_year = vol.iloc[-252:]
    pct = float((last_year <= now).mean() * 100) if len(last_year) >= 60 else None
    if pct is None:
        level = "normal"
    else:
        level = "high" if pct >= 80 else "low" if pct <= 20 else "normal"
    daily = now / (252 ** 0.5)
    where = "" if pct is None else f" That is higher than {pct:.0f}% of the readings in the past year."
    return VolatilityReading(
        window=window, annualized_pct=round(now, 2),
        percentile_1y=None if pct is None else round(pct, 1), level=level,
        daily_move_pct=round(daily, 2),
        detail=(f"{window}-day historical volatility is {now:.1f}% a year (about {daily:.1f}% typical daily "
                f"movement), which is {level} for this stock.{where}"),
    )


def _cond(id_, name, category, triggered, detail):
    return Condition(id=id_, name=name, category=category, triggered=triggered, detail=detail)


def evaluate_conditions(df: pd.DataFrame, vol: VolatilityReading) -> list[Condition]:
    """df: columns close, volume (and sma_*, ema_*, rsi_14, macd* if already added), oldest first."""
    d = df.copy()
    if "sma_200" not in d.columns:
        d = add_moving_averages(d)
    if "rsi_14" not in d.columns:
        d = add_momentum(d)

    close = d["close"].astype(float)
    price = float(close.iloc[-1])
    out: list[Condition] = []

    # ---- trend conditions ----------------------------------------------------------
    s200, s50 = _f(d["sma_200"].iloc[-1]), _f(d["sma_50"].iloc[-1])
    if s200 is None:
        out.append(_cond("price_above_sma200", "Price above 200-day SMA", "Trend", None, "Needs 200 trading days."))
    else:
        out.append(_cond("price_above_sma200", "Price above 200-day SMA", "Trend", price > s200,
                         f"Close {price:.2f} vs 200-day SMA {s200:.2f}."))
    if s50 is None:
        out.append(_cond("price_above_sma50", "Price above 50-day SMA", "Trend", None, "Needs 50 trading days."))
    else:
        out.append(_cond("price_above_sma50", "Price above 50-day SMA", "Trend", price > s50,
                         f"Close {price:.2f} vs 50-day SMA {s50:.2f}."))

    both = d[["sma_50", "sma_200"]].dropna()
    for kind, want in (("golden_cross", 1), ("death_cross", 0)):
        name = "Golden cross in the last 20 days" if kind == "golden_cross" else "Death cross in the last 20 days"
        if len(both) < 2:
            out.append(_cond(kind, name, "Trend", None, "Needs 200 trading days."))
            continue
        above = (both["sma_50"] > both["sma_200"]).astype(int)
        recent = above.iloc[-21:]
        hit = bool(((recent.diff() == (1 if want else -1))).any())
        out.append(_cond(kind, name, "Trend", hit,
                         "The 50-day SMA crossed " + ("above" if want else "below") + " the 200-day SMA recently."
                         if hit else "No such crossover in the last 20 trading days."))

    # ---- momentum conditions -------------------------------------------------------
    rsi_now = _f(d["rsi_14"].iloc[-1])
    if rsi_now is None:
        for cid, nm in (("rsi_overbought", "RSI overbought (above 70)"), ("rsi_oversold", "RSI oversold (below 30)")):
            out.append(_cond(cid, nm, "Momentum", None, "Needs 15 trading days."))
    else:
        out.append(_cond("rsi_overbought", "RSI overbought (above 70)", "Momentum", rsi_now >= 70, f"RSI is {rsi_now:.1f}."))
        out.append(_cond("rsi_oversold", "RSI oversold (below 30)", "Momentum", rsi_now <= 30, f"RSI is {rsi_now:.1f}."))

    hist = d["macd_hist"].dropna()
    for cid, nm, want in (("macd_bull_cross", "MACD bullish crossover in the last 5 days", 1),
                          ("macd_bear_cross", "MACD bearish crossover in the last 5 days", 0)):
        if len(hist) < 7:
            out.append(_cond(cid, nm, "Momentum", None, "Needs about 40 trading days."))
            continue
        sign = (hist > 0).astype(int).iloc[-6:]
        hit = bool((sign.diff() == (1 if want else -1)).any())
        out.append(_cond(cid, nm, "Momentum", hit,
                         "MACD line crossed " + ("above" if want else "below") + " its signal line recently."
                         if hit else "No signal-line crossover in the last 5 trading days."))

    # ---- price / volume conditions -------------------------------------------------
    if len(close) >= 252:
        hi, lo = float(close.iloc[-252:].max()), float(close.iloc[-252:].min())
        out.append(_cond("near_52w_high", "Near 52-week high (within 2%)", "Price", price >= hi * 0.98,
                         f"Close {price:.2f}, 52-week high {hi:.2f}."))
        out.append(_cond("near_52w_low", "Near 52-week low (within 2%)", "Price", price <= lo * 1.02,
                         f"Close {price:.2f}, 52-week low {lo:.2f}."))
    else:
        for cid, nm in (("near_52w_high", "Near 52-week high (within 2%)"), ("near_52w_low", "Near 52-week low (within 2%)")):
            out.append(_cond(cid, nm, "Price", None, "Needs 252 trading days."))

    if "volume" in d.columns and len(d) >= 21:
        avg = float(d["volume"].astype(float).iloc[-21:-1].mean())
        vol_now = float(d["volume"].iloc[-1])
        if avg > 0:
            out.append(_cond("volume_spike", "Volume spike (over 2x the 20-day average)", "Volume", vol_now > 2 * avg,
                             f"Latest volume is {vol_now / avg:.1f}x the average of the previous 20 days."))
        else:
            out.append(_cond("volume_spike", "Volume spike (over 2x the 20-day average)", "Volume", None, "No volume data."))
    else:
        out.append(_cond("volume_spike", "Volume spike (over 2x the 20-day average)", "Volume", None, "Needs 21 trading days."))

    # ---- volatility condition ------------------------------------------------------
    if vol.percentile_1y is None:
        out.append(_cond("high_volatility", "Unusually high volatility", "Volatility", None,
                         "Needs about 80 trading days of volatility history."))
    else:
        out.append(_cond("high_volatility", "Unusually high volatility", "Volatility", vol.level == "high",
                         f"20-day volatility is above {vol.percentile_1y:.0f}% of the past year's readings."))
    return out


def analyze_signals(df: pd.DataFrame) -> tuple[SignalReport, pd.DataFrame]:
    """df: columns close, volume, oldest first. Returns the report and df with a vol_20 column."""
    if df.empty:
        raise ValueError("No price data to analyze")
    out = df.copy()
    out["vol_20"] = historical_volatility(out["close"], 20)
    vol = volatility_reading(out, 20)
    conditions = evaluate_conditions(out, vol)
    report = SignalReport(
        volatility=vol, conditions=conditions,
        triggered_count=sum(1 for c in conditions if c.triggered),
        limitations=[
            "These are fixed, predefined rules applied to past prices. A triggered condition is an observation, not a buy or sell signal.",
            "Historical volatility measures how much the price moved in the past, not how much it will move.",
            "Thresholds such as RSI 70/30 and 2x volume are common conventions, not guarantees.",
        ],
    )
    return report, out
