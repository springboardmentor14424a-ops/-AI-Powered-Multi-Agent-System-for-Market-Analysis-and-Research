"""Historical price trend analysis + the feature builder shared with the ML notebook."""
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel

from .indicators import add_moving_averages

ML_FEATURES = [
    "ret_5",
    "ret_20",
    "ret_60",
    "price_to_sma20",
    "price_to_sma50",
    "sma20_to_sma50",
    "sma20_slope_5",
    "ema12_to_ema26",
    "volatility_20",
    "volume_ratio_20",
]

MODEL_DIR = Path(__file__).resolve().parents[2] / "ml" / "models"
MODEL_FILE = MODEL_DIR / "trend_model.joblib"
METRICS_FILE = MODEL_DIR / "trend_metrics.json"

RETURN_WINDOWS = {"1M": 21, "3M": 63, "6M": 126, "1Y": 252}


# --------------------------------------------------------------------------
# Features for the ML model (also used by the notebook, so both match exactly)
# --------------------------------------------------------------------------
def build_ml_features(df: pd.DataFrame) -> pd.DataFrame:
    """df needs columns close and volume, sorted by date (oldest first).
    Every feature at row t uses only rows <= t."""
    close, volume = df["close"].astype(float), df["volume"].astype(float)
    ma = add_moving_averages(df[["close"]], sma_windows=(20, 50), ema_windows=(12, 26))
    daily = close.pct_change()
    vol_mean = volume.rolling(20, min_periods=20).mean()
    feats = pd.DataFrame(index=df.index)
    feats["ret_5"] = close.pct_change(5)
    feats["ret_20"] = close.pct_change(20)
    feats["ret_60"] = close.pct_change(60)
    feats["price_to_sma20"] = close / ma["sma_20"] - 1
    feats["price_to_sma50"] = close / ma["sma_50"] - 1
    feats["sma20_to_sma50"] = ma["sma_20"] / ma["sma_50"] - 1
    feats["sma20_slope_5"] = ma["sma_20"] / ma["sma_20"].shift(5) - 1
    feats["ema12_to_ema26"] = ma["ema_12"] / ma["ema_26"] - 1
    feats["volatility_20"] = daily.rolling(20, min_periods=20).std()
    feats["volume_ratio_20"] = (volume / vol_mean).where(vol_mean > 0)
    return feats.replace([np.inf, -np.inf], np.nan)


# --------------------------------------------------------------------------
# Output schema (structured output required by the project document)
# --------------------------------------------------------------------------
class PeriodReturn(BaseModel):
    window: str
    return_pct: float | None = None


class TrendCheck(BaseModel):
    name: str
    result: Literal["bullish", "bearish", "neutral", "unavailable"]
    detail: str


class CrossEvent(BaseModel):
    date: str
    kind: Literal["golden cross", "death cross"]
    detail: str


class MLTrend(BaseModel):
    available: bool
    prediction: str | None = None
    probability_up: float | None = None
    model_name: str | None = None
    test_accuracy: float | None = None
    baseline_accuracy: float | None = None
    horizon_days: int | None = None
    trained_on_rows: int | None = None
    comparison: list[dict] = []
    note: str | None = None


class TrendAnalysis(BaseModel):
    ticker: str
    symbol: str
    market: str
    source: str
    data_retrieved_at: datetime
    generated_at: datetime
    as_of: str
    last_close: float
    trading_days: int
    trend: Literal["Uptrend", "Downtrend", "Mixed"]
    score: int
    returns: list[PeriodReturn]
    checks: list[TrendCheck]
    trend_strength_r2: float | None = None
    trend_slope_pct_per_day: float | None = None
    latest_cross: CrossEvent | None = None
    summary: list[str]
    limitations: list[str]
    ml_signal: MLTrend


def _f(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) or math.isinf(x) else x


def _last(series: pd.Series):
    return _f(series.iloc[-1]) if len(series) else None


def _regression(close: pd.Series, n: int = 60):
    """Straight-line fit of log price over the last n days.
    Returns (slope as % per day, R-squared = how straight the trend is)."""
    y = np.log(close.iloc[-n:].astype(float).to_numpy())
    if len(y) < 20 or np.any(~np.isfinite(y)):
        return None, None
    x = np.arange(len(y))
    slope, intercept = np.polyfit(x, y, 1)
    fit = slope * x + intercept
    ss_res = float(np.sum((y - fit) ** 2))
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else 0.0
    return (math.exp(slope) - 1) * 100, max(0.0, min(1.0, r2))


