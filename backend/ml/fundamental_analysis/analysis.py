import os
import joblib
import numpy as np
import pandas as pd
import yfinance as yf

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "models", "fundamental_agent_model.joblib")
SNAPSHOT_PATH = os.path.join(BASE_DIR, "models", "yfinance_fundamental_snapshot.csv")

model = joblib.load(MODEL_PATH)
snapshot_df = pd.read_csv(SNAPSHOT_PATH)

snapshot_df["market"] = np.where(
    snapshot_df["ticker"].str.endswith((".NS", ".BO")), "IN", "US"
)

SECTOR_ROE_MAP = snapshot_df.groupby("sector")["roe"].mean().to_dict()
MARKET_SECTOR_ROE_MAP = snapshot_df.groupby(["market", "sector"])["roe"].mean().to_dict()
DEFAULT_MEDIAN = snapshot_df.median(numeric_only=True).to_dict()

FEATURE_COLS = [
    "net_margin", "op_margin", "gross_margin", "roe", "roa",
    "rev_growth", "earn_growth", "debt_to_equity", "current_ratio",
    "pe_ratio", "pb_ratio", "roe_vs_peers"
]


def format_currency_compact(val, market: str) -> str:
    if val is None or pd.isna(val):
        return "N/A"
    if market == "IN":
        cr = val / 1e7
        if abs(cr) >= 1e5:
            return f"₹{cr / 1e5:.2f}L Cr"
        return f"₹{cr:,.2f} Cr"
    if abs(val) >= 1e9:
        return f"${val / 1e9:.2f}B"
    if abs(val) >= 1e6:
        return f"${val / 1e6:.2f}M"
    return f"${val:,.0f}"
