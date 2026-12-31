"""Price forecast for 1 week to 1 month ahead (Module 4 extension).

The model predicts the price change over the next h trading days, measured in units of the
stock's own recent volatility (so one model can learn from calm and wild stocks alike).
The forecast is shown as a centre line plus an uncertainty band, always together with the
model's measured error on data it never saw during training.
"""
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel

from .trend import ML_FEATURES, build_ml_features

HORIZONS = {"1W": 5, "2W": 10, "3W": 15, "1M": 21}

MODEL_DIR = Path(__file__).resolve().parents[2] / "ml" / "models"
MODEL_FILE = MODEL_DIR / "forecast_model.joblib"
METRICS_FILE = MODEL_DIR / "forecast_metrics.json"

DISCLAIMER = (
    "This is only a prediction based on past price patterns and on how the model performed on "
    "older data. It can be wrong, so do not use it as the only reason to buy or sell."
)


class ForecastPoint(BaseModel):
    date: str
    price: float
    low: float
    high: float


class ForecastAlert(BaseModel):
    level: Literal["growth", "decline", "flat"]
    title: str
    message: str
    disclaimer: str


class ModelQuality(BaseModel):
    model_name: str
    horizon_days: int
    test_mae_pct: float          # typical error of the model on unseen data (percent of price)
    naive_mae_pct: float         # typical error of simply guessing "no change"
    beats_naive: bool
    direction_accuracy: float
    direction_baseline: float
    band_coverage: float         # share of unseen outcomes that fell inside the band
    trained_on_rows: int
    comparison: list[dict] = []


class ForecastResult(BaseModel):
    available: bool
    horizon: str
    horizon_days: int
    last_close: float | None = None
    as_of: str | None = None
    predicted_price: float | None = None
    predicted_change_pct: float | None = None
    low_price: float | None = None
    high_price: float | None = None
    low_change_pct: float | None = None
    high_change_pct: float | None = None
    path: list[ForecastPoint] = []
    alert: ForecastAlert | None = None
    quality: ModelQuality | None = None
    generated_at: datetime
    note: str | None = None


_cache = {"mtime": None, "bundle": None}


def _load_bundle():
    if not MODEL_FILE.exists():
        return None
    mtime = MODEL_FILE.stat().st_mtime
    if _cache["mtime"] != mtime:
        try:
            import joblib

            _cache["bundle"] = joblib.load(MODEL_FILE)
        except Exception:
            _cache["bundle"] = None
        _cache["mtime"] = mtime
    return _cache["bundle"]