def _latest_cross(df: pd.DataFrame):
    both = df[["sma_50", "sma_200"]].dropna()
    if len(both) < 2:
        return None
    above = (both["sma_50"] > both["sma_200"]).astype(int)
    change = above.diff().fillna(0)
    idx = change[change != 0]
    if idx.empty:
        return None
    date = idx.index[-1]
    if above.loc[date] == 1:
        return CrossEvent(date=str(date)[:10], kind="golden cross",
                          detail="The 50-day average moved above the 200-day average.")
    return CrossEvent(date=str(date)[:10], kind="death cross",
                      detail="The 50-day average moved below the 200-day average.")


_model_cache = {"mtime": None, "model": None}


def _load_model():
    if not MODEL_FILE.exists():
        return None
    mtime = MODEL_FILE.stat().st_mtime
    if _model_cache["mtime"] != mtime:
        try:
            import joblib

            _model_cache["model"] = joblib.load(MODEL_FILE)
        except Exception:
            _model_cache["model"] = None
        _model_cache["mtime"] = mtime
    return _model_cache["model"]


def _ml_signal(df: pd.DataFrame) -> MLTrend:
    import json

    model = _load_model()
    try:
        info = json.loads(METRICS_FILE.read_text(encoding="utf-8"))
    except Exception:
        info = None
    if model is None or not info:
        return MLTrend(available=False,
                       note="No trained model found. Run ml/technical_trend.ipynb to train and save one.")

    base = dict(
        available=True,
        model_name=info.get("best_model"),
        test_accuracy=info.get("best_test_accuracy"),
        baseline_accuracy=info.get("baseline_accuracy"),
        horizon_days=info.get("horizon_days"),
        trained_on_rows=info.get("n_rows"),
        comparison=info.get("results", []),
    )
    feats = build_ml_features(df).iloc[[-1]][ML_FEATURES]
    try:
        proba = float(model.predict_proba(feats)[0][1])
    except Exception as exc:
        return MLTrend(**base, note=f"The model could not score this stock: {exc}")
    h = info.get("horizon_days", 5)
    return MLTrend(
        **base,
        probability_up=round(proba, 3),
        prediction=f"Price more likely to be higher in {h} trading days" if proba >= 0.5
        else f"Price more likely to be lower in {h} trading days",
        note=("Statistical signal learned from historical prices. Short-term price direction is very hard "
              "to predict, so treat this as weak evidence, not a forecast."),
    )


