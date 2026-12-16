import os

os.environ["DISABLE_SQLALCHEMY_CEXT"] = "1"
os.environ["ENABLE_LIVE_FINANCE_API"] = "0"

from fastapi.testclient import TestClient
from app.main import app
from app.services.supervisor_orchestrator import SupervisorOrchestrator
from app.services.agent_engine import (
    FundamentalAgent,
    TechnicalAgent,
    SentimentAgent,
    RiskAgent,
)


def test_normal_langgraph_orchestration():
    res = SupervisorOrchestrator.run(
        ticker="RELIANCE",
        market="NSE",
        period="6 Months",
        research_goal="Analyze RELIANCE valuation, momentum, news sentiment, and risks.",
        max_retries=2,
    )
    orch = res["orchestration"]
    assert orch["engine"] == "LangGraph StateGraph Supervisor"
    assert orch["total_planned_agents"] == 4
    assert orch["completed_agents_count"] == 4
    assert orch["unavailable_agents_count"] == 0
    assert orch["progress_pct"] == 100.0
    assert orch["total_retries_performed"] == 0
    for key in ["fundamental", "technical", "sentiment", "risk"]:
        assert orch["agent_statuses"][key] == "Completed"
        assert orch["validation_results"][key]["is_valid"] is True
    nodes_visited = [e["node"] for e in orch["execution_log"]]
    assert nodes_visited[0] == "understand_and_plan"
    assert nodes_visited[-1] == "final_synthesizer"
    assert "validate_and_recover" in nodes_visited
    print(
        f"[PASS] Normal LangGraph Orchestration (RELIANCE): {res['recommendation']} "
        f"({res['confidence_score']}), steps={len(orch['execution_log'])}"
    )


def test_retry_and_recover_within_limits():
    calls = {"n": 0}

    def flaky_sentiment(ticker, market):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("Transient RSS timeout")
        return SentimentAgent.analyze(ticker, market)

    res = SupervisorOrchestrator.run(
        ticker="INFY",
        market="NSE",
        period="6 Months",
        max_retries=2,
        agent_runners={"sentiment": flaky_sentiment},
    )
    orch = res["orchestration"]
    assert calls["n"] == 2
    assert orch["attempts"]["sentiment"] == 2
    assert orch["total_retries_performed"] == 1
    assert orch["agent_statuses"]["sentiment"] == "Completed"
    assert orch["unavailable_agents_count"] == 0
    assert any(e["status"] == "RetryScheduled" and e["agent"] == "sentiment" for e in orch["execution_log"])
    print(
        f"[PASS] Retry & Recover: sentiment recovered on attempt {orch['attempts']['sentiment']} "
        f"(total_retries={orch['total_retries_performed']})"
    )


def test_news_agent_exhausted_marked_unavailable_no_fabrication():
    calls = {"n": 0}

    def always_failing_news(ticker, market):
        calls["n"] += 1
        raise ConnectionError("Permitted news feed unreachable")

    res = SupervisorOrchestrator.run(
        ticker="TCS",
        market="NSE",
        period="6 Months",
        max_retries=2,
        agent_runners={"sentiment": always_failing_news},
    )
    orch = res["orchestration"]
    # 1 initial + 2 retries = 3 attempts max
    assert calls["n"] == 3
    assert orch["attempts"]["sentiment"] == 3
    assert orch["agent_statuses"]["sentiment"] == "Unavailable"
    assert orch["unavailable_agents_count"] == 1
    assert "News & Sentiment Agent" in orch["unavailable_agents"]

    sent_out = res["agents"]["SentimentAgent"]
    assert sent_out["status"] == "Unavailable"
    assert sent_out["available"] is False
    # Must NOT invent fake news
    assert sent_out["news_articles"] == []
    assert sent_out["official_announcements"] == []
    assert sent_out["total_items_analyzed"] == 0
    assert any("no synthetic data was fabricated" in lim.lower() for lim in res["limitations"])
    assert any(e["status"] == "MarkedUnavailable" and e["agent"] == "sentiment" for e in orch["execution_log"])
    print(
        f"[PASS] News Agent Exhausted -> Unavailable (No Fabrication): attempts={calls['n']}, "
        f"rec={res['recommendation']} ({res['confidence_score']})"
    )


