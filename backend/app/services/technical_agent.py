import asyncio
from datetime import datetime, timezone
import math
from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
import yfinance as yf


HISTORICAL_DISCLAIMER = (
    "Technical indicators and trend projections describe historical price behavior "
    "and statistical extrapolation rather than guaranteed future performance or financial advice."
)


def _format_ticker(ticker: str, market: str = "NSE") -> str:
    clean = (ticker or "").strip().upper()
    if "." in clean:
        return clean
    market_upper = (market or "NSE").strip().upper()
    if market_upper == "NSE":
        return f"{clean}.NS"
    if market_upper == "BSE":
        return f"{clean}.BO"
    return clean


def _finite_or_none(val: Any, digits: int = 2) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(num):
        return None
    return round(num, digits)


def _compute_rsi_14(close: pd.Series) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(window=14).mean()
    loss = (-delta.clip(upper=0)).rolling(window=14).mean()

    rsi = pd.Series(np.nan, index=close.index, dtype="float64")
    valid_mask = gain.notna() & loss.notna()

    both_zero = valid_mask & (gain == 0) & (loss == 0)
    loss_zero = valid_mask & (loss == 0) & (gain > 0)
    normal = valid_mask & (loss > 0)

    rsi.loc[both_zero] = 50.0
    rsi.loc[loss_zero] = 100.0
    rs = gain.loc[normal] / loss.loc[normal]
    rsi.loc[normal] = 100.0 - (100.0 / (1.0 + rs))
    return rsi


