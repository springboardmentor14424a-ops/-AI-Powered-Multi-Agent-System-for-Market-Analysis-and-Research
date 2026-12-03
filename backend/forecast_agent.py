import math
from datetime import datetime
from typing import Dict, Any, List

import numpy as np
import pandas as pd
import yfinance as yf
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler


MARKET_SUFFIX = {
    "NSE": ".NS",
    "BSE": ".BO",
    "NASDAQ": "",
    "NYSE": "",
}

HORIZON_CONFIG = {
    "1w": {"days": 5, "label": "1 Week", "history_window": 35},
    "1m": {"days": 21, "label": "1 Month", "history_window": 65},
}


def resolve_symbol(symbol: str, market: str = "NSE") -> str:
    clean = symbol.strip().upper()
    if "." in clean:
        return clean
    suffix = MARKET_SUFFIX.get(market.upper(), "")
    return f"{clean}{suffix}"


def _build_feature_row(closes: np.ndarray) -> np.ndarray:
    """Build technical return & momentum features from a rolling close window (>= 21 points)."""
    recent = closes[-21:]
    r1 = (recent[-1] / recent[-2]) - 1.0
    r3 = (recent[-1] / recent[-4]) - 1.0
    r5 = (recent[-1] / recent[-6]) - 1.0
    r10 = (recent[-1] / recent[-11]) - 1.0
    r20 = (recent[-1] / recent[-21]) - 1.0

    sma5 = np.mean(recent[-5:])
    sma10 = np.mean(recent[-10:])
    sma20 = np.mean(recent[-20:])

    ratio_sma5 = (recent[-1] / sma5) - 1.0
    ratio_sma10 = (recent[-1] / sma10) - 1.0
    ratio_sma20 = (recent[-1] / sma20) - 1.0

    daily_rets = np.diff(recent) / recent[:-1]
    vol10 = float(np.std(daily_rets[-10:]))
    vol20 = float(np.std(daily_rets))

    return np.array(
        [r1, r3, r5, r10, r20, ratio_sma5, ratio_sma10, ratio_sma20, vol10, vol20],
        dtype=float,
    )


