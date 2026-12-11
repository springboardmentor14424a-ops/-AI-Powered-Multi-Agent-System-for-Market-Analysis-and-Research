import os
import joblib
import numpy as np
import pandas as pd
import yfinance as yf

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "models", "technical_agent_model.joblib")
model = joblib.load(MODEL_PATH)

FEATURE_COLS = [
    "price_vs_sma20", "price_vs_sma50", "price_vs_sma200", "sma20_vs_sma50",
    "ema12_vs_ema26", "rsi14", "macd_hist_pct", "volatility_20d",
    "ret_20d", "ret_50d", "vol_ratio"
]

DISCLAIMER_TEXT = (
    "Technical indicators and ML-projected 1W–1M trajectories describe historical market conditions and model probabilities, and should not be treated as guaranteed predictions."
)


def _compute_stock_ml_trajectory(hist: pd.DataFrame):
    close, high, low, vol = hist["Close"], hist["High"], hist["Low"], hist["Volume"]
    sma20 = close.rolling(20).mean()
    sma50 = close.rolling(50).mean()
    sma200 = close.rolling(200).mean()
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()

    bb_std = close.rolling(20).std()
    bb_upper = sma20 + (2.0 * bb_std)
    bb_lower = sma20 - (2.0 * bb_std)

    macd_line = ema12 - ema26
    signal_line = macd_line.ewm(span=9, adjust=False).mean()
    macd_hist = macd_line - signal_line

    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rsi14 = 100.0 - (100.0 / (1.0 + (gain / loss.replace(0, np.nan))))

    vol20_ann = close.pct_change().rolling(20).std() * np.sqrt(252)
    tr = pd.concat([high - low, (high - close.shift(1)).abs(), (low - close.shift(1)).abs()], axis=1).max(axis=1)
    atr14 = tr.rolling(14).mean()

    latest_close = float(close.iloc[-1])
    prev_close = float(close.iloc[-2])
    s20, s50 = float(sma20.iloc[-1]), float(sma50.iloc[-1])
    s200 = float(sma200.iloc[-1]) if pd.notna(sma200.iloc[-1]) else s50
    e12, e26 = float(ema12.iloc[-1]), float(ema26.iloc[-1])
    r14 = float(rsi14.iloc[-1]) if pd.notna(rsi14.iloc[-1]) else 50.0
    m_val, m_sig, m_hist = float(macd_line.iloc[-1]), float(signal_line.iloc[-1]), float(macd_hist.iloc[-1])
    v20 = float(vol20_ann.iloc[-1]) if pd.notna(vol20_ann.iloc[-1]) else 0.25
    atr_val = float(atr14.iloc[-1]) if pd.notna(atr14.iloc[-1]) else 0.0

    ret20 = float(close.pct_change(20).iloc[-1])
    ret50 = float(close.pct_change(50).iloc[-1])
    avg_vol20 = float(vol.rolling(20).mean().iloc[-1])
    vol_ratio = float(vol.iloc[-1]) / avg_vol20 if avg_vol20 > 0 else 1.0

    live_features = pd.DataFrame([{
        "price_vs_sma20": (latest_close - s20) / s20, "price_vs_sma50": (latest_close - s50) / s50,
        "price_vs_sma200": (latest_close - s200) / s200, "sma20_vs_sma50": (s20 - s50) / s50,
        "ema12_vs_ema26": (e12 - e26) / e26, "rsi14": r14, "macd_hist_pct": m_hist / latest_close,
        "volatility_20d": v20, "ret_20d": ret20, "ret_50d": ret50, "vol_ratio": vol_ratio,
    }])[FEATURE_COLS]

    predicted_regime = str(model.predict(live_features).item())
    proba_arr = model.predict_proba(live_features).ravel()
    confidence = round(float(np.max(proba_arr)) * 100, 2)
    class_probabilities = {str(c): round(float(p) * 100, 2) for c, p in zip(model.classes_, proba_arr)}

    p_bull = class_probabilities.get("Upward Trend (Bullish)", 0.0) / 100.0
    p_bear = class_probabilities.get("Downward Trend (Bearish)", 0.0) / 100.0
    ml_dir = p_bull - p_bear
    daily_vol = v20 / np.sqrt(252.0)
    daily_drift = ml_dir * (daily_vol * 0.35)

    return {
        "close": close, "high": high, "low": low,
        "sma20": sma20, "sma50": sma50, "ema12": ema12, "ema26": ema26,"bb_upper": bb_upper, "bb_lower": bb_lower,
        "rsi14": rsi14, "macd_line": macd_line, "signal_line": signal_line, "macd_hist": macd_hist,
        "latest_close": latest_close, "prev_close": prev_close,
        "s20": s20, "s50": s50, "s200": s200, "e12": e12, "e26": e26, "r14": r14,
        "m_val": m_val, "m_sig": m_sig, "m_hist": m_hist, "v20": v20, "atr_val": atr_val,
        "ret20": ret20, "ret50": ret50, "vol_ratio": vol_ratio,
        "predicted_regime": predicted_regime, "confidence": confidence,
        "class_probabilities": class_probabilities, "daily_vol": daily_vol, "daily_drift": daily_drift,
    }