def test_incomplete_output_validation_and_conflicts():
    def incomplete_fundamental(ticker, market, price):
        # Missing required fields (agent_name, valuation_status, summary)
        return {"health": "Stable"}

    res = SupervisorOrchestrator.run(
        ticker="BADSTRUCT",
        market="NASDAQ",
        period="3 Months",
        max_retries=1,
        agent_runners={"fundamental": incomplete_fundamental},
    )
    orch = res["orchestration"]
    assert orch["attempts"]["fundamental"] == 2
    assert orch["agent_statuses"]["fundamental"] == "Unavailable"
    assert orch["validation_results"]["fundamental"]["is_valid"] is False
    assert "valuation_status" in orch["validation_results"]["fundamental"]["missing_fields"]

    # Also verify cross-agent conflict detection works via orchestrator
    conflicting_res = SupervisorOrchestrator.run(
        ticker="CONFLICT",
        market="NYSE",
        period="6 Months",
        max_retries=0,
        agent_runners={
            "fundamental": lambda t, m, p: {
                "agent_name": "Fundamental Agent",
                "health": "Leveraged / Watch",
                "valuation_status": "Stretched",
                "revenue_and_earnings": {"latest_yoy_earnings_growth_pct": -11.0},
                "profitability": {"margin_trend": "Compressing", "net_margin_pct": 3.8},
                "debt_and_stability": {"debt_to_equity": "1.6", "debt_to_equity_numeric": 1.6},
                "data_quality_audit": {"completeness_score_pct": 100.0, "has_missing_data": False, "is_consistent": True},
                "summary": "Declining profitability and elevated debt.",
            },
            "technical": lambda t, cp, per, m: {
                "agent_name": "Technical Agent",
                "overall_signal": "Upward Trend",
                "trend": "Bullish Uptrend",
                "summary": "Price above moving averages.",
            },
        },
    )
    conflict_ids = [c["id"] for c in conflicting_res["conflicting_findings"]]
    assert "TECH_VS_FUND_PROFITABILITY" in conflict_ids
    print(
        f"[PASS] Incomplete Output Rejected + Conflict Detected: missing={orch['validation_results']['fundamental']['missing_fields']}, "
        f"conflicts={conflict_ids}"
    )


def test_api_endpoints():
    client = TestClient(app)

    r_get = client.get("/api/v1/market/supervisor/orchestrate/INFY?market=NSE&period=6%20Months")
    assert r_get.status_code == 200
    d_get = r_get.json()
    assert d_get["ticker"] == "INFY"
    assert d_get["orchestration"]["engine"] == "LangGraph StateGraph Supervisor"
    print(f"[PASS] GET /api/v1/market/supervisor/orchestrate/INFY -> HTTP 200 ({d_get['recommendation']})")

    # Simulate News Agent failing all retries via POST endpoint
    r_post = client.post(
        "/api/v1/market/supervisor/orchestrate",
        json={
            "ticker": "AAPL",
            "market": "NASDAQ",
            "period": "6 Months",
            "research_goal": "Check AAPL with failing news feed",
            "max_retries": 2,
            "simulate_failure_agent": "sentiment",
            "simulate_failure_attempts": 5,
        },
    )
    assert r_post.status_code == 200
    d_post = r_post.json()
    assert d_post["orchestration"]["agent_statuses"]["sentiment"] == "Unavailable"
    assert d_post["orchestration"]["attempts"]["sentiment"] == 3
    assert d_post["agents"]["SentimentAgent"]["news_articles"] == []
    print("[PASS] POST /api/v1/market/supervisor/orchestrate (simulated News Agent failure -> Unavailable) -> HTTP 200")


if __name__ == "__main__":
    test_normal_langgraph_orchestration()
    test_retry_and_recover_within_limits()
    test_news_agent_exhausted_marked_unavailable_no_fabrication()
    test_incomplete_output_validation_and_conflicts()
    test_api_endpoints()
    print("ALL MODULE 7 LANGGRAPH SUPERVISOR TESTS PASSED!")
