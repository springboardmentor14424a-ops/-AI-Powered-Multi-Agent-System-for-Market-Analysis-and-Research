import json
from datetime import datetime, timezone
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from . import market_data

MODEL_PATH = Path(__file__).resolve().parents[2] / "ml" / "models" / "fundamental_model.joblib"
METRICS_PATH = Path(__file__).resolve().parents[2] / "ml" / "models" / "metrics.json"

_model = None
_model_meta = None

# Lightweight peer groups for instant peer comparison
PEER_GROUPS = {
    "AAPL": ["MSFT", "GOOGL", "META"],
    "MSFT": ["AAPL", "GOOGL", "ORCL"],
    "GOOGL": ["MSFT", "META", "AMZN"],
    "AMZN": ["WMT", "GOOGL", "MSFT"],
    "NVDA": ["AMD", "INTC", "QCOM"],
    "TCS.NS": ["INFY.NS", "WIPRO.NS", "HCLTECH.NS"],
    "INFY.NS": ["TCS.NS", "WIPRO.NS", "HCLTECH.NS"],
    "RELIANCE.NS": ["ONGC.NS", "NTPC.NS", "LT.NS"],
}


def _load_model():
    global _model, _model_meta
    if _model is None and MODEL_PATH.exists():
        _model = joblib.load(MODEL_PATH)
    if _model_meta is None and METRICS_PATH.exists():
        _model_meta = json.loads(METRICS_PATH.read_text())
    return _model, _model_meta


def _safe_div(num, den):
    if num is None or den is None or den == 0:
        return None
    val = num / den
    if np.isnan(val) or np.isinf(val):
        return None
    return round(float(val), 4)


def _row_map(table: dict) -> dict[str, list]:
    return {r["item"]: r["values"] for r in table.get("rows", [])}


def _latest_and_prev(values: list | None):
    if not values:
        return None, None
    valid = [v for v in values if v is not None]
    if not valid:
        return None, None
    latest = valid[0]
    prev = valid[1] if len(valid) > 1 else None
    return latest, prev


def _pct_growth(curr, prev):
    if curr is None or prev is None or prev == 0:
        return None
    return round(float((curr - prev) / abs(prev)), 4)


