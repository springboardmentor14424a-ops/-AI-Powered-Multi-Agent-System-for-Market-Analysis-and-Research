import pandas as pd

from app.analysis.risk import analyze_risk, compute_drawdown, detect_cross_agent_conflicts


def test_compute_drawdown_matches_hand_calculation():
    dates = pd.date_range("2026-01-01", periods=5, freq="B")
    close = pd.Series([100.0, 120.0, 90.0, 60.0, 90.0], index=dates)
    dd = compute_drawdown(close)
    # Peak 120 on day 2, trough 60 on day 4 -> -50.0%
    assert dd.max_drawdown_pct == -50.0
    assert dd.peak_date == "2026-01-02"
    assert dd.trough_date == "2026-01-06"
    # Current 90 vs peak 120 -> -25.0%
    assert dd.current_drawdown_pct == -25.0


def test_detect_cross_agent_conflicts():
    conflicts = detect_cross_agent_conflicts(
        fundamental={
            "revenue_and_earnings": {"earnings_growth": -0.20},
            "profitability": {"net_margin": -0.05},
            "debt_and_stability": {"debt_to_equity": 3.2},
        },
        technical={"trend": "Uptrend"},
        news={"overall_sentiment": "negative", "conflicting_reports": True, "conflict_summary": "Mixed news."},
    )
    titles = {c.title for c in conflicts}
    assert "Technical uptrend vs. declining earnings" in titles
    assert "Technical uptrend vs. negative net margin" in titles
    assert "Technical uptrend vs. high leverage" in titles
    assert "Technical uptrend vs. negative news sentiment" in titles
    assert "Conflicting news reports" in titles


def test_analyze_risk_handles_missing_agents_without_inventing():
    dates = pd.date_range("2026-01-01", periods=40, freq="B")
    df = pd.DataFrame({"close": [100.0 + (i % 3) * 2.0 for i in range(40)]}, index=dates)
    res = analyze_risk(df, "TEST", "TEST", "NASDAQ", fundamental=None, technical=None, news=None)

    assert res.risk_level in ("low", "moderate", "high")
    assert 0 <= res.risk_score <= 100
    assert len(res.drawdown_series) == 40
    assert any("Fundamental analysis output was unavailable" in m for m in res.missing_or_outdated)
    assert any("News and sentiment analysis was unavailable" in m for m in res.missing_or_outdated)
    assert len(res.scenarios) == 3
