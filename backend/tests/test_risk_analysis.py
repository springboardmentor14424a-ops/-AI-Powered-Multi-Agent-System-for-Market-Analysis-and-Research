import pandas as pd

import helpers
from app.agents import fundamentals, risk as risk_agent, run_analysis, technical
from app.analysis.risk import RISK_DISCLAIMER, analyze_risk
from app.data import DataUnavailable


class _Task:
    company_name = "Test Corp"
    ticker = "AAPL"
    market = "NASDAQ"
    analysis_period = "1 year"


def test_risk_detects_technical_bullish_vs_declining_profitability_conflict():
    prices = helpers.trend_prices(up=True, n=300)
    res = analyze_risk(
        prices,
        365,
        benchmark=prices,
        vol_index=helpers.make_vol_index(),
        technical_analysis={"score": 0.65, "stance": "Bullish", "trend_signal": "Bullish"},
        fundamentals_analysis={
            "score": -0.35,
            "stance": "Bearish",
            "as_of": "2026-09-30",
            "historical_trends": [
                {"metric": "Net Income", "trend": "declining"},
                {"metric": "Operating Margin", "trend": "declining"},
            ],
            "ratios": [
                {"key": "net_margin", "value": -0.04},
                {"key": "debt_to_equity", "value": 2.4},
                {"key": "trailing_pe", "value": 48.0},
            ],
            "data_quality": [],
        },
        news_analysis={"score": 0.1, "label": "Mixed", "scoring_method": "trained TF-IDF"},
        profile={"sector": "Technology", "industry": "Software"},
    )

    assert res.available is True
    assert res.metrics["drawdown_peak_date"] and res.metrics["drawdown_trough_date"]
    assert res.metrics["rolling_60d_volatility"] > 0
    assert res.metrics["downside_deviation"] >= 0
    assert res.metrics["cvar95_1d"] >= res.metrics["var95_1d"]
    assert "sharpe_ratio" in res.metrics and "sortino_ratio" in res.metrics
    assert res.metrics["peak_price"] >= res.metrics["trough_price"]
    assert res.metrics["worst_session"]["date"] and res.metrics["best_session"]["date"]
    assert len(res.volatility_series) > 10
    assert len(res.drawdown_series) > 10
    assert any(
        "Technical" in c.agents and "Fundamentals" in c.agents and "Weakness" in c.title
        for c in res.cross_agent_conflicts
    )
    assert any(r.category == "financial" and r.severity == "high" for r in res.financial_sector_risks)
    assert any(r.category == "valuation" for r in res.financial_sector_risks)
    assert len(res.scenarios) == 3
    bull, base, bear = res.scenarios
    assert bull.name == "Bull Case" and base.name == "Base Case" and bear.name == "Bear Case"
    assert bull.expected_return_high > base.expected_return_high > bear.expected_return_low
    assert res.reliability["grade"] in ("Low", "Moderate")
    assert len(res.limitations) >= 3
    assert res.disclaimer == RISK_DISCLAIMER


def test_risk_identifies_missing_and_outdated_information():
    p = helpers.make_prices(n=300)
    p.frame.index = p.frame.index - pd.Timedelta(days=600)

    res = analyze_risk(
        p,
        45,
        benchmark=None,
        vol_index=None,
        notes=["Volatility index unavailable (offline)."],
        profile={"sector": None, "industry": None},
        fundamentals_analysis=None,
        technical_analysis=None,
        news_analysis=None,
    )

    areas = {g.area for g in res.data_gaps}
    assert {"prices", "benchmark", "macro", "fundamentals", "technical", "sentiment", "profile"} <= areas
    assert res.reliability["grade"] == "Low"


def test_orchestrator_surfaces_cross_agent_disagreement_in_report(monkeypatch):
    monkeypatch.setattr("app.data.prices.get_prices", lambda m, t, d: helpers.trend_prices(up=True, n=300))
    monkeypatch.setattr(
        "app.data.fundamentals.get_fundamentals",
        lambda m, t: helpers.make_fundamentals(
            revenue_growth=-0.12, net_margin=-0.06, roe=-0.03, debt_to_equity=2.8, liabilities_to_assets=0.88
        ),
    )

    report = run_analysis(_Task())
    assert "RISK AGENT:" in report
    assert "Cross-agent conflict check:" in report
    assert "Technical Strength vs. Fundamental" in report
    assert "Scenarios (" in report


def test_risk_route_handles_missing_optional_feeds(monkeypatch):
    from app.database import SessionLocal, init_db
    from app.models import DataRetrieval, User
    from app.routers.market_data import risk_analysis

    def gone(*a, **kw):
        raise DataUnavailable("offline")

    monkeypatch.setattr("app.data.prices.get_benchmark", gone)
    monkeypatch.setattr("app.data.macro.get_volatility_index", gone)
    monkeypatch.setattr("app.data.fundamentals.get_fundamentals", gone)
    monkeypatch.setattr("app.data.news.get_news", gone)

    init_db()
    with SessionLocal() as db:
        user = User(full_name="Risk Route User", email="risk_m6@example.com", password_hash=None)
        db.add(user)
        db.commit()
        db.refresh(user)

        out = risk_analysis(market="US", ticker="AAPL", period="1 year", user=user, db=db)
        a = out["analysis"]
        assert a["available"] is True
        assert len(a["scenarios"]) == 3
        assert len(a["limitations"]) >= 3
        assert len(a["volatility_series"]) > 5
        assert len(a["drawdown_series"]) > 5
        assert len(a["drawdown_episodes"]) >= 1
        assert any(g["area"] == "fundamentals" for g in a["data_gaps"])
        assert any(g["area"] == "sentiment" for g in a["data_gaps"])
        assert db.query(DataRetrieval).filter_by(user_id=user.id, dataset="risk").count() == 1