# --------------------------------------------------------------------------
# Main entry point
# --------------------------------------------------------------------------
def analyze_trend(history: dict, ticker: str, symbol: str, market: str) -> tuple[TrendAnalysis, pd.DataFrame]:
    """history is the dict returned by services.market_data.fetch_history."""
    df = pd.DataFrame(history["prices"])
    if df.empty:
        raise ValueError("No price data to analyze")
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").set_index("date")
    df = add_moving_averages(df)

    close = df["close"]
    price = float(close.iloc[-1])
    n = len(df)

    # ---- trend checks -------------------------------------------------------
    checks, score = [], 0

    def check(name, result, detail):
        nonlocal score
        score += {"bullish": 1, "bearish": -1}.get(result, 0)
        checks.append(TrendCheck(name=name, result=result, detail=detail))

    s50, s200, s20 = _last(df["sma_50"]), _last(df["sma_200"]), _last(df["sma_20"])

    if s50 is None:
        check("Price vs 50-day SMA", "unavailable", "Fewer than 50 trading days of data.")
    else:
        check("Price vs 50-day SMA", "bullish" if price > s50 else "bearish",
              f"Close {price:.2f} is {'above' if price > s50 else 'below'} the 50-day SMA ({s50:.2f}).")
    if s200 is None:
        check("Price vs 200-day SMA", "unavailable", "Fewer than 200 trading days of data.")
    else:
        check("Price vs 200-day SMA", "bullish" if price > s200 else "bearish",
              f"Close {price:.2f} is {'above' if price > s200 else 'below'} the 200-day SMA ({s200:.2f}).")
    if s50 is None or s200 is None:
        check("50-day vs 200-day SMA", "unavailable", "Needs 200 trading days of data.")
    else:
        check("50-day vs 200-day SMA", "bullish" if s50 > s200 else "bearish",
              f"The 50-day SMA ({s50:.2f}) is {'above' if s50 > s200 else 'below'} the 200-day SMA ({s200:.2f}).")

    sma20_series = df["sma_20"].dropna()
    if len(sma20_series) > 10:
        slope10 = float(sma20_series.iloc[-1] / sma20_series.iloc[-11] - 1)
        check("20-day SMA direction", "bullish" if slope10 > 0 else "bearish",
              f"The 20-day SMA has {'risen' if slope10 > 0 else 'fallen'} {abs(slope10) * 100:.1f}% over the last 10 days.")
    else:
        check("20-day SMA direction", "unavailable", "Fewer than 30 trading days of data.")

    e12, e26 = _last(df["ema_12"]), _last(df["ema_26"])
    if e12 is None or e26 is None:
        check("12-day vs 26-day EMA", "unavailable", "Fewer than 26 trading days of data.")
    else:
        check("12-day vs 26-day EMA", "bullish" if e12 > e26 else "bearish",
              f"The 12-day EMA ({e12:.2f}) is {'above' if e12 > e26 else 'below'} the 26-day EMA ({e26:.2f}).")

    returns = []
    for label, days in RETURN_WINDOWS.items():
        if n > days:
            returns.append(PeriodReturn(window=label, return_pct=round((price / float(close.iloc[-1 - days]) - 1) * 100, 2)))
        else:
            returns.append(PeriodReturn(window=label, return_pct=None))
    r3m = next((r.return_pct for r in returns if r.window == "3M"), None)
    if r3m is None:
        check("3-month return", "unavailable", "Fewer than 64 trading days of data.")
    else:
        check("3-month return", "bullish" if r3m > 0 else "bearish", f"Price changed {r3m:+.1f}% over about 3 months.")

    slope_pct, r2 = _regression(close, 60)
    cross = _latest_cross(df)

    available = [c for c in checks if c.result != "unavailable"]
    if len(available) < 3:
        trend = "Mixed"
    elif score >= 3:
        trend = "Uptrend"
    elif score <= -3:
        trend = "Downtrend"
    else:
        trend = "Mixed"

    # ---- plain-language summary ------------------------------------------------
    summary = [f"Overall: {trend} (score {score:+d} from {len(available)} checks)."]
    bull = [c.name for c in checks if c.result == "bullish"]
    bear = [c.name for c in checks if c.result == "bearish"]
    if bull:
        summary.append("Bullish signals: " + "; ".join(bull) + ".")
    if bear:
        summary.append("Bearish signals: " + "; ".join(bear) + ".")
    if slope_pct is not None and r2 is not None:
        strength = "a fairly steady" if r2 >= 0.6 else ("a loose" if r2 >= 0.3 else "no clear")
        direction = "upward" if slope_pct > 0 else "downward"
        summary.append(
            f"Over the last 60 trading days the price shows {strength} {direction} drift "
            f"({slope_pct:+.2f}% per day, R-squared {r2:.2f})."
        )
    if cross:
        summary.append(f"Latest crossover in the data: {cross.kind} on {cross.date}.")
    if n < 200:
        summary.append(f"Only {n} trading days were available, so the 200-day average could not be used.")

    ml = _ml_signal(df)
    if ml.available and ml.probability_up is not None:
        summary.append(f"Model signal: {ml.prediction} (estimated probability {ml.probability_up * 100:.0f}%).")

    limitations = [
        "Technical indicators describe historical price behaviour and are not guaranteed predictions.",
        "Moving averages lag the price, so they confirm trends late and give false signals in sideways markets.",
        "Prices come from Yahoo Finance and are not adjusted for dividends.",
        "The trend label is a simple rule-based score, not a trading recommendation.",
    ]

    result = TrendAnalysis(
        ticker=ticker, symbol=symbol, market=market,
        source=history.get("source", "Yahoo Finance (via yfinance)"),
        data_retrieved_at=history.get("retrieved_at", datetime.now(timezone.utc)),
        generated_at=datetime.now(timezone.utc),
        as_of=str(df.index[-1])[:10],
        last_close=round(price, 2),
        trading_days=n,
        trend=trend, score=score,
        returns=returns, checks=checks,
        trend_strength_r2=None if r2 is None else round(r2, 3),
        trend_slope_pct_per_day=None if slope_pct is None else round(slope_pct, 3),
        latest_cross=cross, summary=summary, limitations=limitations, ml_signal=ml,
    )
    return result, df
