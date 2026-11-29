import pytest

import helpers
from app.analysis.fundamentals import analyze_fundamentals
from app.agents import fundamentals as fundamentals_agent
from app.data.fundamentals import Fundamentals


def test_analyze_fundamentals_ratios_and_trends():
    stmts = helpers.make_statements()
    f = helpers.make_fundamentals(
        revenue_growth=0.20,
        net_margin=0.20,
        roe=0.24,
        trailing_pe=18.5,
        price_to_book=2.4,
        market_cap=2.5e11,
        debt_to_equity=0.30,
    )
    analysis = analyze_fundamentals("NSE", "TCS", statements=stmts, headline=f, peers_override=[])
    d = analysis.to_dict()

    assert analysis.market == "NSE" and analysis.ticker == "TCS"
    assert analysis.company_name == "Tata Consultancy Services Limited"
    assert analysis.stance in ("Bullish", "Neutral", "Bearish")
    assert analysis.score > 0

    # Ratios exist and have descriptions & formulas
    ratio_names = {r["name"] for r in d["ratios"]}
    assert "Revenue Growth (YoY)" in ratio_names
    assert "Net Profit Margin" in ratio_names
    assert "Return on Equity (ROE)" in ratio_names
    assert "Debt-to-Equity" in ratio_names
    assert "Trailing P/E" in ratio_names

    # Historical trends exist
    trend_metrics = {h["metric"] for h in d["historical_trends"]}
    assert "Revenue" in trend_metrics
    assert "Net Income" in trend_metrics
    # Revenue is increasing (90k -> 100k -> 120k), so trend should be improving
    rev_trend = next(h for h in d["historical_trends"] if h["metric"] == "Revenue")
    assert rev_trend["trend"] == "improving"

    # Summary points explain findings
    assert any("Revenue growth" in p for p in analysis.summary_points)
    assert any("margin" in p.lower() for p in analysis.summary_points)
    assert any("stability" in p.lower() for p in analysis.summary_points)


def test_analyze_fundamentals_peer_comparison():
    f = helpers.make_fundamentals(trailing_pe=15.0, net_margin=0.22, roe=0.25)
    # Give peers with known values
    peers = [("NSE", "INFY"), ("NSE", "WIPRO")]
    analysis = analyze_fundamentals(
        "NSE", "TCS",
        headline=f,
        peers_override=peers,
    )
    peer_data = analysis.peer_comparison
    assert "medians" in peer_data
    assert "comparisons" in peer_data


def test_analyze_fundamentals_data_quality_inconsistencies():
    # Construct inconsistent statements: Net Income > Revenue
    inconsistent_stmts = {
        "income_statement": {
            "periods": ["2025-03-31", "2024-03-31"],
            "rows": [
                {"item": "Total revenue", "values": [100.0, 100.0]},
                {"item": "Net income", "values": [250.0, 50.0]},  # Net income > Revenue!
            ],
        },
        "balance_sheet": {
            "periods": ["2025-03-31", "2024-03-31"],
            "rows": [
                {"item": "Total assets", "values": [1000.0, 1000.0]},
                {"item": "Total liabilities", "values": [200.0, 200.0]},
                {"item": "Stockholders' equity", "values": [300.0, 300.0]},  # Assets (1000) != Liab (200) + Eq (300)!
            ],
        },
    }
    analysis = analyze_fundamentals("NSE", "TCS", statements=inconsistent_stmts, peers_override=[])
    qual = analysis.data_quality
    qual_types = {q["type"] for q in qual}
    assert "inconsistent_data" in qual_types
    assert any("exceeds total revenue" in q["message"] for q in qual)
    assert any("Balance sheet discrepancy" in q["message"] for q in qual)


def test_analyze_fundamentals_graceful_fallback_without_statements():
    headline = helpers.make_fundamentals(revenue_growth=0.08, net_margin=0.12, roe=0.15)
    analysis = analyze_fundamentals("NSE", "TCS", statements=None, headline=headline, peers_override=[])
    assert analysis.score > 0
    assert any(q["type"] == "missing_data" for q in analysis.data_quality)
    assert any("Revenue growth" in p for p in analysis.summary_points)


def test_fundamentals_agent_rich_analysis_integration():
    f = helpers.make_fundamentals(revenue_growth=0.15, net_margin=0.18, roe=0.20)
    res = fundamentals_agent.analyze(f, market="NSE", ticker="TCS")
    assert res.available
    assert res.label == "Bullish"
    assert "analysis" in res.metrics
    assert any("Revenue growth" in p for p in res.points)


def test_fundamentals_endpoint_direct():
    from app.routers.market_data import fundamentals
    from app.models import User
    from app.database import SessionLocal, init_db

    init_db()
    with SessionLocal() as db:
        user = User(id=1, full_name="Test User", email="direct_test@example.com")
        res = fundamentals(market="NSE", ticker="TCS", user=user, db=db)
        assert res["market"] == "NSE" and res["ticker"] == "TCS"
        assert res["company_name"] == "Tata Consultancy Services Limited"
        assert "analysis" in res
        analysis = res["analysis"]
        assert len(analysis["ratios"]) > 0
        assert analysis["stance"] in ("Bullish", "Neutral", "Bearish")
        assert len(analysis["summary_points"]) > 0
        assert "provenance" in res