def analyze_fundamentals(ticker: str, market: str) -> dict:
    profile_data = market_data.fetch_profile(ticker, market)
    fin_data = market_data.fetch_financials(ticker, market)

    symbol = profile_data["symbol"]
    p = profile_data["profile"]
    inc = _row_map(fin_data["income_statement"])
    bal = _row_map(fin_data["balance_sheet"])
    periods = fin_data["income_statement"].get("periods", [])

    missing_flags = list(fin_data.get("notes", []))

    rev_series = inc.get("Total Revenue")
    if not rev_series or all(v is None for v in rev_series):
        rev_series = inc.get("Operating Revenue")

    rev_curr, rev_prev = _latest_and_prev(rev_series)
    gp_curr, _ = _latest_and_prev(inc.get("Gross Profit"))
    op_curr, _ = _latest_and_prev(inc.get("Operating Income"))
    ni_curr, ni_prev = _latest_and_prev(inc.get("Net Income"))
    assets_curr, _ = _latest_and_prev(bal.get("Total Assets"))
    debt_curr, _ = _latest_and_prev(bal.get("Total Debt"))
    eq_curr, _ = _latest_and_prev(bal.get("Stockholders Equity"))
    cash_curr, _ = _latest_and_prev(bal.get("Cash And Cash Equivalents"))

    # Core calculations
    revenue_growth = _pct_growth(rev_curr, rev_prev)
    earnings_growth = _pct_growth(ni_curr, ni_prev)
    gross_margin = _safe_div(gp_curr, rev_curr)
    operating_margin = _safe_div(op_curr, rev_curr)
    net_margin = _safe_div(ni_curr, rev_curr)
    debt_to_equity = _safe_div(debt_curr, eq_curr)
    roe_calc = _safe_div(ni_curr, eq_curr)
    asset_turnover = _safe_div(rev_curr, assets_curr)

    pe_ratio = p.get("trailing_pe")
    pb_ratio = p.get("price_to_book")
    roe = roe_calc if roe_calc is not None else p.get("return_on_equity")

    # Flag missing or inconsistent data
    checks = {
        "Total Revenue": rev_curr,
        "Net Income": ni_curr,
        "Total Debt": debt_curr,
        "Stockholders Equity": eq_curr,
        "P/E Ratio": pe_ratio,
        "P/B Ratio": pb_ratio,
    }
    for label, val in checks.items():
        if val is None:
            missing_flags.append(f"{label} is unavailable from Yahoo Finance.")
    if eq_curr is not None and eq_curr < 0:
        missing_flags.append("Negative stockholders' equity detected; ROE and Debt-to-Equity may be distorted.")

    # Historical comparison (up to 4 annual periods)
    historical = []
    rev_list = rev_series or []
    ni_list = inc.get("Net Income", [])
    for i, per in enumerate(periods[:4]):
        r_val = rev_list[i] if i < len(rev_list) else None
        n_val = ni_list[i] if i < len(ni_list) else None
        historical.append({
            "period": per,
            "revenue": r_val,
            "net_income": n_val,
            "net_margin": _safe_div(n_val, r_val),
        })

    # ML Model Prediction (Next-Year Earnings Outlook)
    ml_outlook = {"available": False}
    model, meta = _load_model()
    if model is not None:
        feature_row = pd.DataFrame([{
            "revenue_growth": revenue_growth,
            "earnings_growth": earnings_growth,
            "gross_margin": gross_margin,
            "operating_margin": operating_margin,
            "net_margin": net_margin,
            "debt_to_equity": debt_to_equity,
            "roe": roe,
            "asset_turnover": asset_turnover,
        }])
        pred = int(model.predict(feature_row)[0])
        prob = float(model.predict_proba(feature_row)[0][1]) if hasattr(model, "predict_proba") else None
        ml_outlook = {
            "available": True,
            "model_name": meta.get("best_model", "Random Forest") if meta else "Random Forest",
            "test_accuracy": meta.get("test_accuracy") if meta else None,
            "prediction": "Earnings Growth Likely" if pred == 1 else "Earnings Slowdown Risk",
            "growth_probability": round(prob, 4) if prob is not None else None,
        }

    # Peer Comparison
    peers = []
    for peer_sym in PEER_GROUPS.get(symbol, []):
        try:
            peer_market = "NSE" if peer_sym.endswith(".NS") else "NASDAQ"
            pp = market_data.fetch_profile(peer_sym, peer_market)["profile"]
            peers.append({
                "symbol": peer_sym,
                "name": pp.get("name"),
                "market_cap": pp.get("market_cap"),
                "pe": pp.get("trailing_pe"),
                "pb": pp.get("price_to_book"),
                "roe": pp.get("return_on_equity"),
            })
        except Exception:
            continue

    # Plain-language Agent Summary
    summary_parts = []
    if revenue_growth is not None:
        summary_parts.append(f"Revenue changed by {revenue_growth * 100:+.1f}% year-over-year.")
    if earnings_growth is not None:
        summary_parts.append(f"Net income changed by {earnings_growth * 100:+.1f}%.")
    if net_margin is not None:
        summary_parts.append(f"Net profit margin stands at {net_margin * 100:.1f}%.")
    if debt_to_equity is not None:
        stance = "conservative" if debt_to_equity < 1 else "leveraged"
        summary_parts.append(f"Debt-to-Equity is {debt_to_equity:.2f} ({stance} balance sheet).")
    if ml_outlook.get("available"):
        summary_parts.append(
            f"ML Model ({ml_outlook['model_name']}) signals: {ml_outlook['prediction']}."
        )

    return {
        "ticker": ticker.strip().upper(),
        "symbol": symbol,
        "market": market,
        "company_name": p.get("name"),
        "sector": p.get("sector"),
        "currency": fin_data.get("currency") or p.get("currency"),
        "analyzed_at": datetime.now(timezone.utc),
        "revenue_and_earnings": {
            "latest_revenue": rev_curr,
            "revenue_growth": revenue_growth,
            "latest_net_income": ni_curr,
            "earnings_growth": earnings_growth,
        },
        "profitability": {
            "gross_margin": gross_margin,
            "operating_margin": operating_margin,
            "net_margin": net_margin,
            "roe": roe,
        },
        "debt_and_stability": {
            "total_debt": debt_curr,
            "cash_and_equivalents": cash_curr,
            "stockholders_equity": eq_curr,
            "debt_to_equity": debt_to_equity,
            "asset_turnover": asset_turnover,
        },
        "valuation_ratios": {
            "pe_ratio": round(float(pe_ratio), 2) if pe_ratio is not None else None,
            "pb_ratio": round(float(pb_ratio), 2) if pb_ratio is not None else None,
            "roe": roe,
        },
        "ml_outlook": ml_outlook,
        "historical_performance": historical,
        "peer_comparison": peers,
        "data_quality_flags": missing_flags,
        "summary": " ".join(summary_parts) or "Limited financial data available for full fundamental analysis.",
    }