def run_technical_analysis(ticker: str) -> dict:
    symbol = ticker.strip().upper()
    market_label = "Indian (NSE)" if symbol.endswith((".NS", ".BO")) else "US"
    currency_sym = "₹" if symbol.endswith((".NS", ".BO")) else "$"

    t = yf.Ticker(symbol)
    hist = t.history(period="2y", auto_adjust=True)
    if hist is None or hist.empty or len(hist) < 60:
        raise ValueError(f"Insufficient historical price data found for '{symbol}'.")

    hist = hist.dropna(subset=["Open", "High", "Low", "Close", "Volume"]).copy()
    m = _compute_stock_ml_trajectory(hist)

    latest_close, prev_close = m["latest_close"], m["prev_close"]
    daily_change_pct = round(((latest_close - prev_close) / prev_close) * 100, 2)
    s20, s50, s200 = m["s20"], m["s50"], m["s200"]
    e12, e26, r14 = m["e12"], m["e26"], m["r14"]
    m_val, m_sig, m_hist = m["m_val"], m["m_sig"], m["m_hist"]
    v20, atr_val, ret20, ret50, vol_ratio = m["v20"], m["atr_val"], m["ret20"], m["ret50"], m["vol_ratio"]
    predicted_regime, confidence, class_probabilities = m["predicted_regime"], m["confidence"], m["class_probabilities"]

    trend_pts = (15.0 if latest_close > s20 else 0.0) + (15.0 if latest_close > s50 else 0.0) + (10.0 if latest_close > s200 else 0.0)
    mom_pts = (15.0 if 50 <= r14 <= 72 else (8.0 if r14 > 72 else 0.0)) + (15.0 if m_hist > 0 else 0.0)
    strength_score = round(trend_pts + mom_pts + min(30.0, max(10.0, vol_ratio * 15.0)), 1)

    momentum_regime = "Overbought (RSI >= 70)" if r14 >= 70 else ("Bullish Momentum (55-70)" if r14 >= 55 else ("Neutral (45-55)" if r14 >= 45 else ("Weak Momentum (30-45)" if r14 >= 30 else "Oversold (RSI <= 30)")))
    ann_vol_pct = round(v20 * 100, 2)
    volatility_regime = "Low Volatility (Calm)" if ann_vol_pct < 22 else ("Moderate Volatility" if ann_vol_pct <= 38 else "High Volatility (Elevated)")

    support_20d, resistance_20d = round(float(m["low"].tail(20).min()), 2), round(float(m["high"].tail(20).max()), 2)
    high_52w, low_52w = round(float(m["high"].tail(252).max()), 2), round(float(m["low"].tail(252).min()), 2)
    dist_52w_high_pct = round(((latest_close - high_52w) / high_52w) * 100, 2)

    conditions = [
        {"signal": "Bullish MA Alignment" if (s20 > s50 and latest_close > s20) else ("Bearish MA Alignment" if (s20 < s50 and latest_close < s20) else "Mixed MA Zone"), "type": "bullish" if (s20 > s50 and latest_close > s20) else ("bearish" if (s20 < s50 and latest_close < s20) else "neutral"), "detail": f"Price {currency_sym}{latest_close:,.2f} vs SMA 20 ({currency_sym}{s20:,.2f}) & SMA 50 ({currency_sym}{s50:,.2f})."},
        {"signal": "RSI Overbought" if r14 >= 70 else ("RSI Oversold" if r14 <= 30 else "RSI Healthy Range"), "type": "warning" if r14 >= 70 else ("bullish" if r14 <= 30 else "neutral"), "detail": f"14-day RSI is {r14:.2f}."},
        {"signal": "MACD Bullish Crossover" if m_hist > 0 else "MACD Bearish Crossover", "type": "bullish" if m_hist > 0 else "bearish", "detail": f"MACD {m_val:.2f} vs Signal {m_sig:.2f} (Hist: {m_hist:+.2f})."},
        {"signal": "Golden Cross (SMA 50 > 200)" if s50 > s200 else "Death Cross (SMA 50 < 200)", "type": "bullish" if s50 > s200 else "bearish", "detail": f"SMA 50 ({currency_sym}{s50:,.2f}) vs SMA 200 ({currency_sym}{s200:,.2f})."},
    ]

    chart_df = pd.DataFrame({
        "date": hist.index.strftime("%Y-%m-%d"), "close": m["close"].round(2),
        "sma20": m["sma20"].round(2), "sma50": m["sma50"].round(2),
        "ema12": m["ema12"].round(2), "ema26": m["ema26"].round(2),
        "bbUpper": m["bb_upper"].round(2), "bbLower": m["bb_lower"].round(2), "rsi14": m["rsi14"].round(2),
        "macd": m["macd_line"].round(2), "signal": m["signal_line"].round(2), "histogram": m["macd_hist"].round(2),
        "predictedPrice": None, "upperCone": None, "lowerCone": None,
    }).tail(90).replace({np.nan: None})


    chart_records = chart_df.to_dict(orient="records")
    if chart_records:
        chart_records[-1]["predictedPrice"] = round(latest_close, 2)
        chart_records[-1]["upperCone"] = round(latest_close, 2)
        chart_records[-1]["lowerCone"] = round(latest_close, 2)

    daily_drift, daily_vol = m["daily_drift"], m["daily_vol"]
    future_dates = pd.bdate_range(start=hist.index[-1] + pd.Timedelta(days=1), periods=21)
    pred_1w = round(latest_close * ((1.0 + daily_drift) ** 5), 2)
    pred_1m = round(latest_close * ((1.0 + daily_drift) ** 21), 2)

    for step_idx, f_dt in enumerate(future_dates, start=1):
        mid_p = latest_close * ((1.0 + daily_drift) ** step_idx)
        band = latest_close * daily_vol * np.sqrt(step_idx)
        suffix = " (1W)" if step_idx == 5 else (" (1M)" if step_idx == 21 else "")
        chart_records.append({
            "date": f_dt.strftime("%Y-%m-%d") + suffix,
            "close": None, "sma20": None, "sma50": None, "bbUpper": None, "bbLower": None,
            "rsi14": None, "macd": None, "signal": None, "histogram": None,
            "predictedPrice": round(mid_p, 2), "upperCone": round(mid_p + band, 2), "lowerCone": round(max(0.01, mid_p - band), 2),
        })

    try:
        company_name = t.info.get("longName") or symbol
    except Exception:
        company_name = symbol

    bullet_explanations = {
        "1_historical_price_trend": f"{company_name} closed at {currency_sym}{latest_close:,.2f} ({daily_change_pct:+.2f}% daily), moving {ret20 * 100:+.2f}% (20d) and {ret50 * 100:+.2f}% (50d).",
        "2_simple_moving_average": f"SMA 20 is {currency_sym}{s20:,.2f}, SMA 50 is {currency_sym}{s50:,.2f}, and SMA 200 is {currency_sym}{s200:,.2f} ({'Golden Cross' if s50 > s200 else 'Death Cross'}).",
        "3_exponential_moving_average": f"EMA 12 ({currency_sym}{e12:,.2f}) is {'above' if e12 > e26 else 'below'} EMA 26 ({currency_sym}{e26:,.2f}) by {((e12 - e26) / e26) * 100:+.2f}%.",
        "4_relative_strength_index": f"14-day RSI is {r14:.2f} ({momentum_regime}).",
        "5_macd_analysis": f"MACD ({m_val:.2f}) vs Signal ({m_sig:.2f}) shows histogram {m_hist:+.2f} ({'bullish' if m_hist > 0 else 'bearish'} momentum).",
        "6_historical_volatility": f"Annualized 20-day volatility is {ann_vol_pct}% ({volatility_regime}) with 14-day ATR of {currency_sym}{atr_val:,.2f}.",
        "7_ml_1w_to_1m_trajectory": f"Random Forest '{predicted_regime}' ({confidence}% confidence) projects 1-Week target {currency_sym}{pred_1w:,.2f} and 1-Month target {currency_sym}{pred_1m:,.2f} within ±1σ bands.",
        "8_technical_conditions_summary": f"ML Trend Classifier predicts '{predicted_regime}' ({confidence}% confidence) with Technical Strength Score {strength_score}/100.",
    }

    return {
        "ticker": symbol, "company_name": company_name, "market": market_label, "currency": currency_sym, "disclaimer": DISCLAIMER_TEXT,
        "ml_trend_assessment": {"trend_regime": predicted_regime, "confidence_pct": confidence, "class_probabilities": class_probabilities, "model_used": "Random Forest Classifier (99.38% Test Accuracy)", "technical_strength_score": strength_score},
        "price_summary": {"latest_close": round(latest_close, 2), "daily_change_pct": daily_change_pct, "return_20d_pct": round(ret20 * 100, 2), "return_50d_pct": round(ret50 * 100, 2), "support_20d": support_20d, "resistance_20d": resistance_20d, "high_52w": high_52w, "low_52w": low_52w, "dist_from_52w_high_pct": dist_52w_high_pct, "predicted_1w_price": pred_1w, "predicted_1m_price": pred_1m},
        "indicators": {"sma_20": round(s20, 2), "sma_50": round(s50, 2), "sma_200": round(s200, 2), "ema_12": round(e12, 2), "ema_26": round(e26, 2), "rsi_14": round(r14, 2), "momentum_regime": momentum_regime, "macd_line": round(m_val, 2), "macd_signal": round(m_sig, 2), "macd_histogram": round(m_hist, 2), "annualized_volatility_pct": ann_vol_pct, "volatility_regime": volatility_regime, "atr_14": round(atr_val, 2), "volume_ratio_20d": round(vol_ratio, 2)},
        "technical_conditions": conditions, "chart_series": chart_records, "detailed_explanations": bullet_explanations,
    }
