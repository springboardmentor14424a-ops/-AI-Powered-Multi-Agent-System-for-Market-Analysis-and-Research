import os

os.environ["DISABLE_SQLALCHEMY_CEXT"] = "1"
os.environ["ENABLE_LIVE_FINANCE_API"] = "0"

from datetime import datetime, timedelta
from fastapi.testclient import TestClient
from app.main import app
from app.services.risk_analyzer import RiskAnalysisEngine
from app.services.agent_engine import RiskAgent


def test_catalog_risk_analysis():
    res = RiskAnalysisEngine.analyze(ticker="RELIANCE", market="NSE", period="6 Months")
    assert res["ticker"] == "RELIANCE"
    assert res["risk_rating"] in ["Low", "Moderate", "Elevated"]
    assert 15 <= res["risk_score"] <= 95

    vol = res["volatility_analysis"]
    assert vol["annualized_volatility_pct"] > 0
    assert vol["var_95_1day_pct"] > 0
    assert vol["downside_volatility_pct"] >= 0

    dd = res["drawdown_analysis"]
    assert dd["max_drawdown_pct"] <= 0
    assert len(dd["drawdown_series"]) > 20

    assert len(res["financial_and_sector_risks"]["financial_risks"]) >= 1
    assert len(res["financial_and_sector_risks"]["sector_risks"]) >= 1
    assert len(res["alternative_scenarios"]) == 3
    assert sum(s["probability_pct"] for s in res["alternative_scenarios"]) == 100
    assert len(res["uncertainty_and_limitations"]) >= 3
    assert 20 <= res["reliability_assessment"]["reliability_score_pct"] <= 98

    print(
        f"[PASS] Catalog Risk Analysis (RELIANCE): rating={res['risk_rating']} ({res['risk_score']}/100), "
        f"Vol={vol['annualized_volatility_pct']}%, MaxDD={dd['max_drawdown_pct']}%, "
        f"Reliability={res['reliability_assessment']['reliability_score_pct']}%"
    )


def test_drawdown_math_and_cross_agent_conflict():
    # Exact peak 200 -> trough 150 => -25.0% maximum drawdown
    base_dt = datetime.utcnow() - timedelta(days=30)
    prices = [160, 180, 200, 190, 175, 150, 165, 172, 180, 185]
    points = [
        {
            "date": (base_dt + timedelta(days=i)).strftime("%Y-%m-%d"),
            "display_date": (base_dt + timedelta(days=i)).strftime("%b %d"),
            "open": p,
            "high": p * 1.01,
            "low": p * 0.99,
            "close": float(p),
            "volume": 1000000,
        }
        for i, p in enumerate(prices)
    ]

    custom_ohlcv = {
        "ticker": "TESTCON",
        "market": "NSE",
        "currency": "INR",
        "current_price": 185.0,
        "data_source": "NSE Direct Live Exchange Feed",
        "points": points,
        "validation": {"quality_score": 100.0},
    }
    custom_profile = {"name": "Test Conflict Corp", "sector": "Technology", "market_cap": "₹50,000 Cr", "beta": 1.15}
    custom_fundamental = {
        "health": "Leveraged / Watch",
        "valuation_status": "Stretched",
        "pe_ratio": "48.0x",
        "dcf_fair_value": "160.0",
        "revenue_and_earnings": {"latest_yoy_revenue_growth_pct": -4.2, "latest_yoy_earnings_growth_pct": -14.5},
        "profitability": {"margin_trend": "Compressing", "net_margin_pct": 4.1, "operating_cash_flow_status": "Healthy & Positive"},
        "debt_and_stability": {"debt_to_equity": "1.8", "debt_to_equity_numeric": 1.8, "current_ratio": 0.95, "stability_rating": "Elevated Leverage Risk"},
        "valuation_ratios": {"pe_numeric": 48.0},
        "data_quality_audit": {"completeness_score_pct": 100.0, "has_missing_data": False, "is_consistent": True, "missing_fields": [], "inconsistencies_found": []},
    }
    custom_technical = {"overall_signal": "Upward Trend", "trend": "Bullish Uptrend"}
    custom_sentiment = {"overall_sentiment": "Positive", "sentiment_score": "76/100", "total_items_analyzed": 5, "conflicts_and_uncertainties": []}

    res = RiskAnalysisEngine.analyze(
        ticker="TESTCON",
        market="NSE",
        period="1 Month",
        custom_ohlcv=custom_ohlcv,
        custom_profile=custom_profile,
        custom_fundamental=custom_fundamental,
        custom_technical=custom_technical,
        custom_sentiment=custom_sentiment,
    )

    assert res["drawdown_analysis"]["max_drawdown_pct"] == -25.0
    assert res["drawdown_analysis"]["peak_price"] == 200.0
    assert res["drawdown_analysis"]["trough_price"] == 150.0

    conflict_ids = [c["id"] for c in res["conflicting_findings"]]
    assert "TECH_VS_FUND_PROFITABILITY" in conflict_ids
    assert "SENTIMENT_VS_HARD_DATA" in conflict_ids

    fin_cats = [r["category"] for r in res["financial_and_sector_risks"]["financial_risks"]]
    assert "Declining Profitability" in fin_cats
    assert "Earnings Contraction" in fin_cats
    assert "Elevated Leverage" in fin_cats

    scenarios = {s["scenario"]: s for s in res["alternative_scenarios"]}
    assert scenarios["Bear / Stress Case"]["target_price"] < scenarios["Base Case"]["target_price"] < scenarios["Bull Case"]["target_price"]

    print(
        f"[PASS] Drawdown & Conflict Audit: MaxDD={res['drawdown_analysis']['max_drawdown_pct']}%, "
        f"Conflicts={conflict_ids}, Rating={res['risk_rating']}"
    )


