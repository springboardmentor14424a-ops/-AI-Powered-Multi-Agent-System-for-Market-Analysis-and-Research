"""
app/ml/features.py
Shared feature engineering. Used by BOTH training and the live API,
so the model always sees identically-computed features.
Only needs columns: date, open, high, low, close, volume (lowercase).
"""
import numpy as np
import pandas as pd

HORIZON = 7  # predict day+1 ... day+7 (trading days)

FEATURE_COLS = [
    "ret_1", "ret_2", "ret_3", "ret_5", "ret_10", "ret_20",
    "ma_ratio_5", "ma_ratio_10", "ma_ratio_20", "ma_ratio_50",
    "vol_5", "vol_10", "vol_20",
    "rsi_14", "macd", "hl_range", "oc_change", "vol_ratio",
]


def _rsi(close: pd.Series, n: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(n).mean()
    loss = (-delta.clip(upper=0)).rolling(n).mean()
    rs = gain / loss.replace(0, np.nan)
    return 100 - 100 / (1 + rs)


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """df = ONE ticker's OHLCV. Returns date, close + FEATURE_COLS (scale-free)."""
    df = df.sort_values("date").reset_index(drop=True)
    c = df["close"].astype(float)
    ret1 = c.pct_change()

    out = pd.DataFrame({"date": df["date"], "close": c})

    for n in (1, 2, 3, 5, 10, 20):
        out[f"ret_{n}"] = c.pct_change(n)
    for n in (5, 10, 20, 50):
        out[f"ma_ratio_{n}"] = c / c.rolling(n).mean() - 1
    for n in (5, 10, 20):
        out[f"vol_{n}"] = ret1.rolling(n).std()

    out["rsi_14"] = _rsi(c) / 100
    ema12 = c.ewm(span=12, adjust=False).mean()
    ema26 = c.ewm(span=26, adjust=False).mean()
    out["macd"] = ema12 / ema26 - 1
    out["hl_range"] = (df["high"] - df["low"]) / c
    out["oc_change"] = (c - df["open"]) / df["open"]
    out["vol_ratio"] = df["volume"] / df["volume"].rolling(20).mean()

    return out.replace([np.inf, -np.inf], np.nan)