def run_fundamental_analysis(ticker: str) -> dict:
    symbol = ticker.strip().upper()
    market = "IN" if symbol.endswith((".NS", ".BO")) else "US"
    market_label = "Indian (NSE)" if market == "IN" else "US"
    t = yf.Ticker(symbol)
    info = t.info

    if not info or "symbol" not in info:
        raise ValueError(f"Ticker '{symbol}' not found on Yahoo Finance.")

    missing_flags = []
    tracked_keys = [
        "profitMargins", "operatingMargins", "grossMargins", "returnOnEquity",
        "returnOnAssets", "revenueGrowth", "earningsGrowth", "debtToEquity",
        "currentRatio", "trailingPE", "priceToBook"
    ]

    def get_clean_val(yf_key: str, col_name: str) -> float:
        val = info.get(yf_key)
        if val is None or pd.isna(val):
            missing_flags.append(yf_key)
            return float(DEFAULT_MEDIAN.get(col_name, 0.0))
        return float(val)

    net_margin = get_clean_val("profitMargins", "net_margin")
    op_margin = get_clean_val("operatingMargins", "op_margin")
    gross_margin = get_clean_val("grossMargins", "gross_margin")
    roe = float(np.clip(get_clean_val("returnOnEquity", "roe"), -1.5, 1.5))
    roa = get_clean_val("returnOnAssets", "roa")
    rev_growth = get_clean_val("revenueGrowth", "rev_growth")
    earn_growth = get_clean_val("earningsGrowth", "earn_growth")
    debt_to_equity = float(np.clip(get_clean_val("debtToEquity", "debt_to_equity"), 0, 500))
    current_ratio = get_clean_val("currentRatio", "current_ratio")
    pe_ratio = float(np.clip(get_clean_val("trailingPE", "pe_ratio"), 0, 200))
    pb_ratio = get_clean_val("priceToBook", "pb_ratio")

    forward_pe = info.get("forwardPE")
    peg_ratio = info.get("pegRatio")
    total_debt = info.get("totalDebt")
    total_revenue = info.get("totalRevenue")
    net_income = info.get("netIncomeToCommon")

    stockholders_equity = None
    if total_debt is not None and debt_to_equity > 0:
        stockholders_equity = float(total_debt) / (debt_to_equity / 100.0)
    elif info.get("bookValue") and info.get("sharesOutstanding"):
        stockholders_equity = float(info["bookValue"]) * float(info["sharesOutstanding"])

    sector = info.get("sector", "Unknown")
    global_sector_roe = float(SECTOR_ROE_MAP.get(sector, snapshot_df["roe"].median()))
    roe_vs_peers = roe - global_sector_roe

    same_market_peers_df = snapshot_df[
        (snapshot_df["market"] == market)
        & (snapshot_df["sector"] == sector)
        & (snapshot_df["ticker"] != symbol)
    ].head(4)

    if same_market_peers_df.empty:
        same_market_peers_df = snapshot_df[
            (snapshot_df["sector"] == sector) & (snapshot_df["ticker"] != symbol)
        ].head(4)

    peer_rows = []
    for _, prow in same_market_peers_df.iterrows():
        peer_rows.append({
            "ticker": prow["ticker"],
            "pe_ratio": round(float(prow["pe_ratio"]), 2) if pd.notna(prow["pe_ratio"]) else None,
            "pb_ratio": round(float(prow["pb_ratio"]), 2) if pd.notna(prow["pb_ratio"]) else None,
            "roe_pct": round(float(prow["roe"]) * 100, 2) if pd.notna(prow["roe"]) else None,
            "net_margin_pct": round(float(prow["net_margin"]) * 100, 2) if pd.notna(prow["net_margin"]) else None,
        })

    same_market_sector_roe = float(
        MARKET_SECTOR_ROE_MAP.get((market, sector), global_sector_roe)
    )
    same_market_roe_diff = roe - same_market_sector_roe
    peer_averages = {
        "avg_pe_ratio": round(float(same_market_peers_df["pe_ratio"].mean()), 2) if not same_market_peers_df.empty else None,
        "avg_pb_ratio": round(float(same_market_peers_df["pb_ratio"].mean()), 2) if not same_market_peers_df.empty else None,
        "avg_roe_pct": round(same_market_sector_roe * 100, 2),
    }

    inc = t.income_stmt
    historical_table = []
    rev_curr = None
    rev_prev = None
    latest_fiscal_date = None

    if inc is not None and not inc.empty and "Total Revenue" in inc.index:
        cols = list(inc.columns)[:4]
        if len(cols) > 0:
            latest_fiscal_date = str(cols[0])[:10]
            if pd.notna(inc.loc["Total Revenue"].iloc[0]):
                rev_curr = float(inc.loc["Total Revenue"].iloc[0])
        if len(cols) > 1 and pd.notna(inc.loc["Total Revenue"].iloc[1]):
            rev_prev = float(inc.loc["Total Revenue"].iloc[1])

        for idx, col_date in enumerate(cols):
            r_val = float(inc.loc["Total Revenue"].iloc[idx]) if pd.notna(inc.loc["Total Revenue"].iloc[idx]) else None
            ni_val = (
                float(inc.loc["Net Income"].iloc[idx])
                if ("Net Income" in inc.index and pd.notna(inc.loc["Net Income"].iloc[idx]))
                else None
            )
            yoy_pct = None
            if idx + 1 < len(inc.columns) and r_val is not None:
                prev_r = inc.loc["Total Revenue"].iloc[idx + 1]
                if pd.notna(prev_r) and float(prev_r) != 0:
                    yoy_pct = round(((r_val - float(prev_r)) / float(prev_r)) * 100, 2)

            nm_pct = round((ni_val / r_val) * 100, 2) if (r_val and ni_val is not None) else None
            historical_table.append({
                "fiscal_date": str(col_date)[:10],
                "revenue": r_val,
                "revenue_formatted": format_currency_compact(r_val, market),
                "rev_yoy_pct": yoy_pct,
                "net_income": ni_val,
                "net_income_formatted": format_currency_compact(ni_val, market),
                "net_margin_pct": nm_pct,
            })

    annual_rev_growth = (
        round(((rev_curr - rev_prev) / rev_prev) * 100, 2)
        if (rev_curr is not None and rev_prev not in (None, 0))
        else round(rev_growth * 100, 2)
    )
    live_features = pd.DataFrame([{
        "net_margin": net_margin,
        "op_margin": op_margin,
        "gross_margin": gross_margin,
        "roe": roe,
        "roa": roa,
        "rev_growth": rev_growth,
        "earn_growth": earn_growth,
        "debt_to_equity": debt_to_equity,
        "current_ratio": current_ratio,
        "pe_ratio": pe_ratio,
        "pb_ratio": pb_ratio,
        "roe_vs_peers": roe_vs_peers,
    }])[FEATURE_COLS]

    predicted_range = str(model.predict(live_features)[0])
    proba_arr = model.predict_proba(live_features)[0]
    confidence = round(float(np.max(proba_arr)) * 100, 2)
    class_probabilities = {
        str(cls_name): round(float(prob) * 100, 2)
        for cls_name, prob in zip(model.classes_, proba_arr)
    }

    dte_ratio = round(debt_to_equity / 100.0, 2)
    dte_pts = max(0.0, 40.0 * (1.0 - min(dte_ratio, 2.5) / 2.5))
    cr_pts = min(30.0, (min(current_ratio, 2.5) / 2.0) * 30.0)
    prof_pts = 30.0 if (net_margin > 0.08 and pb_ratio > 0) else (15.0 if (net_margin > 0 and pb_ratio > 0) else 0.0)
    stability_score = round(dte_pts + cr_pts + prof_pts, 1)

    if pb_ratio < 0 or dte_ratio > 1.5:
        stability_status = "High Leverage / Negative Equity"
    elif current_ratio < 1.0 or net_margin < 0:
        stability_status = "Liquidity / Earnings Pressure"
    else:
        stability_status = "High Stability / Safe Leverage" if dte_ratio < 0.75 else "Moderate Leverage / Stable"

    if pb_ratio < 0 or net_margin <= 0:
        valuation_tier = "Distressed / Negative Earnings Multiple"
    elif pe_ratio < 18 and pb_ratio < 3.5:
        valuation_tier = "Undervalued / Attractive Multiple"
    elif pe_ratio <= 35:
        valuation_tier = "Fair Valuation (GARP)"
    else:
        valuation_tier = "Premium / Growth Multiple"

    completeness_pct = round(((len(tracked_keys) - len(missing_flags)) / len(tracked_keys)) * 100, 1)
    completeness_status = (
        "Complete Financial Data" if len(missing_flags) == 0
        else ("Moderate / Partial Data" if len(missing_flags) <= 3 else "Limited / Imputed Data")
    )

    company_name = info.get("longName", symbol)
    roe_note = " (median-imputed)" if "returnOnEquity" in missing_flags else ""
    dte_note = " (median-imputed)" if "debtToEquity" in missing_flags else ""
    pe_note = " (median-imputed)" if "trailingPE" in missing_flags else ""
    earn_note = " (median-imputed)" if "earningsGrowth" in missing_flags else ""

    liquidity_note = (
        "healthy short-term liquidity" if current_ratio >= 1.5
        else ("adequate short-term liquidity" if current_ratio >= 1.0 else "tight short-term liquidity")
    )

    bullet_explanations = {
        "1_revenue_and_earnings": (
            f"{company_name} posted {annual_rev_growth}% annual revenue growth "
            f"({round(rev_growth * 100, 2)}% latest quarterly YoY) and "
            f"{round(earn_growth * 100, 2)}% earnings growth{earn_note}."
        ),
        "2_profitability_analysis": (
            f"Classified as '{predicted_range}' ({confidence}% Random Forest confidence) with a "
            f"{round(net_margin * 100, 2)}% net margin, {round(op_margin * 100, 2)}% operating margin, "
            f"and {round(gross_margin * 100, 2)}% gross margin."
        ),
        "3_debt_and_stability": (
            f"Scored {stability_score}/100 on Financial Stability ({stability_status}) with a "
            f"debt-to-equity ratio of {dte_ratio}{dte_note} and current ratio of {round(current_ratio, 2)} ({liquidity_note})."
        ),
        "4_valuation_and_return_ratios": (
            f"Assessed as '{valuation_tier}' at {round(pe_ratio, 2)}x P/E{pe_note} and {round(pb_ratio, 2)}x P/B, "
            f"generating {round(roe * 100, 2)}% ROE{roe_note} and {round(roa * 100, 2)}% ROA."
        ),
        "5_historical_performance": (
            f"Annual revenue moved from {format_currency_compact(rev_prev, market)} to {format_currency_compact(rev_curr, market)} ({annual_rev_growth}% YoY)."
            if (rev_curr is not None and rev_prev is not None)
            else f"Multi-year income statement history is partially unavailable; latest quarterly revenue grew {round(rev_growth * 100, 2)}%."
        ),
        "6_peer_comparison": (
            f"Within the {market_label} {sector} sector (benchmarked against {', '.join([p['ticker'] for p in peer_rows])}), "
            f"its {round(roe * 100, 2)}% ROE compares to a peer average of {round(same_market_sector_roe * 100, 2)}% "
            f"({round(same_market_roe_diff * 100, 2):+.2f}% difference)."
        ),
        "7_missing_or_inconsistent_data": (
            f"Detected {len(missing_flags)} missing Yahoo Finance fields ({', '.join(missing_flags)}); safely imputed using dataset medians ({completeness_pct}% raw completeness)."
            if missing_flags
            else "100% financial statement completeness — all required metrics were retrieved cleanly with zero missing fields."
        ),
    }

    if predicted_range == "Highly Profitable" and stability_score >= 70:
        verdict_badge = "STRONG FUNDAMENTALS"
    elif predicted_range == "Not / Low Profitable" or stability_score < 45:
        verdict_badge = "WEAK FUNDAMENTALS / CAUTION"
    else:
        verdict_badge = "MODERATE / HOLD"

    overall_summary = (
        f"{company_name} ({symbol}) is classified as '{predicted_range}' ({confidence}% ML confidence) "
        f"with a Financial Stability Score of {stability_score}/100 ({stability_status}) and '{valuation_tier}' profile."
    )

    return {
        "ticker": symbol,
        "company_name": company_name,
        "market": market_label,
        "sector": sector,
        "industry": info.get("industry", "N/A"),
        "fiscal_period": latest_fiscal_date,
        "agent_verdict": {
            "verdict_badge": verdict_badge,
            "summary": overall_summary,
            "key_takeaways": list(bullet_explanations.values()),
        },
        "revenue_and_earnings": {
            "total_revenue": total_revenue,
            "total_revenue_formatted": format_currency_compact(total_revenue, market),
            "net_income": net_income,
            "net_income_formatted": format_currency_compact(net_income, market),
            "annual_revenue_growth_pct": annual_rev_growth,
            "quarterly_revenue_growth_pct": round(rev_growth * 100, 2),
            "earnings_growth_pct": round(earn_growth * 100, 2),
            "growth_badge": "Profitable & Growing" if (annual_rev_growth > 0 and net_margin > 0) else "Margin / Growth Pressure",
        },
        "ml_profitability_assessment": {
            "profitability_range": predicted_range,
            "confidence_pct": confidence,
            "class_probabilities": class_probabilities,
            "model_used": "Random Forest Classifier (90.48% Test Accuracy)",
            "net_margin_pct": round(net_margin * 100, 2),
            "operating_margin_pct": round(op_margin * 100, 2),
            "gross_margin_pct": round(gross_margin * 100, 2),
            "roe_pct": round(roe * 100, 2),
        },
        "debt_and_stability": {
            "stability_score": stability_score,
            "stability_status": stability_status,
            "debt_to_equity_ratio": dte_ratio,
            "current_ratio": round(current_ratio, 2),
            "total_debt_formatted": format_currency_compact(total_debt, market),
            "stockholders_equity_formatted": format_currency_compact(stockholders_equity, market),
        },
        "financial_ratios": {
            "valuation_tier": valuation_tier,
            "pe_ratio": round(pe_ratio, 2),
            "forward_pe": round(float(forward_pe), 2) if forward_pe is not None else None,
            "peg_ratio": round(float(peg_ratio), 2) if peg_ratio is not None else None,
            "pb_ratio": round(pb_ratio, 2),
            "roe_pct": round(roe * 100, 2),
            "roa_pct": round(roa * 100, 2),
        },
        "historical_performance": {
            "latest_fy_revenue": rev_curr,
            "previous_fy_revenue": rev_prev,
            "annual_revenue_growth_pct": annual_rev_growth,
            "yearly_table": historical_table,
        },
        "peer_comparison": {
            "market": market_label,
            "sector": sector,
            "peers_table": peer_rows,
            "peer_averages": peer_averages,
            "roe_difference_vs_peers_pct": round(same_market_roe_diff * 100, 2),
        },
        "data_quality": {
            "completeness_pct": completeness_pct,
            "completeness_status": completeness_status,
            "missing_count": len(missing_flags),
            "missing_data_flags": missing_flags,
        },
        "detailed_explanations": bullet_explanations,
        "summary_explanation": overall_summary,
    }
