import os
import datetime
import joblib
import numpy as np
import pandas as pd
import yfinance as yf

from ml.fundamental_analysis.analysis import run_fundamental_analysis
from ml.technical_analysis.analysis import run_technical_analysis
from ml.sentiment_analysis.analysis import run_sentiment_analysis

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "models", "risk_agent_model.joblib")
risk_model = joblib.load(MODEL_PATH)

FEATURE_COLS = ["ann_vol", "beta", "max_dd", "var_95", "cvar_95", "sharpe", "sortino"]


def run_risk_analysis(ticker: str) -> dict:
    symbol = ticker.strip().upper()
    is_india = symbol.endswith((".NS", ".BO"))
    market_label = "Indian (NSE)" if is_india else "US"
    currency_sym = "₹" if is_india else "$"
    bench_symbol = "^NSEI" if is_india else "^GSPC"
    bench_name = "Nifty 50 (^NSEI)" if is_india else "S&P 500 (^GSPC)"

    t = yf.Ticker(symbol)
    hist = t.history(period="2y", auto_adjust=True)
    if hist is None or hist.empty or len(hist) < 90:
        raise ValueError(f"Insufficient price history for risk analysis on '{symbol}'.")

    close = hist["Close"].dropna()
    ret = close.pct_change().dropna()
    win_price = close.tail(252)
    win_ret = ret.tail(252)

    bench_hist = yf.Ticker(bench_symbol).history(period="2y", auto_adjust=True)["Close"].pct_change().dropna()
    aligned = pd.concat([win_ret, bench_hist], axis=1, join="inner").dropna()
    if len(aligned) >= 60:
        s_ret = aligned.iloc[:, 0]
        b_ret = aligned.iloc[:, 1]
        b_var = float(b_ret.var())
        beta = float(s_ret.cov(b_ret)) / b_var if b_var > 0 else 1.0
    else:
        beta = 1.0

    ann_vol = float(win_ret.std() * np.sqrt(252))
    vol_20d = float(ret.tail(20).std() * np.sqrt(252))
    vol_60d = float(ret.tail(60).std() * np.sqrt(252))

    cum_max = win_price.cummax()
    dd_series = (win_price - cum_max) / cum_max
    max_dd = float(dd_series.min())
    curr_dd = float(dd_series.iloc[-1])

    var_95 = float(np.percentile(win_ret, 5))
    cvar_95 = float(win_ret[win_ret <= var_95].mean())
    ann_ret = float(win_ret.mean() * 252)
    sharpe = float((ann_ret - 0.05) / ann_vol) if ann_vol > 0 else 0.0
    downside = win_ret[win_ret < 0]
    down_std = float(downside.std() * np.sqrt(252)) if len(downside) > 5 else ann_vol
    sortino = float((ann_ret - 0.05) / down_std) if down_std > 0 else 0.0

    live_features = pd.DataFrame([{
        "ann_vol": ann_vol, "beta": beta, "max_dd": max_dd,
        "var_95": var_95, "cvar_95": cvar_95, "sharpe": sharpe, "sortino": sortino,
    }])[FEATURE_COLS]

    predicted_risk = str(risk_model.predict(live_features).item())
    proba_arr = risk_model.predict_proba(live_features).ravel()
    confidence = round(float(np.max(proba_arr)) * 100, 2)
    class_probabilities = {str(c): round(float(p) * 100, 2) for c, p in zip(risk_model.classes_, proba_arr)}

    
    vol_pts = min(40.0, (ann_vol / 0.50) * 40.0)
    dd_pts = min(35.0, (abs(max_dd) / 0.40) * 35.0)
    beta_pts = min(25.0, max(0.0, (beta / 1.8) * 25.0))
    risk_score = round(vol_pts + dd_pts + beta_pts, 1)

    

    latest_price = float(win_price.iloc[-1])
    sigma_90d = ann_vol * np.sqrt(90.0 / 252.0)
    drift_90d = ann_ret * (90.0 / 252.0)
    scenarios = [
        {"scenario": "Bull Case (+1σ Upside)", "horizon": "90 Days", "projected_price": round(latest_price * (1 + drift_90d + sigma_90d), 2), "return_pct": round((drift_90d + sigma_90d) * 100, 2), "assumption": "Strong earnings momentum and volatility compression."},
        {"scenario": "Base Case (Expected Drift)", "horizon": "90 Days", "projected_price": round(latest_price * (1 + drift_90d), 2), "return_pct": round(drift_90d * 100, 2), "assumption": "Continuation of trailing 1-year annualized return trajectory."},
        {"scenario": "Bear Case (-1σ Stress Shock)", "horizon": "90 Days", "projected_price": round(latest_price * max(0.2, 1 + drift_90d - sigma_90d), 2), "return_pct": round((drift_90d - sigma_90d) * 100, 2), "assumption": "Macro pullback, sector multiple compression, or 1-sigma drawdown."},
    ]
    daily_vol = ann_vol / np.sqrt(252.0)
    daily_drift = ann_ret / 252.0
    future_dates = pd.bdate_range(start=win_price.index[-1] + pd.Timedelta(days=1), periods=60)
    scenario_chart_series = [{
        "date": str(win_price.index[-1])[:10] + " (Now)",
        "upturn": round(latest_price, 2),
        "oscillating": round(latest_price, 2),
        "downturn": round(latest_price, 2),
    }]
    for step_idx, f_dt in enumerate(future_dates, start=1):
        up_p = latest_price * (1.0 + max(0.0006, abs(daily_drift)) * step_idx + 0.65 * daily_vol * np.sqrt(step_idx))
        down_p = latest_price * max(0.25, 1.0 - max(0.0006, abs(daily_drift)) * step_idx - 0.65 * daily_vol * np.sqrt(step_idx))
        osc_wave = np.sin(step_idx * (2.0 * np.pi / 15.0)) * (latest_price * daily_vol * 1.8)
        osc_p = latest_price + osc_wave
        scenario_chart_series.append({
            "date": f_dt.strftime("%Y-%m-%d"),
            "upturn": round(up_p, 2),
            "oscillating": round(osc_p, 2),
            "downturn": round(down_p, 2),
        })

    # Cross-Agent Reliability & Conflict Audit (Fundamental vs Technical vs Sentiment)
    agent_stances = []
    missing_warnings = []
    last_date_str = str(win_price.index[-1])[:10]
    days_old = (datetime.date.today() - datetime.date.fromisoformat(last_date_str)).days
    if days_old > 4:
        missing_warnings.append(f"Latest market close ({last_date_str}) is {days_old} calendar days old (weekend/holiday or delayed feed).")

    fund_stance = tech_stance = sent_stance = "Unavailable"
    try:
        f_res = run_fundamental_analysis(symbol)
        f_tier = f_res["ml_profitability_assessment"]["profitability_range"]
        dte = f_res["debt_and_stability"]["debt_to_equity_ratio"]
        fund_stance = "Bullish" if "Highly" in f_tier else ("Bearish" if "Not / Low" in f_tier else "Neutral")
        agent_stances.append({"agent": "Fundamental Agent", "verdict": f_tier, "stance": fund_stance, "detail": f"Stability {f_res['debt_and_stability']['stability_score']}/100, D/E {dte}"})
        if f_res["data_quality"]["missing_count"] > 0:
            missing_warnings.append(f"Fundamental data had {f_res['data_quality']['missing_count']} missing field(s) imputed via sector medians.")
        if dte > 1.5:
            missing_warnings.append(f"Elevated financial leverage risk: Debt-to-Equity ratio is {dte}x.")
    except Exception:
        missing_warnings.append("Fundamental statement data unavailable for cross-agent check.")

    try:
        t_res = run_technical_analysis(symbol)
        t_tier = t_res["ml_trend_assessment"]["trend_regime"]
        tech_stance = "Bullish" if "Upward" in t_tier else ("Bearish" if "Downward" in t_tier else "Neutral")
        agent_stances.append({"agent": "Technical Agent", "verdict": t_tier, "stance": tech_stance, "detail": f"RSI {t_res['indicators']['rsi_14']}, Strength {t_res['ml_trend_assessment']['technical_strength_score']}/100"})
    except Exception:
        missing_warnings.append("Technical indicator feed unavailable for cross-agent check.")

    try:
        s_res = run_sentiment_analysis(symbol)
        s_tier = s_res["ml_sentiment_assessment"]["overall_sentiment"]
        sent_stance = "Bullish" if "Positive" in s_tier else ("Bearish" if "Negative" in s_tier else "Neutral")
        agent_stances.append({"agent": "Sentiment Agent", "verdict": s_tier, "stance": sent_stance, "detail": f"Net Score {s_res['ml_sentiment_assessment']['net_sentiment_score']:+.1f}/100 across {s_res['total_articles']} articles"})
        if s_res["breakdown"]["has_conflicting_reports"]:
            missing_warnings.append("News feed contains conflicting bullish and bearish media narratives.")
    except Exception:
        missing_warnings.append("Recent news articles unavailable for cross-agent check.")

    conflicts = []
    if fund_stance == "Bullish" and tech_stance == "Bearish":
        conflicts.append("Fundamental vs. Technical Conflict: Strong business profitability contrasts with a bearish short-term price trend.")
    if fund_stance == "Bearish" and tech_stance == "Bullish":
        conflicts.append("Technical vs. Fundamental Conflict: Price momentum is rising despite weak underlying profitability.")
    if sent_stance != "Unavailable" and tech_stance != "Unavailable" and sent_stance != tech_stance and "Neutral" not in (sent_stance, tech_stance):
        conflicts.append(f"Sentiment vs. Technical Divergence: News tone is {sent_stance} while price trend is {tech_stance}.")

    reliability_status = "Conflict / Divergence Flagged" if conflicts else ("Minor Data Caveats" if missing_warnings else "High Cross-Agent Consensus")

    rolling_vol_series = (ret.rolling(20).std() * np.sqrt(252) * 100).round(2)
    chart_df = pd.DataFrame({
        "date": win_price.index.strftime("%Y-%m-%d"),
        "drawdownPct": (dd_series * 100).round(2),
        "rollingVolPct": rolling_vol_series.reindex(win_price.index).ffill().bfill().round(2),
    }).tail(120)

    try:
        company_name = t.info.get("longName") or symbol
        sector = t.info.get("sector") or "General Equity"
    except Exception:
        company_name, sector = symbol, "General Equity"

    bullet_explanations = {
        "1_historical_volatility": f"{company_name} exhibits {ann_vol * 100:.2f}% annualized volatility (20D: {vol_20d * 100:.2f}%, 60D: {vol_60d * 100:.2f}%) with a Market Beta of {beta:.2f} vs. {bench_name}.",
        "2_maximum_drawdown": f"Worst 1-year peak-to-trough drawdown was {max_dd * 100:.2f}%, and the stock currently trades {curr_dd * 100:.2f}% from its 1-year peak.",
        "3_tail_risk_and_sharpe": f"Daily 95% Value-at-Risk (VaR) is {var_95 * 100:.2f}% (CVaR: {cvar_95 * 100:.2f}%), yielding a Sharpe Ratio of {sharpe:.2f} and Sortino Ratio of {sortino:.2f}.",
        "4_cross_agent_conflict_audit": conflicts[0] if conflicts else "Fundamental, Technical, and Sentiment agents show no major directional contradiction.",
        "5_data_freshness_and_limitations": (
            f"Detected {len(missing_warnings)} caveat(s): {missing_warnings} Historical volatility and VaR assume normal market liquidity and cannot guarantee future tail-event bounds."
            if missing_warnings
            else "All market feeds are up to date with zero missing fields; note that historical risk models cannot predict unprecedented black-swan shocks."
        ),
    }

    return {
        "ticker": symbol, "company_name": company_name, "market": market_label, "sector": sector, "currency": currency_sym, "benchmark": bench_name,
        "ml_risk_assessment": {"risk_regime": predicted_risk, "confidence_pct": confidence, "class_probabilities": class_probabilities, "model_used": "Random Forest Classifier (99.05% Test Accuracy)", "composite_risk_score": risk_score},
        "risk_metrics": {"annualized_volatility_pct": round(ann_vol * 100, 2), "volatility_20d_pct": round(vol_20d * 100, 2), "volatility_60d_pct": round(vol_60d * 100, 2), "market_beta": round(beta, 2), "max_drawdown_pct": round(max_dd * 100, 2), "current_drawdown_pct": round(curr_dd * 100, 2), "daily_var_95_pct": round(var_95 * 100, 2), "daily_cvar_95_pct": round(cvar_95 * 100, 2), "sharpe_ratio": round(sharpe, 2), "sortino_ratio": round(sortino, 2)},
        "cross_agent_audit": {"reliability_status": reliability_status, "agent_stances": agent_stances, "conflicts": conflicts, "data_warnings": missing_warnings},
        "scenarios": scenarios,
        "chart_series": chart_df.to_dict(orient="records"),
        "detailed_explanations": bullet_explanations,
        "scenarios": scenarios,
        "scenario_chart_series": scenario_chart_series,
        "chart_series": chart_df.to_dict(orient="records"),

    }
