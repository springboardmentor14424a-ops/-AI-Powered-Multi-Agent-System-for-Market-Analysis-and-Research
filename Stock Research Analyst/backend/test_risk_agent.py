"""
Module 6 Verification Suite: Risk Analysis Agent
Verifies:
1. Historical volatility & downside tail metrics (20D/60D vol, downside dev, VaR/CVaR).
2. Maximum drawdown calculation (exact peak-to-trough depth, recovery date, episodes).
3. Financial & sector risk identification.
4. Cross-agent conflict detection (including Positive Technicals vs. Declining Profitability).
5. Missing or outdated data detection.
6. Opposite-to-ML-forecast alternative scenarios (both Bullish->Bearish and Bearish->Bullish).
7. End-to-end FastAPI route execution on live equities (AAPL, STLA, RELIANCE.NS).
"""
import asyncio
import sys
from pathlib import Path

import numpy as np
import pandas as pd

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import httpx
from main import app
from database.connection import get_db
from services.risk_analysis import (
    audit_missing_and_outdated_info,
    build_alternative_scenarios,
    compute_drawdown_analysis,
    compute_historical_volatility_analysis,
    detect_cross_agent_conflicts,
    identify_financial_and_sector_risks,
)


def test_drawdown_and_volatility_math():
    dates = pd.date_range("2026-01-01", periods=30, freq="B")
    closes = np.array([
        100, 105, 110, 120, 112, 102, 96, 84, 80, 88,
        95, 104, 112, 125, 122, 118, 126, 124, 127, 129,
        125, 123, 128, 130, 129, 131, 132, 130, 133, 135,
    ], dtype=float)
    df = pd.DataFrame({
        "Date": dates,
        "Open": closes,
        "High": closes * 1.01,
        "Low": closes * 0.99,
        "Close": closes,
        "Volume": np.full(30, 100000),
        "Vol_Short_Ann_Pct": np.full(30, 28.5),
        "Vol_Long_Ann_Pct": np.full(30, 24.0),
    })

    dd = compute_drawdown_analysis(df)
    assert abs(dd["max_drawdown_pct"] - (-33.33)) < 0.05, f"Expected -33.33%, got {dd['max_drawdown_pct']}"
    assert dd["peak_price"] == 120.0
    assert dd["trough_price"] == 80.0
    assert dd["recovered"] is True
    assert len(dd["underwater_series"]) >= 10

    vol = compute_historical_volatility_analysis(
        df, df, {"rolling_short_ann_pct": 28.5, "rolling_60d_ann_pct": 24.0, "atr_pct_of_price": 2.1}
    )
    assert vol["period_ann_vol_pct"] > 0
    assert vol["var_95_daily_pct"] < 0
    assert vol["cvar_95_daily_pct"] <= vol["var_95_daily_pct"]
    print(f"[PASS] Volatility & Max Drawdown Unit Checks (MDD={dd['max_drawdown_pct']}%, CVaR={vol['cvar_95_daily_pct']}%)")