def analyze_technicals(
    ticker_symbol: str,
    period: str = "6mo",
    market: str = "NSE",
    bundle: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    yf_symbol = (bundle or {}).get("symbol") or _format_ticker(ticker_symbol, market)
    warnings: List[str] = []

    try:
        if bundle and isinstance(bundle.get("ohlcv"), list) and len(bundle["ohlcv"]) >= 30:
            df = pd.DataFrame(bundle["ohlcv"])
            if "date" in df.columns:
                df["date"] = pd.to_datetime(df["date"], errors="coerce")
                df = df.dropna(subset=["date"]).set_index("date").sort_index()
        else:
            stock = yf.Ticker(yf_symbol)
            df = stock.history(period=period)
    except Exception as exc:
        return {
            "ticker": yf_symbol,
            "status": "error",
            "message": "The data is insufficient for this particular company.",
            "warnings": [f"Failed to retrieve OHLCV data: {exc}"],
            "disclaimer": HISTORICAL_DISCLAIMER,
        }

    if df is None or df.empty or "Close" not in df.columns:
        return {
            "ticker": yf_symbol,
            "status": "error",
            "message": "The data is insufficient for this particular company.",
            "warnings": ["No OHLCV price history returned."],
            "disclaimer": HISTORICAL_DISCLAIMER,
        }

    # Clean duplicate timestamps, sort chronologically, and drop missing Close rows
    df = df[~df.index.duplicated(keep="first")].sort_index()
    df["Close"] = pd.to_numeric(df["Close"], errors="coerce")
    df = df.dropna(subset=["Close"])

    if len(df) < 30:
        return {
            "ticker": yf_symbol,
            "status": "error",
            "message": "The data is insufficient for this particular company.",
            "warnings": [f"Only {len(df)} valid trading bars available (minimum 30 required)."],
            "disclaimer": HISTORICAL_DISCLAIMER,
        }

    close = df["Close"]

    # 1. Moving Averages (SMA & EMA)
    df["SMA_20"] = close.rolling(window=20).mean()
    df["SMA_50"] = close.rolling(window=50).mean()
    df["EMA_20"] = close.ewm(span=20, adjust=False).mean()

    if len(df) < 50:
        warnings.append("Fewer than 50 trading bars available; 50-day SMA is unavailable.")

    # 2. RSI (14-day)
    df["RSI"] = _compute_rsi_14(close)

    # 3. MACD (12, 26, 9)
    ema_12 = close.ewm(span=12, adjust=False).mean()
    ema_26 = close.ewm(span=26, adjust=False).mean()
    df["MACD"] = ema_12 - ema_26
    df["Signal_Line"] = df["MACD"].ewm(span=9, adjust=False).mean()
    df["MACD_Histogram"] = df["MACD"] - df["Signal_Line"]

    # 4. Historical Volatility & Stability Classification
    daily_returns = close.pct_change().replace([np.inf, -np.inf], np.nan).dropna()
    annual_volatility_raw = (
        float(daily_returns.std() * np.sqrt(252) * 100.0) if len(daily_returns) > 1 else 0.0
    )
    annual_volatility = _finite_or_none(annual_volatility_raw, 2) or 0.0

    if annual_volatility < 20.0:
        stability = "stable"
        forecast_days = 30
    elif annual_volatility <= 35.0:
        stability = "neutral"
        forecast_days = 14
    else:
        stability = "unstable"
        forecast_days = 7

    # 5. Historical Linear Trend Extrapolation (recent 30 bars)
    recent_prices = close.tail(30).to_numpy(dtype=float)
    x_train = np.arange(len(recent_prices), dtype=float).reshape(-1, 1)
    reg = LinearRegression().fit(x_train, recent_prices)
    x_future = np.arange(
        len(recent_prices), len(recent_prices) + forecast_days, dtype=float
    ).reshape(-1, 1)
    predicted_prices = [
        val for p in reg.predict(x_future) if (val := _finite_or_none(p, 2)) is not None
    ]

    latest = df.iloc[-1]
    latest_close = _finite_or_none(latest["Close"], 2)
    sma_20 = _finite_or_none(latest["SMA_20"], 2)
    sma_50 = _finite_or_none(latest["SMA_50"], 2)
    ema_20 = _finite_or_none(latest["EMA_20"], 2)
    rsi_14 = _finite_or_none(latest["RSI"], 2)
    macd_val = _finite_or_none(latest["MACD"], 2)
    signal_val = _finite_or_none(latest["Signal_Line"], 2)
    hist_val = _finite_or_none(latest["MACD_Histogram"], 2)

    conditions: List[str] = []
    if latest_close is not None and sma_20 is not None:
        conditions.append("Close above 20-day SMA" if latest_close > sma_20 else "Close below 20-day SMA")
    if latest_close is not None and sma_50 is not None:
        conditions.append("Close above 50-day SMA" if latest_close > sma_50 else "Close below 50-day SMA")
    if sma_20 is not None and sma_50 is not None:
        conditions.append("20-day SMA above 50-day SMA" if sma_20 > sma_50 else "20-day SMA below 50-day SMA")
    if macd_val is not None and signal_val is not None:
        conditions.append("MACD above signal line" if macd_val > signal_val else "MACD below signal line")
    if rsi_14 is not None:
        if rsi_14 >= 70:
            conditions.append(f"RSI(14) overbought zone ({rsi_14})")
        elif rsi_14 <= 30:
            conditions.append(f"RSI(14) oversold zone ({rsi_14})")
        else:
            conditions.append(f"RSI(14) neutral zone ({rsi_14})")

    is_upward = (
        latest_close is not None
        and sma_20 is not None
        and macd_val is not None
        and signal_val is not None
        and latest_close > sma_20
        and macd_val > signal_val
    )
    trend_signal = "Upward Trend" if is_upward else "Downward / Mixed Signal"

    chart_data: List[Dict[str, Any]] = []
    for idx, row in df.tail(60).iterrows():
        date_str = idx.strftime("%Y-%m-%d") if hasattr(idx, "strftime") else str(idx)
        chart_data.append(
            {
                "date": date_str,
                "close": _finite_or_none(row["Close"], 2),
                "sma20": _finite_or_none(row["SMA_20"], 2),
                "sma_50": _finite_or_none(row["SMA_50"], 2),
                "ema20": _finite_or_none(row["EMA_20"], 2),
                "rsi": _finite_or_none(row["RSI"], 2),
                "macd": _finite_or_none(row["MACD"], 2),
                "signal_line": _finite_or_none(row["Signal_Line"], 2),
            }
        )

    summary_text = (
        f"{yf_symbol} indicates a {trend_signal} with {stability} historical volatility "
        f"({annual_volatility:.2f}%). {HISTORICAL_DISCLAIMER}"
    )

    return {
        "ticker": yf_symbol,
        "status": "success",
        "trend_signal": trend_signal,
        "conditions": conditions,
        "indicators": {
            "latest_close": latest_close,
            "sma_20": sma_20,
            "sma_50": sma_50,
            "ema_20": ema_20,
            "rsi_14": rsi_14,
            "macd": macd_val,
            "signal_line": signal_val,
            "macd_histogram": hist_val,
        },
        "volatility": {
            "annualized_percent": annual_volatility,
            "stability": stability,
        },
        "forecast": {
            "horizon_days": forecast_days,
            "method": "30-day OLS linear trend extrapolation (historical reference only)",
            "predicted_prices": predicted_prices,
        },
        "warnings": warnings,
        "disclaimer": HISTORICAL_DISCLAIMER,
        "summary": summary_text,
        "chart_data": chart_data,
        "chart_series": chart_data,
    }


async def run_technical_agent_async(
    ticker_symbol: str,
    period: str = "6mo",
    market: str = "NSE",
    bundle: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Non-blocking async wrapper for FastAPI event loops."""
    return await asyncio.to_thread(
        analyze_technicals,
        ticker_symbol=ticker_symbol,
        period=period,
        market=market,
        bundle=bundle,
    )


# Alias for supervisor_agent.py and agents.py imports
run_technical_agent = analyze_technicals