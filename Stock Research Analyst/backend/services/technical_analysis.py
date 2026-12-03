from __future__ import annotations

import glob
import math
import os
from datetime import timedelta
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd

DISCLAIMER_TEXT = (
    "Technical indicators describe historical market conditions and should not be "
    "treated as guaranteed predictions."
)

VALID_INDICATORS = ("sma", "ema", "rsi", "macd", "volatility")

PERIOD_BAR_COUNTS: Dict[str, Optional[int]] = {
    "1mo": 21,
    "3mo": 63,
    "6mo": 126,
    "1y": 252,
    "2y": 504,
    "5y": 1260,
    "max": None,
}

_forecast_bundle: Optional[Dict[str, Any]] = None
_forecast_bundle_mtime: Optional[float] = None


def _archive_dir() -> str:
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(os.path.dirname(base_dir), "archive_data")


def _safe_float(val: Any, decimals: int = 2) -> Optional[float]:
    if val is None:
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(f):
        return None
    return round(f, decimals)


def list_archive_symbols() -> List[Dict[str, str]]:
    """Return all available stock symbols from the preprocessed NIFTY archive dataset."""
    pattern = os.path.join(_archive_dir(), "Stock_*.xlsx")
    files = sorted(glob.glob(pattern))
    symbols: List[Dict[str, str]] = []
    for path in files:
        sym = os.path.basename(path).replace("Stock_", "").replace(".xlsx", "").upper()
        symbols.append({"symbol": sym, "ticker": f"{sym}.NS", "market": "NSE"})
    return symbols


@lru_cache(maxsize=64)
def _read_raw_archive_excel(clean_sym: str) -> Optional[pd.DataFrame]:
    path = os.path.join(_archive_dir(), f"Stock_{clean_sym}.xlsx")
    if not os.path.exists(path):
        return None
    return pd.read_excel(path)


