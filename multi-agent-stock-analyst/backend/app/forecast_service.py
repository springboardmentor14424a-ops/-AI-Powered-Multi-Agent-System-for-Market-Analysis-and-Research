"""
app/ml/forecast_service.py
Loads the saved models and produces history + 7-day forecast for one ticker.
"""
import json
from functools import lru_cache
from pathlib import Path

import pandas as pd
import xgboost as xgb
import yfinance as yf

from app.features import build_features

MODEL_DIR = Path(__file__).parent / "models"


@lru_cache(maxsize=1)
def load_models():
    """Loaded once, then reused for every request."""
    meta = json.loads((MODEL_DIR / "meta.json").read_text())
    models = {}
    for h in range(1, meta["horizon"] + 1):
        m = xgb.XGBRegressor()
        m.load_model(str(MODEL_DIR / f"xgb_h{h}.json"))
        models[h] = m
    return models, meta["feature_cols"]


def to_yahoo_symbol(ticker: str) -> str:
    ticker = ticker.strip().upper()
    return ticker if "." in ticker else f"{ticker}.NS"   # NSE by default


def fetch_history(ticker: str, period: str = "1y") -> pd.DataFrame:
    raw = yf.download(to_yahoo_symbol(ticker), period=period,
                      auto_adjust=False, progress=False)
    if raw is None or raw.empty:
        raise ValueError(f"No Yahoo Finance data for '{ticker}'")
    if isinstance(raw.columns, pd.MultiIndex):           # newer yfinance versions
        raw.columns = raw.columns.get_level_values(0)
    df = raw.reset_index()
    df.columns = [str(c).strip().lower() for c in df.columns]
    df["date"] = pd.to_datetime(df["date"]).dt.tz_localize(None)
    return df[["date", "open", "high", "low", "close", "volume"]].dropna()


def predict_from_history(df: pd.DataFrame, history_days: int = 60) -> dict:
    """df = OHLCV for one stock. Kept separate from fetching so it is testable offline."""
    models, feature_cols = load_models()

    feats = build_features(df)
    ready = feats.dropna(subset=feature_cols)
    if ready.empty:
        raise ValueError("Not enough history to compute features (need ~60 trading days)")
    latest = ready.iloc[[-1]]

    last_close = float(df["close"].iloc[-1])
    last_date = pd.Timestamp(df["date"].iloc[-1])
    future_dates = pd.bdate_range(last_date + pd.Timedelta(days=1), periods=len(models))

    forecast = []
    for h, d in zip(sorted(models), future_dates):
        ret = float(models[h].predict(latest[feature_cols])[0])
        forecast.append({
            "date": d.strftime("%Y-%m-%d"),
            "close": round(last_close * (1 + ret), 2),
            "predicted_return_pct": round(ret * 100, 2),
        })

    tail = df.tail(history_days)
    return {
        "last_close": round(last_close, 2),
        "history": [{"date": r.date.strftime("%Y-%m-%d"), "close": round(float(r.close), 2)}
                    for r in tail.itertuples()],
        "forecast": forecast,
    }


def forecast_ticker(ticker: str, history_days: int = 60) -> dict:
    return predict_from_history(fetch_history(ticker), history_days)