def test_conflicts_financial_risks_and_stale_data():
    fundamental = {
        "revenue_and_earnings_analysis": {
            "fiscal_period": "2024-03-31",
            "revenue_yoy_growth_pct": -11.5,
            "earnings_yoy_growth_pct": -28.0,
            "free_cash_flow": -500_000_000,
            "net_income": -120_000_000,
        },
        "profitability_analysis": {
            "profitability_range": "Not Profitable",
            "net_profit_margin_pct": -4.2,
            "roe_pct": -8.5,
        },
        "debt_and_financial_stability_analysis": {
            "debt_to_equity_ratio": 1.85,
            "financial_stability_score": 38.0,
            "stability_category": "Elevated Debt Risk (High Leverage)",
            "cash_to_debt_ratio": 0.18,
            "solvency_buffer_pct": 22.0,
        },
        "financial_ratios_calculation": {"pe_ratio": None},
        "peer_comparison": {"comparable_peers_count": 0, "comparison_status": "No comparable peer data."},
        "missing_or_inconsistent_financial_info": {
            "data_completeness_pct": 62.0,
            "missing_fields": ["financials.cash_flows"],
            "inconsistencies_detected": [],
        },
    }
    tech_conditions = {
        "overall_signal": "Upward Trend",
        "signal_counts": {"bullish": 4, "bearish": 0, "neutral_or_alert": 1, "total_evaluated": 5},
    }
    ml_forecast_bull = {
        "available": True,
        "horizon_days": 5,
        "horizon_label": "1 Week (5 Trading Days)",
        "horizon_short": "1 Week",
        "base_close": 100.0,
        "predicted_target_close": 104.2,
        "predicted_change_pct": 4.2,
        "lower_target_close": 96.0,
        "upper_target_close": 112.0,
        "points": [{"step": k, "date": f"2026-12-1{k}", "predicted_close": 100.0 + k * 0.8} for k in range(1, 6)],
    }
    news = {
        "total_articles": 12,
        "overall_sentiment": {"label": "Negative", "score": -14.0, "counts": {"positive": 1, "neutral": 6, "negative": 5}},
        "event_counts": {"regulatory": 2, "acquisitions": 1},
        "conflicting_reports": {"conflict_detected": True, "severity": "High", "positive_count": 1, "negative_count": 5, "summary": "Conflicting headlines"},
        "uncertain_information": {"uncertain_count": 2},
    }

    fin_sec = identify_financial_and_sector_risks(fundamental, news, "Technology", "Software")
    assert fin_sec["financial_risk_tier"] == "High"
    assert len(fin_sec["financial_risks"]) >= 4
    assert any("Regulatory" in r["title"] for r in fin_sec["sector_risks"])

    conflicts = detect_cross_agent_conflicts(fundamental, tech_conditions, ml_forecast_bull, news)
    assert conflicts["conflicts_detected"] is True
    assert any(c["pair"] == "Technical Analysis vs. Fundamental Analysis" for c in conflicts["conflicts"])
    assert conflicts["agreement_score_pct"] < 80.0

    # Test opposite scenarios for BOTH Bullish ML Forecast AND Bearish ML Forecast
    df_stub = pd.DataFrame({
        "Date": pd.date_range("2020-01-01", periods=10, freq="B"),
        "Close": np.full(10, 100.0),
    })
    vol_stub = {"vol_20d_ann_pct": 30.0, "period_ann_vol_pct": 30.0}
    dd_stub = {"max_drawdown_pct": -25.0}

    alt_opp_bear = build_alternative_scenarios(df_stub, ml_forecast_bull, vol_stub, dd_stub, fin_sec)
    assert alt_opp_bear["opposite_scenario"]["direction"] == "Bearish"
    assert alt_opp_bear["opposite_scenario"]["expected_change_pct"] < 0
    assert alt_opp_bear["opposite_scenario"]["target_close"] < 100.0
    assert len(alt_opp_bear["trajectory_points"]) == 5

    ml_forecast_bear = dict(ml_forecast_bull, predicted_target_close=95.5, predicted_change_pct=-4.5)
    alt_opp_bull = build_alternative_scenarios(df_stub, ml_forecast_bear, vol_stub, dd_stub, fin_sec)
    assert alt_opp_bull["opposite_scenario"]["direction"] == "Bullish"
    assert alt_opp_bull["opposite_scenario"]["expected_change_pct"] > 0
    assert alt_opp_bull["opposite_scenario"]["target_close"] > 100.0

    stale_audit = audit_missing_and_outdated_info(
        df_stub,
        {"ticker": "TEST.NS", "data_source": "Preprocessed Archive Dataset (Fallback)"},
        {"missing_values_imputed": 1, "duplicates_removed": 0},
        fundamental,
        news,
        None,
        None,
    )
    assert stale_audit["outdated_count"] >= 2
    assert stale_audit["missing_count"] >= 2
    assert stale_audit["reliability_score"] < 70.0
    print("[PASS] Conflict Detection, Financial/Sector Risk, Stale Audit & Opposite Scenario Unit Checks")


async def _dummy_db():
    yield None


async def test_live_risk_agent_api():
    app.dependency_overrides[get_db] = _dummy_db
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            for sym, mkt in [("AAPL", "NASDAQ"), ("STLA", "NYSE"), ("RELIANCE.NS", "NSE")]:
                resp = await client.get(f"/api/agent/risk/{sym}", params={"market": mkt, "period": "1y"}, timeout=45.0)
                assert resp.status_code == 200, f"{sym} returned {resp.status_code}: {resp.text}"
                data = resp.json()
                assert data["ticker"] == sym
                assert 0 <= data["overall_risk"]["composite_risk_score"] <= 100
                assert data["maximum_drawdown"]["max_drawdown_pct"] <= 0
                assert data["historical_volatility"]["vol_20d_ann_pct"] > 0
                assert "opposite_scenario" in data["alternative_scenarios"]
                ml_chg = data["alternative_scenarios"]["ml_baseline"]["expected_change_pct"]
                opp_chg = data["alternative_scenarios"]["opposite_scenario"]["expected_change_pct"]
                assert (ml_chg >= 0 and opp_chg < 0) or (ml_chg < 0 and opp_chg > 0)
                print(
                    f"[PASS] Live API /api/agent/risk/{sym}: Risk={data['overall_risk']['risk_level']} "
                    f"({data['overall_risk']['composite_risk_score']}/100), MaxDD={data['maximum_drawdown']['max_drawdown_pct']}%, "
                    f"ML={ml_chg:+.2f}% vs Opp={opp_chg:+.2f}%, Conflicts={data['conflicting_findings']['conflict_count']}"
                )
    finally:
        app.dependency_overrides.clear()


if __name__ == "__main__":
    test_drawdown_and_volatility_math()
    test_conflicts_financial_risks_and_stale_data()
    asyncio.run(test_live_risk_agent_api())
    print("\nALL MODULE 6 RISK AGENT VERIFICATION CHECKS PASSED!")