def run_price_forecast(
    symbol: str,
    market: str = "NSE",
    horizon: str = "1w",
) -> Dict[str, Any]:
    """
    Forecast future daily closing prices for 1 Week (5 trading days) or 1 Month (21 trading days)
    and return a merged historical + future series for charting.
    """
    horizon_key = horizon.strip().lower()
    if horizon_key in ("1 week", "week", "7d"):
        horizon_key = "1w"
    elif horizon_key in ("1 month", "month", "30d"):
        horizon_key = "1m"

    if horizon_key not in HORIZON_CONFIG:
        raise ValueError("Invalid horizon. Use '1w' (1 Week) or '1m' (1 Month).")

    cfg = HORIZON_CONFIG[horizon_key]
    forecast_days = cfg["days"]
    history_window = cfg["history_window"]

    resolved = resolve_symbol(symbol, market)
    ticker = yf.Ticker(resolved)

    hist = ticker.history(period="1y", auto_adjust=True)
    if hist is None or hist.empty:
        raise ValueError(f"No historical market data found for {resolved}.")

    hist = hist.dropna(subset=["Close"]).copy()
    hist = hist[~hist.index.duplicated(keep="last")].sort_index()

    if len(hist) < 45:
        raise ValueError(f"Not enough historical data ({len(hist)} rows) to forecast {resolved}.")

    # Safe company metadata lookup
    company_name = symbol.strip().upper()
    currency = "INR" if market.upper() in ("NSE", "BSE") or resolved.endswith((".NS", ".BO")) else "USD"
    try:
        info = ticker.info or {}
        company_name = info.get("shortName") or info.get("longName") or company_name
        currency = info.get("currency") or currency
    except Exception:
        pass

    closes = hist["Close"].astype(float).values
    dates = pd.to_datetime(hist.index).tz_localize(None)

    # Prepare supervised training set: predict next-day return from 21-day window features
    X_list: List[np.ndarray] = []
    y_list: List[float] = []
    for i in range(21, len(closes) - 1):
        feat = _build_feature_row(closes[: i + 1])
        next_ret = (closes[i + 1] / closes[i]) - 1.0
        X_list.append(feat)
        y_list.append(next_ret)

    X = np.vstack(X_list)
    y = np.array(y_list, dtype=float)

    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    model = Ridge(alpha=25.0)
    model.fit(X_scaled, y)

    # Baseline drift and daily volatility for stability clamping
    daily_returns = np.diff(closes) / closes[:-1]
    recent_returns = daily_returns[-60:]
    daily_vol = float(np.std(recent_returns)) if len(recent_returns) > 5 else 0.015
    daily_vol = max(daily_vol, 0.004)
    annualized_vol_pct = round(daily_vol * math.sqrt(252) * 100.0, 2)

    # Dampened recent drift to prevent extreme extrapolation
    recent_drift = float(np.mean(daily_returns[-20:])) * 0.35
    max_daily_move = min(daily_vol * 1.5, 0.035)

    # Recursive multi-step forecast
    rolling_closes = list(closes)
    latest_date = dates[-1]
    future_dates = pd.bdate_range(start=latest_date + pd.Timedelta(days=1), periods=forecast_days)

    future_predictions: List[Dict[str, Any]] = []
    for step_idx, f_date in enumerate(future_dates, start=1):
        feat = _build_feature_row(np.array(rolling_closes, dtype=float)).reshape(1, -1)
        raw_pred_ret = float(model.predict(scaler.transform(feat))[0])

        # Blend model prediction with damped trend and apply decay over longer steps
        decay = 0.94 ** (step_idx - 1)
        blended_ret = ((0.65 * raw_pred_ret) + (0.35 * recent_drift)) * decay
        clamped_ret = float(np.clip(blended_ret, -max_daily_move, max_daily_move))

        next_price = rolling_closes[-1] * (1.0 + clamped_ret)
        rolling_closes.append(next_price)

        band_spread = next_price * daily_vol * math.sqrt(step_idx) * 0.85
        future_predictions.append({
            "date": f_date.strftime("%Y-%m-%d"),
            "predicted_close": round(float(next_price), 2),
            "upper_bound": round(float(next_price + band_spread), 2),
            "lower_bound": round(float(max(0.01, next_price - band_spread)), 2),
        })

    current_price = round(float(closes[-1]), 2)
    final_pred = future_predictions[-1]["predicted_close"]
    expected_change = round(final_pred - current_price, 2)
    expected_growth_pct = round(((final_pred - current_price) / current_price) * 100.0, 2)

    if expected_growth_pct >= 1.5:
        trend_direction = "Bullish Growth"
    elif expected_growth_pct <= -1.5:
        trend_direction = "Downside Risk"
    else:
        trend_direction = "Sideways / Stable"

    # Build combined historical + future series for Recharts
    hist_slice_dates = dates[-history_window:]
    hist_slice_closes = closes[-history_window:]

    combined_series: List[Dict[str, Any]] = []
    last_hist_idx = len(hist_slice_closes) - 1

    for idx, (dt, price) in enumerate(zip(hist_slice_dates, hist_slice_closes)):
        rounded_price = round(float(price), 2)
        is_anchor = idx == last_hist_idx
        combined_series.append({
            "date": dt.strftime("%Y-%m-%d"),
            "historical_close": rounded_price,
            # Anchor the future line on the last historical point so both lines connect cleanly
            "predicted_close": rounded_price if is_anchor else None,
            "upper_bound": rounded_price if is_anchor else None,
            "lower_bound": rounded_price if is_anchor else None,
            "is_forecast": False,
        })

    for fp in future_predictions:
        combined_series.append({
            "date": fp["date"],
            "historical_close": None,
            "predicted_close": fp["predicted_close"],
            "upper_bound": fp["upper_bound"],
            "lower_bound": fp["lower_bound"],
            "is_forecast": True,
        })

    return {
        "metadata": {
            "symbol": symbol.strip().upper(),
            "resolved_symbol": resolved,
            "company_name": company_name,
            "market": market.upper(),
            "currency": currency,
            "horizon": horizon_key,
            "horizon_label": cfg["label"],
            "forecast_days": forecast_days,
            "latest_date": latest_date.strftime("%Y-%m-%d"),
            "target_date": future_predictions[-1]["date"],
            "model_name": "Ridge Time-Series Return Forecaster",
            "generated_at": datetime.utcnow().isoformat() + "Z",
        },
        "forecast_summary": {
            "current_price": current_price,
            "predicted_price": final_pred,
            "expected_change": expected_change,
            "expected_growth_pct": expected_growth_pct,
            "trend_direction": trend_direction,
            "annualized_volatility_pct": annualized_vol_pct,
            "confidence_range": {
                "low": future_predictions[-1]["lower_bound"],
                "high": future_predictions[-1]["upper_bound"],
            },
        },
        "combined_series": combined_series,
        "future_predictions": future_predictions,
    }