def test_missing_outdated_data_and_reliability_downgrade():
    old_dt = datetime.utcnow() - timedelta(days=45)
    sparse_points = [
        {"date": (old_dt + timedelta(days=i)).strftime("%Y-%m-%d"), "open": 100, "high": 102, "low": 98, "close": 100.0 + i, "volume": 10000}
        for i in range(4)
    ]
    res = RiskAnalysisEngine.analyze(
        ticker="SPARSE",
        market="NASDAQ",
        period="6 Months",
        custom_ohlcv={
            "ticker": "SPARSE",
            "market": "NASDAQ",
            "currency": "USD",
            "data_source": "Calibrated NASDAQ Institutional Engine",
            "points": sparse_points,
            "validation": {"quality_score": 65.0, "missing_values_handled": 2, "duplicate_dates_removed": 1, "inconsistencies_corrected": 0},
        },
        custom_profile={"name": "Sparse Corp", "sector": None, "market_cap": None},
        custom_fundamental={
            "health": "Stable & Solid",
            "valuation_status": "Insufficient Data",
            "revenue_and_earnings": {},
            "profitability": {},
            "debt_and_stability": {},
            "valuation_ratios": {},
            "data_quality_audit": {
                "completeness_score_pct": 40.0,
                "has_missing_data": True,
                "is_consistent": False,
                "missing_fields": ["eps", "net_income"],
                "inconsistencies_found": ["Assets != Liab + Equity"],
            },
        },
        custom_technical={"overall_signal": "Mixed Signals"},
        custom_sentiment={
            "overall_sentiment": "Neutral",
            "total_items_analyzed": 1,
            "conflicts_and_uncertainties": [{"type": "Uncertain / Unverified Information", "description": "Rumor only"}],
        },
    )

    gaps = res["missing_and_outdated_info"]
    assert gaps["has_gaps"] is True
    assert gaps["gap_count"] >= 5
    assert res["reliability_assessment"]["reliability_score_pct"] < 60.0
    assert "Low Reliability" in res["reliability_assessment"]["reliability_rating"]
    print(
        f"[PASS] Missing/Outdated Audit: gaps={gaps['gap_count']}, "
        f"reliability={res['reliability_assessment']['reliability_score_pct']}% "
        f"({res['reliability_assessment']['reliability_rating']})"
    )


def test_api_endpoints_and_risk_agent():
    client = TestClient(app)

    r_get = client.get("/api/v1/market/risk-analysis/INFY?market=NSE&period=6%20Months")
    assert r_get.status_code == 200
    data = r_get.json()
    assert data["ticker"] == "INFY"
    assert "volatility_analysis" in data
    assert "drawdown_analysis" in data
    assert "alternative_scenarios" in data
    print(f"[PASS] GET /api/v1/market/risk-analysis/INFY -> HTTP 200 ({data['risk_rating']} Risk)")

    r_post = client.post(
        "/api/v1/market/risk-analysis/audit",
        json={
            "ticker": "AUDITX",
            "market": "NYSE",
            "period": "3 Months",
            "current_price": 100.0,
            "technical": {"overall_signal": "Upward Trend"},
            "fundamental": {
                "health": "Stable & Solid",
                "valuation_status": "Stretched",
                "profitability": {"margin_trend": "Compressing", "net_margin_pct": 3.5},
                "revenue_and_earnings": {"latest_yoy_earnings_growth_pct": -8.0},
                "debt_and_stability": {"debt_to_equity": "1.3", "debt_to_equity_numeric": 1.3},
                "data_quality_audit": {"completeness_score_pct": 100.0, "has_missing_data": False, "is_consistent": True},
            },
            "sentiment": {"overall_sentiment": "Neutral", "total_items_analyzed": 3, "conflicts_and_uncertainties": []},
        },
    )
    assert r_post.status_code == 200
    post_data = r_post.json()
    assert any(c["id"] == "TECH_VS_FUND_PROFITABILITY" for c in post_data["conflicting_findings"])
    print("[PASS] POST /api/v1/market/risk-analysis/audit -> HTTP 200")

    agent_out = RiskAgent.analyze("TCS", 4120.25, "NSE")
    assert agent_out["agent_name"] == "Risk Management Agent"
    for req_key in ["risk_rating", "beta", "var_95_1day", "recommended_stop_loss", "max_expected_drawdown", "sharpe_ratio_estimate", "summary"]:
        assert req_key in agent_out
    print(f"[PASS] RiskAgent.analyze -> {agent_out['risk_rating']} (MaxDD={agent_out['max_expected_drawdown']})")


if __name__ == "__main__":
    test_catalog_risk_analysis()
    test_drawdown_math_and_cross_agent_conflict()
    test_missing_outdated_data_and_reliability_downgrade()
    test_api_endpoints_and_risk_agent()
    print("ALL MODULE 6 RISK ANALYSIS AGENT TESTS PASSED!")