def _metrics():
    try:
        return json.loads(METRICS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return None


def _unavailable(horizon, days, note):
    return ForecastResult(available=False, horizon=horizon, horizon_days=days,
                          generated_at=datetime.now(timezone.utc), note=note)


def forecast_price(df: pd.DataFrame, horizon: str = "1W") -> ForecastResult:
    """df: columns close and volume, sorted oldest first, index = dates."""
    if horizon not in HORIZONS:
        raise ValueError(f"horizon must be one of {', '.join(HORIZONS)}")
    days = HORIZONS[horizon]
    if df.empty:
        raise ValueError("No price data to forecast from")

    bundle, info = _load_bundle(), _metrics()
    if bundle is None or not info or str(days) not in info.get("horizons", {}):
        return _unavailable(horizon, days, "No trained forecast model found. Run ml/price_forecast.ipynb to train and save one.")

    feats = build_ml_features(df).iloc[[-1]][ML_FEATURES]
    if feats.isna().any(axis=1).iloc[0]:
        return _unavailable(horizon, days, "Not enough price history yet (about 60 trading days are needed).")
    vol = float(feats["volatility_20"].iloc[0])
    if not math.isfinite(vol) or vol <= 0:
        return _unavailable(horizon, days, "The recent price history is flat, so a forecast cannot be made.")

    clipped = feats.clip(lower=pd.Series(bundle["clip_lo"]), upper=pd.Series(bundle["clip_hi"]), axis=1)
    z = float(bundle["models"][days].predict(clipped)[0])
    scale = vol * math.sqrt(days)
    m = info["horizons"][str(days)]
    z_lo, z_hi = m["band_z_low"], m["band_z_high"]

    last = float(df["close"].iloc[-1])
    r = float(np.clip(z * scale, -3 * scale, 3 * scale))      # predicted log return
    price = last * math.exp(r)

    as_of = pd.Timestamp(df.index[-1])
    future = pd.bdate_range(as_of + pd.Timedelta(days=1), periods=days)   # weekends skipped, holidays not
    path = []
    for t, d in enumerate(future, start=1):
        centre = r * t / days
        spread = vol * math.sqrt(t)
        path.append(ForecastPoint(
            date=d.strftime("%Y-%m-%d"),
            price=round(last * math.exp(centre), 2),
            low=round(last * math.exp(centre + z_lo * spread), 2),
            high=round(last * math.exp(centre + z_hi * spread), 2),
        ))
    low, high = path[-1].low, path[-1].high

    pct = (price / last - 1) * 100
    lo_pct, hi_pct = (low / last - 1) * 100, (high / last - 1) * 100
    label = {"1W": "1 week", "2W": "2 weeks", "3W": "3 weeks", "1M": "1 month"}[horizon]
    quality = ModelQuality(
        model_name=m["best_model"], horizon_days=days,
        test_mae_pct=m["test_mae_pct"], naive_mae_pct=m["naive_mae_pct"],
        beats_naive=m["test_mae_pct"] < m["naive_mae_pct"],
        direction_accuracy=m["direction_accuracy"], direction_baseline=m["direction_baseline"],
        band_coverage=m["band_coverage"], trained_on_rows=m["n_rows"], comparison=m.get("results", []),
    )

    level = "growth" if pct >= 1.0 else "decline" if pct <= -1.0 else "flat"
    title = {"growth": f"Predicted growth over {label}", "decline": f"Predicted decline over {label}",
             "flat": f"Little change predicted over {label}"}[level]
    skill = ("On older data it did slightly better than guessing no change."
             if quality.beats_naive else "On older data it did not beat simply guessing no change, so treat it with extra caution.")
    message = (f"The model estimates {price:.2f} in {label} ({pct:+.1f}% from {last:.2f}), "
               f"with a likely range of {low:.2f} to {high:.2f} ({lo_pct:+.1f}% to {hi_pct:+.1f}%). "
               f"Its typical error on unseen data was about {quality.test_mae_pct:.1f}% over this period. {skill}")
    return ForecastResult(
        available=True, horizon=horizon, horizon_days=days,
        last_close=round(last, 2), as_of=as_of.strftime("%Y-%m-%d"),
        predicted_price=round(price, 2), predicted_change_pct=round(pct, 2),
        low_price=low, high_price=high, low_change_pct=round(lo_pct, 2), high_change_pct=round(hi_pct, 2),
        path=path, alert=ForecastAlert(level=level, title=title, message=message, disclaimer=DISCLAIMER),
        quality=quality, generated_at=datetime.now(timezone.utc),
        note="The band is the range that contained about 80% of past outcomes. The straight centre line is an illustration; only the end point is predicted.",
    )


# ---------------------------------------------------------------------------------------------
# One combined forecast (1 week ... 1 month) for drawing on the main price chart
# ---------------------------------------------------------------------------------------------
class HorizonPoint(BaseModel):
    horizon: str
    label: str
    days: int
    date: str
    price: float
    low: float
    high: float
    change_pct: float


class ForecastSummary(BaseModel):
    available: bool
    as_of: str | None = None
    last_close: float | None = None
    points: list[HorizonPoint] = []
    note: str | None = None


LABELS = {"1W": "1 week", "2W": "2 weeks", "3W": "3 weeks", "1M": "1 month"}


def forecast_all(df: pd.DataFrame) -> ForecastSummary:
    """Predicted price (with a likely range) at 1, 2, 3 weeks and 1 month ahead.
    Each horizon has its own trained model, so the four points are independent predictions."""
    points: list[HorizonPoint] = []
    last_close = as_of = None
    for key in HORIZONS:
        res = forecast_price(df, key)
        if not res.available:
            return ForecastSummary(available=False, note=res.note)
        last_close, as_of = res.last_close, res.as_of
        end = res.path[-1]
        points.append(HorizonPoint(
            horizon=key, label=LABELS[key], days=res.horizon_days, date=end.date,
            price=res.predicted_price, low=res.low_price, high=res.high_price,
            change_pct=res.predicted_change_pct,
        ))
    return ForecastSummary(available=True, as_of=as_of, last_close=last_close, points=points)