def run_watchlist_technical_overlay(tickers: list, watchlist_name: str = "Watchlist") -> dict:
    clean_tickers = []
    for tk in tickers:
        s = str(tk).strip().upper()
        if s and s not in clean_tickers:
            clean_tickers.append(s)
    if not clean_tickers:
        raise ValueError("Selected watchlist has no stocks to overlay.")

    stock_models = {}
    stock_summaries = []
    hist_frames = {}

    for sym in clean_tickers[:8]:
        t = yf.Ticker(sym)
        hist = t.history(period="2y", auto_adjust=True)
        if hist is None or hist.empty or len(hist) < 60:
            continue
        hist = hist.dropna(subset=["Open", "High", "Low", "Close", "Volume"]).copy()
        m = _compute_stock_ml_trajectory(hist)
        stock_models[sym] = m

        sub_close = m["close"].tail(65)
        base_price = float(sub_close.iloc[0])
        norm_series = ((sub_close / base_price) * 100.0).round(2)
        norm_series.index = norm_series.index.strftime("%Y-%m-%d")
        hist_frames[sym] = norm_series

        cur = "₹" if sym.endswith((".NS", ".BO")) else "$"
        latest_c = m["latest_close"]
        pred_1w = round(latest_c * ((1.0 + m["daily_drift"]) ** 5), 2)
        pred_1m = round(latest_c * ((1.0 + m["daily_drift"]) ** 21), 2)
        change_1m_pct = round(((pred_1m - latest_c) / latest_c) * 100, 2)

        stock_summaries.append({
            "ticker": sym,
            "currency": cur,
            "latest_close": round(latest_c, 2),
            "trend_regime": m["predicted_regime"],
            "confidence_pct": m["confidence"],
            "rsi_14": round(m["r14"], 2),
            "sma_20": round(m["s20"], 2),
            "sma_50": round(m["s50"], 2),
            "predicted_1w": pred_1w,
            "predicted_1m": pred_1m,
            "projected_1m_pct": change_1m_pct,
        })

    if not hist_frames:
        raise ValueError("Could not retrieve historical data for the stocks in this watchlist.")

    combined_df = pd.DataFrame(hist_frames).ffill().bfill()
    chart_records = []
    for dt_str, row in combined_df.iterrows():
        rec = {"date": dt_str}
        for sym in stock_models:
            rec[sym] = round(float(row[sym]), 2)
            rec[f"{sym}_pred"] = None
        chart_records.append(rec)

    last_norm = {}
    if chart_records:
        for sym in stock_models:
            last_norm[sym] = chart_records[-1][sym]
            chart_records[-1][f"{sym}_pred"] = last_norm[sym]

    last_dt = max(m["close"].index[-1] for m in stock_models.values())
    future_dates = pd.bdate_range(start=last_dt + pd.Timedelta(days=1), periods=21)

    for step_idx, f_dt in enumerate(future_dates, start=1):
        suffix = " (1W)" if step_idx == 5 else (" (1M)" if step_idx == 21 else "")
        rec = {"date": f_dt.strftime("%Y-%m-%d") + suffix}
        for sym, m in stock_models.items():
            rec[sym] = None
            proj_norm = last_norm[sym] * ((1.0 + m["daily_drift"]) ** step_idx)
            rec[f"{sym}_pred"] = round(proj_norm, 2)
        chart_records.append(rec)

    return {
        "watchlist_name": watchlist_name,
        "tickers": list(stock_models.keys()),
        "stocks_summary": stock_summaries,
        "chart_series": chart_records,
        "disclaimer": DISCLAIMER_TEXT,
    }
