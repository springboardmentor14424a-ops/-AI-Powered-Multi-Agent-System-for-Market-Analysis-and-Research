import math
from datetime import datetime, timezone
import numpy as np
import pandas as pd
import yfinance as yf

PERIOD_BARS = {
    "3mo": 65,
    "6mo": 130,
    "1y": 252,
    "2y": 504,
}


def _safe_float(val, decimals: int = 2):
    try:
        if val is None or pd.isna(val):
            return None
        f = float(val)
        if math.isnan(f) or math.isinf(f):
            return None
        return round(f, decimals)
    except Exception:
        return None


def _resolve_symbol(symbol: str, market: str) -> str:
    sym = symbol.strip().upper()
    if "." in sym:
        return sym
    if market == "NSE":
        return f"{sym}.NS"
    if market == "BSE":
        return f"{sym}.BO"
    return sym


def _clean_ohlcv(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    report = {"raw_rows": len(df)}
    df = df.reset_index().copy()

    date_col = "Date" if "Date" in df.columns else df.columns[0]
    df.rename(columns={date_col: "Date"}, inplace=True)

    keep_cols = ["Date", "Open", "High", "Low", "Close", "Volume"]
    df = df[keep_cols].copy()
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce").dt.tz_localize(None)
    df = df.dropna(subset=["Date"]).sort_values("Date").reset_index(drop=True)

    before_dup = len(df)
    df = df.drop_duplicates(subset=["Date"], keep="last")
    report["duplicates_removed"] = before_dup - len(df)

    for col in ["Open", "High", "Low", "Close", "Volume"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    before_na = len(df)
    df = df.dropna(subset=["Open", "High", "Low", "Close", "Volume"])
    report["missing_rows_dropped"] = before_na - len(df)

    before_invalid = len(df)
    valid_mask = (
        (df["High"] >= df["Low"]) &
        (df["Open"] > 0) &
        (df["High"] > 0) &
        (df["Low"] > 0) &
        (df["Close"] > 0) &
        (df["Volume"] >= 0)
    )
    df = df[valid_mask].reset_index(drop=True)
    report["inconsistent_rows_removed"] = before_invalid - len(df)
    report["clean_rows"] = len(df)
    return df, report


def run_technical_analysis(symbol: str, market: str = "NSE", period: str = "1y") -> dict:
    resolved_symbol = _resolve_symbol(symbol, market)
    display_bars = PERIOD_BARS.get(period, 252)

    ticker = yf.Ticker(resolved_symbol)
    fetch_period = "3y" if period == "2y" else "2y"
    raw_df = ticker.history(period=fetch_period, auto_adjust=True)

    if raw_df is None or raw_df.empty:
        raise ValueError(f"No historical price data found for symbol '{resolved_symbol}'.")

    df, cleaning_report = _clean_ohlcv(raw_df)
    if len(df) < 35:
        raise ValueError(f"Insufficient historical data ({len(df)} rows) to calculate technical indicators for '{resolved_symbol}'.")

    # Fetch metadata safely without failing price analysis if .info is slow
    company_name = resolved_symbol
    currency = "INR" if resolved_symbol.endswith((".NS", ".BO")) else "USD"
    try:
        info = ticker.info or {}
        company_name = info.get("longName") or info.get("shortName") or resolved_symbol
        currency = info.get("currency") or currency
    except Exception:
        pass

    # 1. Simple Moving Averages (SMA)
    df["SMA_20"] = df["Close"].rolling(window=20).mean()
    df["SMA_50"] = df["Close"].rolling(window=50).mean()
    df["SMA_200"] = df["Close"].rolling(window=200).mean()

    # 2. Exponential Moving Averages (EMA)
    df["EMA_12"] = df["Close"].ewm(span=12, adjust=False).mean()
    df["EMA_20"] = df["Close"].ewm(span=20, adjust=False).mean()
    df["EMA_26"] = df["Close"].ewm(span=26, adjust=False).mean()
    df["EMA_50"] = df["Close"].ewm(span=50, adjust=False).mean()

    # 3. RSI (14-day Wilder smoothing)
    delta = df["Close"].diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    df["RSI_14"] = 100 - (100 / (1 + rs))

    # 4. MACD (12, 26, 9)
    df["MACD"] = df["EMA_12"] - df["EMA_26"]
    df["MACD_Signal"] = df["MACD"].ewm(span=9, adjust=False).mean()
    df["MACD_Histogram"] = df["MACD"] - df["MACD_Signal"]

    # 5. Historical Volatility (20-day rolling annualized %)
    df["Daily_Return"] = df["Close"].pct_change()
    df["Volatility_20D_Pct"] = df["Daily_Return"].rolling(window=20).std() * np.sqrt(252) * 100

    # Slice to requested chart window
    view_df = df.tail(display_bars).copy()
    latest = view_df.iloc[-1]
    prev = view_df.iloc[-2] if len(view_df) >= 2 else latest
    first = view_df.iloc[0]

    latest_close = _safe_float(latest["Close"])
    prev_close = _safe_float(prev["Close"])
    daily_change_pct = round(((latest_close - prev_close) / prev_close) * 100, 2) if (latest_close and prev_close) else None
    period_return_pct = round(((latest["Close"] - first["Close"]) / first["Close"]) * 100, 2) if first["Close"] else None

    sma_20 = _safe_float(latest["SMA_20"])
    sma_50 = _safe_float(latest["SMA_50"])
    sma_200 = _safe_float(latest["SMA_200"])
    ema_12 = _safe_float(latest["EMA_12"])
    ema_20 = _safe_float(latest["EMA_20"])
    ema_26 = _safe_float(latest["EMA_26"])
    ema_50 = _safe_float(latest["EMA_50"])
    rsi_14 = _safe_float(latest["RSI_14"])
    macd = _safe_float(latest["MACD"])
    macd_signal = _safe_float(latest["MACD_Signal"])
    macd_hist = _safe_float(latest["MACD_Histogram"])
    vol_20d = _safe_float(latest["Volatility_20D_Pct"])

    # 6. Predefined Technical Conditions
    conditions = []
    bullish_votes = 0
    bearish_votes = 0

    # Condition A: Price vs SMA 50
    if sma_50 is not None and latest_close is not None:
        if latest_close > sma_50:
            bullish_votes += 1
            conditions.append({
                "name": "Short-to-Medium Trend (Price vs SMA 50)",
                "status": "Above SMA 50",
                "signal": "bullish",
                "detail": f"Close ({latest_close}) is trading above the 50-day SMA ({sma_50}).",
            })
        else:
            bearish_votes += 1
            conditions.append({
                "name": "Short-to-Medium Trend (Price vs SMA 50)",
                "status": "Below SMA 50",
                "signal": "bearish",
                "detail": f"Close ({latest_close}) is trading below the 50-day SMA ({sma_50}).",
            })

    # Condition B: Golden Cross / Death Cross (SMA 50 vs SMA 200)
    if sma_50 is not None and sma_200 is not None:
        if sma_50 > sma_200:
            bullish_votes += 1
            conditions.append({
                "name": "Long-Term Moving Average Crossover",
                "status": "Golden Cross Structure",
                "signal": "bullish",
                "detail": f"50-day SMA ({sma_50}) is above 200-day SMA ({sma_200}), confirming long-term upward momentum.",
            })
        else:
            bearish_votes += 1
            conditions.append({
                "name": "Long-Term Moving Average Crossover",
                "status": "Death Cross Structure",
                "signal": "bearish",
                "detail": f"50-day SMA ({sma_50}) is below 200-day SMA ({sma_200}), signaling long-term downward pressure.",
            })

    # Condition C: EMA 20 vs EMA 50
    if ema_20 is not None and ema_50 is not None:
        if ema_20 > ema_50:
            conditions.append({
                "name": "EMA Momentum Alignment (EMA 20 vs EMA 50)",
                "status": "Bullish EMA Alignment",
                "signal": "bullish",
                "detail": f"20-day EMA ({ema_20}) sits above 50-day EMA ({ema_50}).",
            })
        else:
            conditions.append({
                "name": "EMA Momentum Alignment (EMA 20 vs EMA 50)",
                "status": "Bearish EMA Alignment",
                "signal": "bearish",
                "detail": f"20-day EMA ({ema_20}) sits below 50-day EMA ({ema_50}).",
            })

    # Condition D: RSI (14) Zone
    if rsi_14 is not None:
        if rsi_14 > 70:
            conditions.append({
                "name": "RSI (14) Momentum Zone",
                "status": "Overbought",
                "signal": "neutral",
                "detail": f"RSI is {rsi_14} (above 70), indicating strong momentum but potential short-term pullback risk.",
            })
        elif rsi_14 < 30:
            conditions.append({
                "name": "RSI (14) Momentum Zone",
                "status": "Oversold",
                "signal": "neutral",
                "detail": f"RSI is {rsi_14} (below 30), indicating heavy selling pressure and potential rebound zone.",
            })
        elif rsi_14 >= 50:
            bullish_votes += 1
            conditions.append({
                "name": "RSI (14) Momentum Zone",
                "status": "Bullish Neutral",
                "signal": "bullish",
                "detail": f"RSI is {rsi_14} (50–70 zone), showing healthy buying strength without being overbought.",
            })
        else:
            bearish_votes += 1
            conditions.append({
                "name": "RSI (14) Momentum Zone",
                "status": "Bearish Neutral",
                "signal": "bearish",
                "detail": f"RSI is {rsi_14} (30–50 zone), indicating subdued buying interest.",
            })

    # Condition E: MACD vs Signal
    if macd is not None and macd_signal is not None:
        if macd > macd_signal:
            bullish_votes += 1
            conditions.append({
                "name": "MACD Momentum Crossover",
                "status": "Bullish MACD",
                "signal": "bullish",
                "detail": f"MACD ({macd}) is above its 9-day Signal line ({macd_signal}).",
            })
        else:
            bearish_votes += 1
            conditions.append({
                "name": "MACD Momentum Crossover",
                "status": "Bearish MACD",
                "signal": "bearish",
                "detail": f"MACD ({macd}) is below its 9-day Signal line ({macd_signal}).",
            })

    # Condition F: Historical Volatility Regime
    volatility_regime = "Unknown"
    if vol_20d is not None:
        if vol_20d > 40:
            volatility_regime = "High Volatility"
            vol_sig = "bearish"
        elif vol_20d >= 20:
            volatility_regime = "Moderate Volatility"
            vol_sig = "neutral"
        else:
            volatility_regime = "Low Volatility"
            vol_sig = "bullish"
        conditions.append({
            "name": "20-Day Annualized Volatility",
            "status": volatility_regime,
            "signal": vol_sig,
            "detail": f"Annualized historical volatility is {vol_20d}% ({volatility_regime.lower()}).",
        })

    # 7. Overall Signal & Plain-English Explanation
    if bullish_votes >= 3:
        overall_signal = "Upward Trend"
    elif bearish_votes >= 3:
        overall_signal = "Downward Trend"
    else:
        overall_signal = "Mixed Signals"

    summary_parts = [
        f"{company_name} currently exhibits an {overall_signal.lower()} based on its latest technical indicators (closing price: {latest_close} {currency}, {period} return: {period_return_pct}%)."
    ]
    if sma_50 is not None and sma_200 is not None:
        rel = "above" if sma_50 > sma_200 else "below"
        summary_parts.append(f"The 50-day SMA ({sma_50}) stands {rel} the 200-day SMA ({sma_200}).")
    if rsi_14 is not None and macd is not None and macd_signal is not None:
        macd_dir = "bullish" if macd > macd_signal else "bearish"
        summary_parts.append(f"Momentum shows an RSI of {rsi_14} alongside a {macd_dir} MACD ({macd} vs signal {macd_signal}).")
    if vol_20d is not None:
        summary_parts.append(f"Historical 20-day annualized volatility is {vol_20d}% ({volatility_regime.lower()}).")

    # 8. Chart Series for Frontend Recharts
    chart_series = []
    for _, row in view_df.iterrows():
        chart_series.append({
            "date": row["Date"].strftime("%Y-%m-%d"),
            "close": _safe_float(row["Close"]),
            "sma_20": _safe_float(row["SMA_20"]),
            "sma_50": _safe_float(row["SMA_50"]),
            "sma_200": _safe_float(row["SMA_200"]),
            "ema_20": _safe_float(row["EMA_20"]),
            "rsi_14": _safe_float(row["RSI_14"]),
            "macd": _safe_float(row["MACD"]),
            "macd_signal": _safe_float(row["MACD_Signal"]),
            "macd_histogram": _safe_float(row["MACD_Histogram"]),
            "volatility_20d": _safe_float(row["Volatility_20D_Pct"]),
        })

    return {
        "agent": "Technical Analysis Agent",
        "metadata": {
            "resolved_symbol": resolved_symbol,
            "company_name": company_name,
            "currency": currency,
            "period": period,
            "latest_date": latest["Date"].strftime("%Y-%m-%d"),
            "analyzed_at": datetime.now(timezone.utc).isoformat(),
        },
        "overall_signal": overall_signal,
        "agent_summary": " ".join(summary_parts),
        "price_summary": {
            "latest_close": latest_close,
            "daily_change_pct": daily_change_pct,
            "period_return_pct": period_return_pct,
            "period_high": _safe_float(view_df["High"].max()),
            "period_low": _safe_float(view_df["Low"].min()),
        },
        "indicators": {
            "sma_20": sma_20,
            "sma_50": sma_50,
            "sma_200": sma_200,
            "ema_12": ema_12,
            "ema_20": ema_20,
            "ema_26": ema_26,
            "ema_50": ema_50,
            "rsi_14": rsi_14,
            "macd": macd,
            "macd_signal": macd_signal,
            "macd_histogram": macd_hist,
            "volatility_20d_pct": vol_20d,
            "volatility_regime": volatility_regime,
        },
        "conditions": conditions,
        "data_cleaning_report": cleaning_report,
        "chart_series": chart_series,
    }