def preprocess_ohlcv_dataframe(raw_df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Preprocess historical OHLCV records:
    - Parse and validate dates; drop rows missing Date or Close
    - Sort chronologically and deduplicate duplicate session dates
    - Impute missing Open/High/Low/Volume values and sparse dataset columns
    - Enforce positive prices/volumes and High >= max(Open, Close), Low <= min(Open, Close)
    """
    if raw_df is None or raw_df.empty:
        return pd.DataFrame(), {
            "raw_rows": 0,
            "clean_rows": 0,
            "missing_values_handled": 0,
            "duplicates_removed": 0,
            "inconsistencies_corrected": 0,
            "data_integrity_score": "0%",
            "date_start": None,
            "date_end": None,
        }

    df = raw_df.copy()
    # Support both capitalized Excel columns ('Date', 'Close') and lowercase API columns ('date', 'close')
    col_rename = {}
    for c in df.columns:
        cl = str(c).strip().lower()
        if cl == "date":
            col_rename[c] = "Date"
        elif cl == "open":
            col_rename[c] = "Open"
        elif cl == "high":
            col_rename[c] = "High"
        elif cl == "low":
            col_rename[c] = "Low"
        elif cl == "close":
            col_rename[c] = "Close"
        elif cl == "volume":
            col_rename[c] = "Volume"
    df = df.rename(columns=col_rename)

    raw_rows = len(df)
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    for col in ("Open", "High", "Low", "Close", "Volume"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
        else:
            df[col] = np.nan

    missing_handled = int(df[["Open", "High", "Low", "Close", "Volume"]].isna().sum().sum())
    if "Trades" in df.columns:
        missing_handled += int(df["Trades"].isna().sum())
        df["Trades"] = pd.to_numeric(df["Trades"], errors="coerce").fillna(0)
    if "%Deliverble" in df.columns:
        missing_handled += int(df["%Deliverble"].isna().sum())
        med_deliv = df["%Deliverble"].median()
        df["%Deliverble"] = pd.to_numeric(df["%Deliverble"], errors="coerce").fillna(
            med_deliv if pd.notna(med_deliv) else 0.5
        )

    # Drop unrecoverable rows without valid Date or Close
    df = df.dropna(subset=["Date"]).copy()
    df["Close"] = df["Close"].ffill().bfill()
    df = df.dropna(subset=["Close"]).copy()

    # Deduplicate dates
    before_dedup = len(df)
    df = df.sort_values("Date").drop_duplicates(subset=["Date"], keep="first").reset_index(drop=True)
    duplicates_removed = before_dedup - len(df)

    # Impute missing OHLCV fields coherently
    df["Open"] = df["Open"].fillna(df["Close"])
    df["High"] = df["High"].fillna(df[["Open", "Close"]].max(axis=1))
    df["Low"] = df["Low"].fillna(df[["Open", "Close"]].min(axis=1))
    df["Volume"] = df["Volume"].fillna(0)

    # Inconsistency counting & correction
    inconsistencies = 0
    neg_mask = (df["Open"] <= 0) | (df["High"] <= 0) | (df["Low"] <= 0) | (df["Close"] <= 0)
    inconsistencies += int(neg_mask.sum())
    df = df[df["Close"] > 0].copy()
    for col in ("Open", "High", "Low"):
        df[col] = df[col].where(df[col] > 0, df["Close"])

    neg_vol = df["Volume"] < 0
    inconsistencies += int(neg_vol.sum())
    df["Volume"] = df["Volume"].clip(lower=0).astype(int)

    hl_swap = df["High"] < df["Low"]
    inconsistencies += int(hl_swap.sum())
    if hl_swap.any():
        hi_vals = df.loc[hl_swap, "Low"].values.copy()
        lo_vals = df.loc[hl_swap, "High"].values.copy()
        df.loc[hl_swap, "High"] = hi_vals
        df.loc[hl_swap, "Low"] = lo_vals

    bound_violations = (df["High"] < df[["Open", "Close"]].max(axis=1)) | (
        df["Low"] > df[["Open", "Close"]].min(axis=1)
    )
    inconsistencies += int(bound_violations.sum())
    df["High"] = np.maximum(df["High"], df[["Open", "Close"]].max(axis=1))
    df["Low"] = np.minimum(df["Low"], df[["Open", "Close"]].min(axis=1))

    df = df.sort_values("Date").reset_index(drop=True)
    df["DateStr"] = df["Date"].dt.strftime("%Y-%m-%d")

    summary = {
        "raw_rows": raw_rows,
        "clean_rows": len(df),
        "missing_values_handled": missing_handled,
        "duplicates_removed": duplicates_removed,
        "inconsistencies_corrected": inconsistencies,
        "data_integrity_score": "100%" if len(df) > 0 else "0%",
        "date_start": df["DateStr"].iloc[0] if not df.empty else None,
        "date_end": df["DateStr"].iloc[-1] if not df.empty else None,
    }
    return df, summary


def load_preprocessed_archive_stock(ticker: str) -> Tuple[Optional[pd.DataFrame], Optional[Dict[str, Any]], str]:
    """Load and preprocess a single equity from archive_data/ by symbol or .NS/.BO ticker."""
    clean_sym = ticker.strip().upper().replace(".NS", "").replace(".BO", "")
    raw_df = _read_raw_archive_excel(clean_sym)
    if raw_df is None:
        return None, None, clean_sym
    clean_df, summary = preprocess_ohlcv_dataframe(raw_df)
    return clean_df, summary, clean_sym


def _compute_wilder_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    rsi = 100.0 - (100.0 / (1.0 + rs))
    rsi = rsi.where(avg_loss != 0, 100.0)
    rsi = rsi.where((avg_gain != 0) | (avg_loss != 0), 50.0)
    return rsi


def compute_technical_indicators(
    df: pd.DataFrame,
    sma_short: int = 20,
    sma_long: int = 50,
    sma_trend: int = 200,
    ema_short: int = 12,
    ema_medium: int = 20,
    ema_long: int = 26,
    ema_trend: int = 50,
    rsi_period: int = 14,
    vol_window: int = 20,
) -> pd.DataFrame:
    """Compute SMA, EMA, RSI, MACD, Bollinger Bands, ATR, and Historical Volatility."""
    out = df.copy()
    close = out["Close"]

    # Simple Moving Averages
    out["SMA_Short"] = close.rolling(sma_short, min_periods=sma_short).mean()
    out["SMA_Long"] = close.rolling(sma_long, min_periods=sma_long).mean()
    out["SMA_Trend"] = close.rolling(sma_trend, min_periods=sma_trend).mean()

    # Exponential Moving Averages
    out["EMA_Short"] = close.ewm(span=ema_short, adjust=False).mean()
    out["EMA_Medium"] = close.ewm(span=ema_medium, adjust=False).mean()
    out["EMA_Long"] = close.ewm(span=ema_long, adjust=False).mean()
    out["EMA_Trend"] = close.ewm(span=ema_trend, adjust=False).mean()

    # Relative Strength Index (Wilder)
    out["RSI"] = _compute_wilder_rsi(close, period=rsi_period)

    # MACD (using EMA_Short - EMA_Long, 9-period Signal)
    out["MACD"] = out["EMA_Short"] - out["EMA_Long"]
    out["MACD_Signal"] = out["MACD"].ewm(span=9, adjust=False).mean()
    out["MACD_Hist"] = out["MACD"] - out["MACD_Signal"]

    # Returns & Rolling Annualized Historical Volatility
    out["Daily_Return_Pct"] = close.pct_change() * 100.0
    out["Log_Return"] = np.log(close / close.shift(1))
    out["Vol_Short_Ann_Pct"] = out["Log_Return"].rolling(vol_window, min_periods=min(10, vol_window)).std() * math.sqrt(252) * 100.0
    out["Vol_Long_Ann_Pct"] = out["Log_Return"].rolling(60, min_periods=20).std() * math.sqrt(252) * 100.0

    # Average True Range (ATR-14)
    prev_close = close.shift(1)
    tr = np.maximum(
        out["High"] - out["Low"],
        np.maximum((out["High"] - prev_close).abs(), (out["Low"] - prev_close).abs()),
    )
    out["ATR_14"] = tr.rolling(14, min_periods=5).mean()
    out["ATR_Pct"] = (out["ATR_14"] / close) * 100.0

    # Bollinger Bands (20-period, 2 std dev)
    bb_mid = close.rolling(20, min_periods=20).mean()
    bb_std = close.rolling(20, min_periods=20).std()
    out["BB_Upper"] = bb_mid + 2.0 * bb_std
    out["BB_Lower"] = bb_mid - 2.0 * bb_std
    out["BB_Bandwidth_Pct"] = ((out["BB_Upper"] - out["BB_Lower"]) / bb_mid) * 100.0

    return out


def analyze_historical_trend(df_window: pd.DataFrame) -> Dict[str, Any]:
    """Compute historical trend, drift, drawdown, range position, and regression slope."""
    if df_window.empty or len(df_window) < 2:
        return {"trend_direction": "Insufficient Data", "sessions_analyzed": len(df_window)}

    closes = df_window["Close"].astype(float)
    start_price = float(closes.iloc[0])
    latest_price = float(closes.iloc[-1])
    period_return_pct = ((latest_price - start_price) / start_price) * 100.0 if start_price > 0 else 0.0

    days_span = max((df_window["Date"].iloc[-1] - df_window["Date"].iloc[0]).days, 1)
    years = max(days_span / 365.25, 1.0 / 252.0)
    cagr_pct = ((latest_price / start_price) ** (1.0 / years) - 1.0) * 100.0 if start_price > 0 else 0.0

    period_high = float(df_window["High"].max())
    period_low = float(df_window["Low"].min())
    range_pos_pct = ((latest_price - period_low) / (period_high - period_low) * 100.0) if period_high > period_low else 50.0
    pct_from_high = ((latest_price - period_high) / period_high) * 100.0 if period_high > 0 else 0.0

    roll_max = closes.cummax()
    max_drawdown_pct = float(((closes - roll_max) / roll_max * 100.0).min())

    # Linear regression on log price for normalized annualized slope & R^2
    x = np.arange(len(closes), dtype=float)
    y = np.log(closes.values)
    slope, intercept = np.polyfit(x, y, 1)
    y_hat = slope * x + intercept
    ss_res = float(np.sum((y - y_hat) ** 2))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r_squared = 1.0 - (ss_res / ss_tot) if ss_tot > 0 else 0.0
    annualized_slope_pct = (math.exp(float(slope) * 252.0) - 1.0) * 100.0

    # Higher highs / lower lows check across first half vs second half of window
    mid = len(df_window) // 2
    first_half = df_window.iloc[:mid]
    second_half = df_window.iloc[mid:]
    higher_high = bool(second_half["High"].max() > first_half["High"].max()) if not first_half.empty else False
    higher_low = bool(second_half["Low"].min() > first_half["Low"].min()) if not first_half.empty else False
    lower_high = bool(second_half["High"].max() < first_half["High"].max()) if not first_half.empty else False
    lower_low = bool(second_half["Low"].min() < first_half["Low"].min()) if not first_half.empty else False

    if higher_high and higher_low:
        market_structure = "Higher Highs & Higher Lows"
    elif lower_high and lower_low:
        market_structure = "Lower Highs & Lower Lows"
    else:
        market_structure = "Consolidation / Transitional Range"

    if period_return_pct >= 6.0 and annualized_slope_pct >= 5.0:
        trend_direction = "Upward Trend"
    elif period_return_pct <= -6.0 and annualized_slope_pct <= -5.0:
        trend_direction = "Downward Trend"
    else:
        trend_direction = "Sideways / Mixed"

    ret_5d = _safe_float(((closes.iloc[-1] / closes.iloc[-6]) - 1.0) * 100.0) if len(closes) >= 6 else None
    ret_20d = _safe_float(((closes.iloc[-1] / closes.iloc[-21]) - 1.0) * 100.0) if len(closes) >= 21 else None

    return {
        "sessions_analyzed": len(df_window),
        "start_date": df_window["DateStr"].iloc[0],
        "end_date": df_window["DateStr"].iloc[-1],
        "start_close": _safe_float(start_price),
        "latest_close": _safe_float(latest_price),
        "period_high": _safe_float(period_high),
        "period_low": _safe_float(period_low),
        "period_return_pct": _safe_float(period_return_pct),
        "cagr_annualized_pct": _safe_float(cagr_pct),
        "return_5d_pct": ret_5d,
        "return_20d_pct": ret_20d,
        "max_drawdown_pct": _safe_float(max_drawdown_pct),
        "range_position_pct": _safe_float(range_pos_pct, 1),
        "pct_from_period_high": _safe_float(pct_from_high),
        "annualized_trend_slope_pct": _safe_float(annualized_slope_pct),
        "trend_r_squared": _safe_float(r_squared, 3),
        "market_structure": market_structure,
        "trend_direction": trend_direction,
    }


def _find_last_crossover(series_a: pd.Series, series_b: pd.Series, dates: pd.Series) -> Optional[Dict[str, Any]]:
    diff = series_a - series_b
    valid = diff.dropna()
    if len(valid) < 2:
        return None
    prev_diff = valid.shift(1)
    bull_cross = (valid > 0) & (prev_diff <= 0)
    bear_cross = (valid < 0) & (prev_diff >= 0)
    cross_mask = bull_cross | bear_cross
    if not cross_mask.any():
        return None
    last_idx = cross_mask[cross_mask].index[-1]
    direction = "Bullish Crossover" if bool(bull_cross.loc[last_idx]) else "Bearish Crossover"
    bars_ago = int(len(series_a) - 1 - series_a.index.get_loc(last_idx))
    return {
        "type": direction,
        "date": str(dates.loc[last_idx]),
        "bars_ago": bars_ago,
    }


def build_indicator_summaries(df_window: pd.DataFrame, params: Dict[str, int]) -> Dict[str, Any]:
    """Extract clean latest metrics and signal tags for SMA, EMA, RSI, MACD, and Volatility."""
    latest = df_window.iloc[-1]
    prev = df_window.iloc[-2] if len(df_window) > 1 else latest
    close = float(latest["Close"])

    def pct_spread(ref_val: Any) -> Optional[float]:
        if pd.isna(ref_val) or float(ref_val) == 0:
            return None
        return round(((close - float(ref_val)) / float(ref_val)) * 100.0, 2)

    sma_s = _safe_float(latest["SMA_Short"])
    sma_l = _safe_float(latest["SMA_Long"])
    sma_t = _safe_float(latest["SMA_Trend"])
    sma_cross_state = (
        "Golden Cross (SMA Long > Trend)" if (sma_l is not None and sma_t is not None and sma_l > sma_t)
        else "Death Cross (SMA Long < Trend)" if (sma_l is not None and sma_t is not None)
        else "Insufficient History for 200D Cross"
    )
    sma_summary = {
        "short_period": params["sma_short"],
        "long_period": params["sma_long"],
        "trend_period": params["sma_trend"],
        "sma_short": sma_s,
        "sma_long": sma_l,
        "sma_trend": sma_t,
        "price_vs_sma_short_pct": pct_spread(latest["SMA_Short"]),
        "price_vs_sma_long_pct": pct_spread(latest["SMA_Long"]),
        "price_vs_sma_trend_pct": pct_spread(latest["SMA_Trend"]),
        "long_term_cross": sma_cross_state,
        "last_short_long_crossover": _find_last_crossover(df_window["SMA_Short"], df_window["SMA_Long"], df_window["DateStr"]),
    }

    ema_s = _safe_float(latest["EMA_Short"])
    ema_m = _safe_float(latest["EMA_Medium"])
    ema_l = _safe_float(latest["EMA_Long"])
    ema_t = _safe_float(latest["EMA_Trend"])
    ema_summary = {
        "short_period": params["ema_short"],
        "medium_period": params["ema_medium"],
        "long_period": params["ema_long"],
        "trend_period": params["ema_trend"],
        "ema_short": ema_s,
        "ema_medium": ema_m,
        "ema_long": ema_l,
        "ema_trend": ema_t,
        "price_vs_ema_short_pct": pct_spread(latest["EMA_Short"]),
        "price_vs_ema_medium_pct": pct_spread(latest["EMA_Medium"]),
        "price_vs_ema_long_pct": pct_spread(latest["EMA_Long"]),
        "ema_spread_pct": _safe_float(((latest["EMA_Short"] - latest["EMA_Long"]) / latest["EMA_Long"]) * 100.0)
        if pd.notna(latest["EMA_Long"]) and float(latest["EMA_Long"]) > 0 else None,
        "last_ema_crossover": _find_last_crossover(df_window["EMA_Short"], df_window["EMA_Long"], df_window["DateStr"]),
    }

    rsi_val = _safe_float(latest["RSI"], 2)
    rsi_5d_ago = _safe_float(df_window["RSI"].iloc[-6], 2) if len(df_window) >= 6 else None
    if rsi_val is None:
        rsi_zone = "Insufficient Data"
    elif rsi_val >= 70:
        rsi_zone = "Overbought (>=70)"
    elif rsi_val >= 55:
        rsi_zone = "Bullish Momentum (55-70)"
    elif rsi_val >= 45:
        rsi_zone = "Neutral (45-55)"
    elif rsi_val >= 30:
        rsi_zone = "Weak / Bearish (30-45)"
    else:
        rsi_zone = "Oversold (<=30)"

    rsi_summary = {
        "period": params["rsi_period"],
        "value": rsi_val,
        "zone": rsi_zone,
        "delta_5d": _safe_float(rsi_val - rsi_5d_ago, 2) if (rsi_val is not None and rsi_5d_ago is not None) else None,
        "period_min": _safe_float(df_window["RSI"].min(), 2),
        "period_max": _safe_float(df_window["RSI"].max(), 2),
    }

    macd_val = _safe_float(latest["MACD"], 4)
    macd_sig = _safe_float(latest["MACD_Signal"], 4)
    macd_hist = _safe_float(latest["MACD_Hist"], 4)
    prev_hist = _safe_float(prev["MACD_Hist"], 4)
    hist_momentum = (
        "Expanding" if (macd_hist is not None and prev_hist is not None and abs(macd_hist) > abs(prev_hist))
        else "Contracting"
    )
    if macd_val is not None and macd_sig is not None:
        if macd_val > macd_sig and macd_val > 0:
            macd_state = "Bullish Above Zero"
        elif macd_val > macd_sig:
            macd_state = "Bullish Below Zero"
        elif macd_val < macd_sig and macd_val < 0:
            macd_state = "Bearish Below Zero"
        else:
            macd_state = "Bearish Above Zero"
    else:
        macd_state = "Insufficient Data"

    macd_summary = {
        "fast_period": params["ema_short"],
        "slow_period": params["ema_long"],
        "signal_period": 9,
        "macd_line": macd_val,
        "signal_line": macd_sig,
        "histogram": macd_hist,
        "histogram_momentum": hist_momentum,
        "state": macd_state,
        "last_crossover": _find_last_crossover(df_window["MACD"], df_window["MACD_Signal"], df_window["DateStr"]),
    }

    vol_20 = _safe_float(latest["Vol_Short_Ann_Pct"], 2)
    vol_60 = _safe_float(latest["Vol_Long_Ann_Pct"], 2)
    daily_std = _safe_float(df_window["Daily_Return_Pct"].std(), 2)
    full_ann_vol = _safe_float(df_window["Log_Return"].std() * math.sqrt(252) * 100.0, 2)
    atr_val = _safe_float(latest["ATR_14"], 2)
    atr_pct = _safe_float(latest["ATR_Pct"], 2)
    bb_up = _safe_float(latest["BB_Upper"], 2)
    bb_low = _safe_float(latest["BB_Lower"], 2)
    bb_bw = _safe_float(latest["BB_Bandwidth_Pct"], 2)
    bb_pos = (
        _safe_float(((close - bb_low) / (bb_up - bb_low)) * 100.0, 1)
        if (bb_up is not None and bb_low is not None and bb_up > bb_low) else None
    )

    ref_vol = vol_20 if vol_20 is not None else full_ann_vol
    if ref_vol is None:
        vol_regime = "Insufficient Data"
    elif ref_vol < 20.0:
        vol_regime = "Low Volatility (<20% Ann.)"
    elif ref_vol <= 35.0:
        vol_regime = "Moderate Volatility (20%-35% Ann.)"
    else:
        vol_regime = "High Volatility (>35% Ann.)"

    volatility_summary = {
        "window_days": params["vol_window"],
        "rolling_short_ann_pct": vol_20,
        "rolling_60d_ann_pct": vol_60,
        "period_annualized_vol_pct": full_ann_vol,
        "daily_return_std_pct": daily_std,
        "atr_14": atr_val,
        "atr_pct_of_price": atr_pct,
        "bollinger_upper": bb_up,
        "bollinger_lower": bb_low,
        "bollinger_bandwidth_pct": bb_bw,
        "bollinger_pct_b": bb_pos,
        "regime": vol_regime,
    }

    return {
        "sma": sma_summary,
        "ema": ema_summary,
        "rsi": rsi_summary,
        "macd": macd_summary,
        "volatility": volatility_summary,
    }


def evaluate_technical_conditions(
    trend: Dict[str, Any],
    indicators: Dict[str, Any],
    selected_indicators: List[str],
    latest_close: float,
    currency_symbol: str = "₹",
) -> Dict[str, Any]:
    """
    Evaluate predefined technical conditions across the user's selected indicators
    and explain whether historical data indicates an Upward Trend, Downward Trend,
    or Mixed Signals.
    """
    conditions: List[Dict[str, Any]] = []
    bullish_count = 0
    bearish_count = 0
    neutral_count = 0

    def add_condition(key: str, name: str, signal: str, condition_met: str, detail: str, directional: bool = True) -> None:
        nonlocal bullish_count, bearish_count, neutral_count
        if directional:
            if signal == "Bullish":
                bullish_count += 1
            elif signal == "Bearish":
                bearish_count += 1
            else:
                neutral_count += 1
        else:
            neutral_count += 1
        conditions.append({
            "indicator": key,
            "name": name,
            "signal": signal,
            "condition_met": condition_met,
            "explanation": detail,
        })

    # Always include Historical Trend Context
    t_dir = trend.get("trend_direction", "Sideways / Mixed")
    t_ret = trend.get("period_return_pct")
    if t_dir == "Upward Trend":
        add_condition(
            "trend",
            "Historical Price Trend",
            "Bullish",
            "Sustained Upward Drift",
            f"Price gained {t_ret:+.2f}% over {trend.get('sessions_analyzed')} sessions ({trend.get('market_structure')}).",
        )
    elif t_dir == "Downward Trend":
        add_condition(
            "trend",
            "Historical Price Trend",
            "Bearish",
            "Sustained Downward Drift",
            f"Price declined {t_ret:+.2f}% over {trend.get('sessions_analyzed')} sessions ({trend.get('market_structure')}).",
        )
    else:
        add_condition(
            "trend",
            "Historical Price Trend",
            "Neutral",
            "Range-Bound / Sideways Action",
            f"Period return of {t_ret:+.2f}% with {trend.get('market_structure', 'mixed swings')}.",
        )

    # Selected: SMA
    if "sma" in selected_indicators:
        sma = indicators["sma"]
        s_s, s_l, s_t = sma["sma_short"], sma["sma_long"], sma["sma_trend"]
        if s_s is not None and s_l is not None:
            if latest_close > s_s > s_l:
                add_condition(
                    "sma",
                    f"SMA Trend Stack ({sma['short_period']}/{sma['long_period']})",
                    "Bullish",
                    "Price > Short SMA > Long SMA",
                    f"Close ({currency_symbol}{latest_close:,.2f}) trades above SMA-{sma['short_period']} ({currency_symbol}{s_s:,.2f}) and SMA-{sma['long_period']} ({currency_symbol}{s_l:,.2f}).",
                )
            elif latest_close < s_s < s_l:
                add_condition(
                    "sma",
                    f"SMA Trend Stack ({sma['short_period']}/{sma['long_period']})",
                    "Bearish",
                    "Price < Short SMA < Long SMA",
                    f"Close ({currency_symbol}{latest_close:,.2f}) trades below SMA-{sma['short_period']} ({currency_symbol}{s_s:,.2f}) and SMA-{sma['long_period']} ({currency_symbol}{s_l:,.2f}).",
                )
            else:
                add_condition(
                    "sma",
                    f"SMA Trend Stack ({sma['short_period']}/{sma['long_period']})",
                    "Mixed",
                    "Mixed Moving Average Positioning",
                    f"Close ({currency_symbol}{latest_close:,.2f}) sits between SMA-{sma['short_period']} ({currency_symbol}{s_s:,.2f}) and SMA-{sma['long_period']} ({currency_symbol}{s_l:,.2f}).",
                )
        if s_l is not None and s_t is not None:
            if s_l > s_t:
                add_condition(
                    "sma",
                    f"Long-Term Cross ({sma['long_period']}/{sma['trend_period']})",
                    "Bullish",
                    "Golden Cross Regime",
                    f"SMA-{sma['long_period']} ({currency_symbol}{s_l:,.2f}) remains above SMA-{sma['trend_period']} ({currency_symbol}{s_t:,.2f}).",
                )
            else:
                add_condition(
                    "sma",
                    f"Long-Term Cross ({sma['long_period']}/{sma['trend_period']})",
                    "Bearish",
                    "Death Cross Regime",
                    f"SMA-{sma['long_period']} ({currency_symbol}{s_l:,.2f}) remains below SMA-{sma['trend_period']} ({currency_symbol}{s_t:,.2f}).",
                )

    # Selected: EMA
    if "ema" in selected_indicators:
        ema = indicators["ema"]
        es, em, el = ema["ema_short"], ema["ema_medium"], ema["ema_long"]
        if es is not None and el is not None and em is not None:
            if es > el and latest_close > em:
                add_condition(
                    "ema",
                    f"EMA Momentum ({ema['short_period']}/{ema['long_period']})",
                    "Bullish",
                    "Bullish EMA Crossover & Price Support",
                    f"EMA-{ema['short_period']} ({currency_symbol}{es:,.2f}) is above EMA-{ema['long_period']} ({currency_symbol}{el:,.2f}) with price holding above EMA-{ema['medium_period']}.",
                )
            elif es < el and latest_close < em:
                add_condition(
                    "ema",
                    f"EMA Momentum ({ema['short_period']}/{ema['long_period']})",
                    "Bearish",
                    "Bearish EMA Crossover & Overhead Resistance",
                    f"EMA-{ema['short_period']} ({currency_symbol}{es:,.2f}) is below EMA-{ema['long_period']} ({currency_symbol}{el:,.2f}) with price trading below EMA-{ema['medium_period']}.",
                )
            else:
                add_condition(
                    "ema",
                    f"EMA Momentum ({ema['short_period']}/{ema['long_period']})",
                    "Mixed",
                    "Transitional EMA Spread",
                    f"EMA-{ema['short_period']} ({currency_symbol}{es:,.2f}) vs EMA-{ema['long_period']} ({currency_symbol}{el:,.2f}) shows mixed short-term direction.",
                )

    # Selected: RSI
    if "rsi" in selected_indicators:
        rsi = indicators["rsi"]
        rv = rsi["value"]
        if rv is not None:
            if rv >= 70.0:
                add_condition(
                    "rsi",
                    f"RSI ({rsi['period']}) Momentum Zone",
                    "Bullish",
                    "Overbought Condition (RSI >= 70)",
                    f"RSI-{rsi['period']} is {rv:.1f} (>= 70), reflecting strong upward momentum that is historically stretched.",
                )
            elif rv >= 55.0:
                add_condition(
                    "rsi",
                    f"RSI ({rsi['period']}) Momentum Zone",
                    "Bullish",
                    "Bullish Momentum Band (55–70)",
                    f"RSI-{rsi['period']} is {rv:.1f}, indicating steady historical buying strength without overbought extremes.",
                )
            elif rv <= 30.0:
                add_condition(
                    "rsi",
                    f"RSI ({rsi['period']}) Momentum Zone",
                    "Bearish",
                    "Oversold Condition (RSI <= 30)",
                    f"RSI-{rsi['period']} is {rv:.1f} (<= 30), indicating sustained selling pressure into historically oversold territory.",
                )
            elif rv <= 45.0:
                add_condition(
                    "rsi",
                    f"RSI ({rsi['period']}) Momentum Zone",
                    "Bearish",
                    "Bearish Momentum Band (30–45)",
                    f"RSI-{rsi['period']} is {rv:.1f}, reflecting weaker historical momentum below the 50 midline.",
                )
            else:
                add_condition(
                    "rsi",
                    f"RSI ({rsi['period']}) Momentum Zone",
                    "Neutral",
                    "Neutral Midline Band (45–55)",
                    f"RSI-{rsi['period']} is {rv:.1f}, signaling balanced momentum near the 50 midpoint.",
                )

    # Selected: MACD
    if "macd" in selected_indicators:
        macd = indicators["macd"]
        mv, ms, mh = macd["macd_line"], macd["signal_line"], macd["histogram"]
        if mv is not None and ms is not None and mh is not None:
            if mv > ms and mh > 0:
                above_zero = "above zero" if mv > 0 else "recovering below zero"
                add_condition(
                    "macd",
                    "MACD (12, 26, 9) Trend Crossover",
                    "Bullish",
                    "MACD Above Signal Line",
                    f"MACD ({mv:.2f}) leads Signal ({ms:.2f}) with positive histogram ({mh:+.2f}), {above_zero}.",
                )
            elif mv < ms and mh < 0:
                below_zero = "below zero" if mv < 0 else "pulling back above zero"
                add_condition(
                    "macd",
                    "MACD (12, 26, 9) Trend Crossover",
                    "Bearish",
                    "MACD Below Signal Line",
                    f"MACD ({mv:.2f}) trails Signal ({ms:.2f}) with negative histogram ({mh:+.2f}), {below_zero}.",
                )
            else:
                add_condition(
                    "macd",
                    "MACD (12, 26, 9) Trend Crossover",
                    "Mixed",
                    "MACD Converging at Signal",
                    f"MACD ({mv:.2f}) and Signal ({ms:.2f}) are nearly aligned, indicating a flat momentum inflection.",
                )

    # Selected: Volatility (risk / regime qualifier — non-directional)
    if "volatility" in selected_indicators:
        vol = indicators["volatility"]
        v20 = vol["rolling_short_ann_pct"] or vol["period_annualized_vol_pct"]
        bb_p = vol["bollinger_pct_b"]
        if v20 is not None:
            if v20 > 35.0:
                cond_name = "High Volatility Regime (>35% Ann.)"
                sig = "Alert"
            elif v20 < 20.0:
                cond_name = "Low Volatility / Calm Regime (<20% Ann.)"
                sig = "Stable"
            else:
                cond_name = "Moderate Volatility Regime (20%–35% Ann.)"
                sig = "Neutral"
            bb_note = f" Bollinger %B at {bb_p:.1f}%." if bb_p is not None else ""
            add_condition(
                "volatility",
                "Historical Volatility & Bollinger Band",
                sig,
                cond_name,
                f"20D annualized volatility is {v20:.2f}% (ATR-14: {vol['atr_pct_of_price']}% of price).{bb_note}",
                directional=False,
            )

    # Determine overall historical verdict across directional signals
    total_dir = bullish_count + bearish_count + neutral_count
    if bullish_count >= 2 and bullish_count > bearish_count and bearish_count == 0:
        overall_signal = "Upward Trend"
    elif bearish_count >= 2 and bearish_count > bullish_count and bullish_count == 0:
        overall_signal = "Downward Trend"
    elif bullish_count >= bearish_count + 2:
        overall_signal = "Upward Trend"
    elif bearish_count >= bullish_count + 2:
        overall_signal = "Downward Trend"
    else:
        overall_signal = "Mixed Signals"

    # Compose clear plain-English narrative matching the Module 4 specification example
    selected_labels = ", ".join(ind.upper() for ind in selected_indicators) or "ALL"
    if overall_signal == "Upward Trend":
        narrative = (
            f"Across the selected technical indicators ({selected_labels}), historical price action shows an "
            f"Upward Trend ({bullish_count} bullish vs {bearish_count} bearish conditions). "
            f"Trend averages and momentum gauges historically align in favor of upward price strength."
        )
    elif overall_signal == "Downward Trend":
        narrative = (
            f"Across the selected technical indicators ({selected_labels}), historical price action shows a "
            f"Downward Trend ({bearish_count} bearish vs {bullish_count} bullish conditions). "
            f"Moving averages and momentum indicators reflect sustained historical downward pressure."
        )
    else:
        narrative = (
            f"Across the selected technical indicators ({selected_labels}), historical price data exhibits "
            f"Mixed Signals ({bullish_count} bullish, {bearish_count} bearish, and {neutral_count} neutral/alert conditions). "
            f"Trend and momentum signals diverge, suggesting transitional or range-bound historical behavior."
        )

    return {
        "overall_signal": overall_signal,
        "selected_indicators": selected_indicators,
        "signal_counts": {
            "bullish": bullish_count,
            "bearish": bearish_count,
            "neutral_or_alert": neutral_count,
            "total_evaluated": total_dir,
        },
        "narrative_explanation": narrative,
        "conditions": conditions,
        "disclaimer": DISCLAIMER_TEXT,
    }


def build_chart_series(df_window: pd.DataFrame) -> List[Dict[str, Any]]:
    """Convert processed DataFrame window into JSON-serializable chart bars."""
    series: List[Dict[str, Any]] = []
    for _, row in df_window.iterrows():
        series.append({
            "date": str(row["DateStr"]),
            "open": _safe_float(row["Open"]),
            "high": _safe_float(row["High"]),
            "low": _safe_float(row["Low"]),
            "close": _safe_float(row["Close"]),
            "volume": int(row["Volume"]) if pd.notna(row["Volume"]) else 0,
            "sma_short": _safe_float(row["SMA_Short"]),
            "sma_long": _safe_float(row["SMA_Long"]),
            "sma_trend": _safe_float(row["SMA_Trend"]),
            "ema_short": _safe_float(row["EMA_Short"]),
            "ema_medium": _safe_float(row["EMA_Medium"]),
            "ema_long": _safe_float(row["EMA_Long"]),
            "ema_trend": _safe_float(row["EMA_Trend"]),
            "bb_upper": _safe_float(row["BB_Upper"]),
            "bb_lower": _safe_float(row["BB_Lower"]),
            "rsi": _safe_float(row["RSI"], 2),
            "macd": _safe_float(row["MACD"], 4),
            "macd_signal": _safe_float(row["MACD_Signal"], 4),
            "macd_hist": _safe_float(row["MACD_Hist"], 4),
            "vol_short_ann_pct": _safe_float(row["Vol_Short_Ann_Pct"], 2),
            "vol_long_ann_pct": _safe_float(row["Vol_Long_Ann_Pct"], 2),
            "atr_pct": _safe_float(row["ATR_Pct"], 2),
        })
    return series


def _load_forecast_bundle() -> Optional[Dict[str, Any]]:
    """Lazy-load (and auto-reload on file update) the serialized ML forecast bundle."""
    global _forecast_bundle, _forecast_bundle_mtime
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    bundle_path = os.path.join(base_dir, "ml_artifacts", "forecast_bundle.pkl")
    if not os.path.exists(bundle_path):
        return None
    mtime = os.path.getmtime(bundle_path)
    if _forecast_bundle is None or _forecast_bundle_mtime != mtime:
        _forecast_bundle = joblib.load(bundle_path)
        _forecast_bundle_mtime = mtime
    return _forecast_bundle


def compute_stability_profile(df_window: pd.DataFrame) -> Dict[str, Any]:
    """
    Assess historical price stability to adaptively pick forecast horizon:
    - Stable (20D Ann. Volatility <= 28% and ATR% <= 3.0%) -> 1 Month (21 trading days)
    - Volatile / Less Stable -> 1 Week (5 trading days)
    """
    latest = df_window.iloc[-1]
    vol_20 = _safe_float(latest.get("Vol_Short_Ann_Pct"), 2)
    vol_60 = _safe_float(latest.get("Vol_Long_Ann_Pct"), 2)
    atr_pct = _safe_float(latest.get("ATR_Pct"), 2)

    if vol_20 is not None:
        vol_ref = vol_20
    elif vol_60 is not None:
        vol_ref = vol_60
    else:
        lr = np.log(df_window["Close"] / df_window["Close"].shift(1)).dropna()
        vol_ref = round(float(lr.std() * math.sqrt(252) * 100.0), 2) if not lr.empty else 25.0

    atr_val = atr_pct if atr_pct is not None else 1.8
    stability_score = round(
        max(10.0, min(100.0, 100.0 - max(0.0, vol_ref - 12.0) * 1.8 - max(0.0, atr_val - 1.5) * 8.0)),
        1,
    )
    is_stable = vol_ref <= 28.0 and atr_val <= 3.0 and stability_score >= 60.0

    if is_stable:
        horizon_days = 21
        horizon_label = "1 Month (21 Trading Days)"
        horizon_short = "1 Month"
        stability_tier = "Stable"
        rationale = (
            f"20D annualized volatility ({vol_ref:.2f}%) and ATR ({atr_val:.2f}%) reflect stable historical "
            f"price behavior (Stability Score {stability_score}/100), supporting a 1-month (21-session) ML projection."
        )
    else:
        horizon_days = 5
        horizon_label = "1 Week (5 Trading Days)"
        horizon_short = "1 Week"
        stability_tier = "Volatile / Less Stable"
        rationale = (
            f"Elevated 20D annualized volatility ({vol_ref:.2f}%) or intraday range (ATR {atr_val:.2f}%) "
            f"(Stability Score {stability_score}/100) increases long-range uncertainty, so the ML forecast horizon "
            f"is tightened to 1 week (5 trading days) to preserve higher accuracy."
        )

    return {
        "is_stable": is_stable,
        "stability_tier": stability_tier,
        "stability_score": stability_score,
        "vol_20d_ann_pct": vol_ref,
        "atr_pct": atr_val,
        "horizon_days": horizon_days,
        "horizon_label": horizon_label,
        "horizon_short": horizon_short,
        "rationale": rationale,
    }


def _next_trading_dates(last_date: pd.Timestamp, count: int) -> List[str]:
    dates: List[str] = []
    cur = pd.Timestamp(last_date)
    while len(dates) < count:
        cur = cur + timedelta(days=1)
        if cur.weekday() < 5:  # Monday - Friday
            dates.append(cur.strftime("%Y-%m-%d"))
    return dates


def _build_autoregressive_feature_row(sim_df: pd.DataFrame, feature_cols: List[str]) -> pd.DataFrame:
    """Compute the 16 scale-invariant ML features on the rolling simulated Close series."""
    c = sim_df["Close"].astype(float)
    ret1 = c.pct_change()
    ret3 = c.pct_change(3)
    ret5 = c.pct_change(5)
    ret10 = c.pct_change(10)
    ret20 = c.pct_change(20)

    sma10 = c.rolling(10, min_periods=5).mean()
    sma20 = c.rolling(20, min_periods=10).mean()
    sma50 = c.rolling(50, min_periods=15).mean()
    ema12 = c.ewm(span=12, adjust=False).mean()
    ema26 = c.ewm(span=26, adjust=False).mean()

    p_sma10 = c / sma10 - 1.0
    p_sma20 = c / sma20 - 1.0
    p_sma50 = (c / sma50 - 1.0).fillna(p_sma20)
    sma20_50 = (sma20 / sma50 - 1.0).fillna(0.0)
    ema12_26 = ema12 / ema26 - 1.0

    rsi14 = _compute_wilder_rsi(c, period=14)
    rsi_slope5 = (rsi14 - rsi14.shift(5)).fillna(0.0)

    macd_n = (ema12 - ema26) / c
    macds_n = macd_n.ewm(span=9, adjust=False).mean()
    macdh_n = macd_n - macds_n

    lr = np.log(c / c.shift(1))
    vol20 = (lr.rolling(20, min_periods=10).std() * math.sqrt(252)).fillna(0.20)
    std20 = c.rolling(20, min_periods=10).std().fillna(c * 0.01)
    bb_pos = ((c - (sma20 - 2.0 * std20)) / (4.0 * std20 + 1e-9)).fillna(0.5)

    row_dict = {
        "ret1": float(ret1.iloc[-1]) if pd.notna(ret1.iloc[-1]) else 0.0,
        "ret3": float(ret3.iloc[-1]) if pd.notna(ret3.iloc[-1]) else 0.0,
        "ret5": float(ret5.iloc[-1]) if pd.notna(ret5.iloc[-1]) else 0.0,
        "ret10": float(ret10.iloc[-1]) if pd.notna(ret10.iloc[-1]) else 0.0,
        "ret20": float(ret20.iloc[-1]) if pd.notna(ret20.iloc[-1]) else 0.0,
        "p_sma10": float(p_sma10.iloc[-1]) if pd.notna(p_sma10.iloc[-1]) else 0.0,
        "p_sma20": float(p_sma20.iloc[-1]) if pd.notna(p_sma20.iloc[-1]) else 0.0,
        "p_sma50": float(p_sma50.iloc[-1]) if pd.notna(p_sma50.iloc[-1]) else 0.0,
        "sma20_50": float(sma20_50.iloc[-1]) if pd.notna(sma20_50.iloc[-1]) else 0.0,
        "ema12_26": float(ema12_26.iloc[-1]) if pd.notna(ema12_26.iloc[-1]) else 0.0,
        "rsi14": float(rsi14.iloc[-1]) if pd.notna(rsi14.iloc[-1]) else 50.0,
        "rsi_slope5": float(rsi_slope5.iloc[-1]) if pd.notna(rsi_slope5.iloc[-1]) else 0.0,
        "macd_n": float(macd_n.iloc[-1]) if pd.notna(macd_n.iloc[-1]) else 0.0,
        "macdh_n": float(macdh_n.iloc[-1]) if pd.notna(macdh_n.iloc[-1]) else 0.0,
        "vol20": float(vol20.iloc[-1]) if pd.notna(vol20.iloc[-1]) else 0.20,
        "bb_pos": float(bb_pos.iloc[-1]) if pd.notna(bb_pos.iloc[-1]) else 0.5,
    }
    return pd.DataFrame([[row_dict.get(col, 0.0) for col in feature_cols]], columns=feature_cols).replace([np.inf, -np.inf], 0.0).fillna(0.0)


def predict_future_stock_prices(
    df_full: pd.DataFrame,
    df_window: pd.DataFrame,
) -> Dict[str, Any]:
    """
    Predict future stock prices for 1 Month (21 days) if stable or 1 Week (5 days) if volatile,
    unrolling the NIFTY-trained Autoregressive Quantile-Tilted ML Ensemble (XGBoost + LightGBM)
    day-by-day over the stock's live market history.
    """
    stability = compute_stability_profile(df_window)
    horizon_days = stability["horizon_days"]
    last_close = float(df_window["Close"].iloc[-1])
    last_date = pd.Timestamp(df_window["Date"].iloc[-1])

    bundle = _load_forecast_bundle()
    if bundle is None or not bundle.get("step_quantiles") or not bundle.get("trend_classifier"):
        return {
            "available": False,
            "stability": stability,
            "horizon_days": horizon_days,
            "horizon_label": stability["horizon_label"],
            "points": [],
            "warning": DISCLAIMER_TEXT,
        }

    if df_full is None or len(df_full) < 25:
        return {
            "available": False,
            "stability": stability,
            "horizon_days": horizon_days,
            "horizon_label": stability["horizon_label"],
            "points": [],
            "warning": DISCLAIMER_TEXT,
        }

    feature_cols = bundle["feature_columns"]
    trend_clf = bundle["trend_classifier"]
    q25_m = bundle["step_quantiles"]["q25"]
    q50_m = bundle["step_quantiles"]["q50"]
    q75_m = bundle["step_quantiles"]["q75"]

    sim_df = df_full.sort_values("Date")[["Date", "Close"]].tail(100).copy().reset_index(drop=True)
    future_dates = _next_trading_dates(last_date, horizon_days)
    daily_sigma = (stability["vol_20d_ann_pct"] / 100.0) / math.sqrt(252.0)

    forecast_points: List[Dict[str, Any]] = []
    for day_idx in range(1, horizon_days + 1):
        X_step = _build_autoregressive_feature_row(sim_df, feature_cols)
        p_bull = float(trend_clf.predict_proba(X_step)[0][1])
        ql = float(q25_m.predict(X_step)[0])
        qm = float(q50_m.predict(X_step)[0])
        qh = float(q75_m.predict(X_step)[0])

        # Directional quantile blend modulated by step decay; indicators evolve at every step
        tilt = max(-1.0, min(1.0, (p_bull - 0.5) * 2.0)) * (0.94 ** (day_idx - 1))
        lr_step = (1.0 - tilt) * qm + tilt * qh if tilt >= 0 else (1.0 + tilt) * qm + (-tilt) * ql
        lr_step = max(-0.08, min(0.08, lr_step))

        prev_p = float(sim_df["Close"].iloc[-1])
        pred_price = prev_p * math.exp(lr_step)
        sim_df = pd.concat(
            [sim_df, pd.DataFrame([{"Date": pd.Timestamp(future_dates[day_idx - 1]), "Close": pred_price}])],
            ignore_index=True,
        )

        band_scale = 1.28 * daily_sigma * math.sqrt(day_idx)  # ~80% confidence interval
        lower_price = pred_price * math.exp(-band_scale)
        upper_price = pred_price * math.exp(band_scale)
        forecast_points.append({
            "step": day_idx,
            "date": future_dates[day_idx - 1],
            "predicted_close": round(pred_price, 2),
            "lower_bound": round(lower_price, 2),
            "upper_bound": round(upper_price, 2),
            "expected_change_pct": round(((pred_price / last_close) - 1.0) * 100.0, 2),
        })

    target_end = forecast_points[-1]
    bm = bundle.get("benchmark_metrics", {})
    if horizon_days == 21:
        active_bench = bm.get("one_month_stable", {})
        bench_scope = "1-Month Chronological Out-of-Sample (Stable NIFTY Stocks <=28% Vol)"
    else:
        active_bench = bm.get("one_week_volatile", bm.get("one_week_all", {}))
        bench_scope = "1-Week Chronological Out-of-Sample (Volatile NIFTY Stocks)"

    return {
        "available": True,
        "model_name": bundle.get("model_name", "Autoregressive Quantile-Tilted ML (XGBoost + LightGBM)"),
        "trained_on": bundle.get("trained_on", "98 NIFTY Equities"),
        "stability": stability,
        "horizon_days": horizon_days,
        "horizon_label": stability["horizon_label"],
        "horizon_short": stability["horizon_short"],
        "base_close": round(last_close, 2),
        "base_date": last_date.strftime("%Y-%m-%d"),
        "target_date": target_end["date"],
        "predicted_target_close": target_end["predicted_close"],
        "predicted_change_pct": target_end["expected_change_pct"],
        "lower_target_close": target_end["lower_bound"],
        "upper_target_close": target_end["upper_bound"],
        "benchmark_accuracy": {
            "scope": bench_scope,
            "price_accuracy_pct": active_bench.get("price_accuracy_pct"),
            "mape_pct": active_bench.get("mape_pct"),
            "r2_score": active_bench.get("r2_score"),
            "trend_classifier_accuracy_pct": bm.get("trend_classifier_accuracy_pct"),
            "all_horizons": bm,
        },
        "points": forecast_points,
        "warning": DISCLAIMER_TEXT,
    }
