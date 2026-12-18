"""
Module 7 Verification Suite: Supervisor Agent & Multi-Agent Orchestration (LangGraph)
Verifies:
1. Compiled LangGraph workflow topology (nodes + conditional routing edges).
2. Natural-language request understanding (company/ticker resolution, period, full vs targeted plan).
3. Structured output validation checks.
4. Prompt Example 1 (Transient News Failure): retries failed retrieval within limit and recovers.
5. Prompt Example 2 (Persistent News Failure): retries up to `max_retries`, marks News Agent `unavailable`,
   does NOT invent synthetic news, and completes remaining agents + final Markdown report.
6. Live end-to-end orchestration via FastAPI `POST /api/agent/supervisor/run`.
"""
import asyncio
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import httpx
from main import app
from database.connection import get_db
from services.supervisor_agent import (
    _extract_period_and_market,
    _infer_requested_agents,
    _resolve_target_equity,
    _validate_agent_output,
    get_langgraph_topology,
    run_supervisor_orchestration,
)


def test_topology_and_parsing_and_validation():
    topo = get_langgraph_topology()
    assert topo["framework"] == "LangGraph"
    node_ids = {n["id"] for n in topo["nodes"]}
    for expected in (
        "understand_request", "plan_research", "supervisor_router",
        "market_data_agent", "fundamental_agent", "technical_agent",
        "news_agent", "risk_agent", "validate_step",
        "conflict_detector", "report_generator",
    ):
        assert expected in node_ids, f"Missing LangGraph node {expected}"
    assert any(e["conditional"] for e in topo["edges"])

    p1, m1 = _extract_period_and_market("Analyze Apple over 6 months on NASDAQ", None, None)
    assert p1 == "6mo" and m1 == "NASDAQ"

    ag_full, intent_full, _ = _infer_requested_agents("Run comprehensive due diligence for Reliance", None)
    assert len(ag_full) == 5 and intent_full == "comprehensive_research"

    ag_focus, intent_focus, _ = _infer_requested_agents("Check technical trends and news sentiment for Apple", None)
    assert ag_focus == ["market_data", "technical", "news"] and intent_focus == "targeted_research"

    # Validation failures on empty news
    bad_news = _validate_agent_output("news", {"total_articles": 0, "overall_sentiment": {}}, None)
    assert bad_news["status"] == "failed" and not bad_news["valid"]

    good_news = _validate_agent_output(
        "news",
        {"total_articles": 8, "overall_sentiment": {"label": "Neutral", "score": 0.0}, "articles": [{"source_url": "https://x.com"}]},
        None,
    )
    assert good_news["status"] == "valid" and good_news["valid"]
    print(f"[PASS] LangGraph Topology ({len(node_ids)} nodes), Request Parsing & Validation Checks")


async def test_retry_recovery_and_persistent_failure():
    # Resolve check
    t, cname, mkt = await _resolve_target_equity("Check Stellantis risk over 2y", None, None, None)
    assert t == "STLA"

    # 1. Transient News failure -> retries once -> succeeds
    transient_res = await run_supervisor_orchestration(
        query="Check technical trends and news sentiment for Apple over 6 months",
        max_retries=2,
        simulate_failure_agent="news",
        simulate_failure_mode="transient",
        db=None,
    )
    news_step = next(s for s in transient_res["plan"] if s["agent"] == "news")
    assert news_step["attempts"] == 2, f"Expected 2 attempts for transient retry, got {news_step['attempts']}"
    assert news_step["status"] in ("completed", "partial")
    assert any(e["event_type"] == "validation_retry" for e in transient_res["execution_log"])
    assert transient_res["report_triggered"] is True
    print(f"[PASS] Transient Failure Recovery Check: news recovered on attempt {news_step['attempts']}/3")


async def _dummy_db():
    yield None


async def test_fastapi_supervisor_routes_and_persistent_failure():
    app.dependency_overrides[get_db] = _dummy_db
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            # 1. Topology GET
            r_topo = await client.get("/api/agent/supervisor/topology")
            assert r_topo.status_code == 200
            assert r_topo.json()["framework"] == "LangGraph"

            # 2. Persistent News failure -> 3 attempts (1 + 2 retries), marked unavailable, ZERO invented news
            r_fail = await client.post(
                "/api/agent/supervisor/run",
                json={
                    "query": "Run full investment research for Apple over 1y",
                    "max_retries": 2,
                    "simulate_failure_agent": "news",
                    "simulate_failure_mode": "persistent",
                    "save_to_history": False,
                },
                timeout=60.0,
            )
            assert r_fail.status_code == 200, r_fail.text
            dfail = r_fail.json()
            news_step = next(s for s in dfail["plan"] if s["agent"] == "news")
            assert news_step["attempts"] == 3, f"Expected 1 + 2 retries = 3 attempts, got {news_step['attempts']}"
            assert news_step["status"] == "unavailable"
            assert dfail["agent_outputs"]["news"]["status"] == "unavailable"
            assert dfail["agent_outputs"]["news"]["fabricated_data"] is False
            assert dfail["report_triggered"] is True
            assert "Unavailable" in dfail["final_report"]["markdown_content"]
            news_verdict = next(v for v in dfail["final_report"]["agent_verdicts"] if v["agent"] == "news")
            assert news_verdict["verdict"] == "Unavailable (Not Fabricated)"
            assert any(s["status"] in ("completed", "partial") for s in dfail["plan"] if s["agent"] == "market_data")

            # 3. Healthy full orchestration on Reliance Industries
            r_full = await client.post(
                "/api/agent/supervisor/run",
                json={
                    "query": "Run comprehensive research and risk analysis for Reliance Industries over 1y",
                    "max_retries": 2,
                    "save_to_history": False,
                },
                timeout=60.0,
            )
            assert r_full.status_code == 200, r_full.text
            dfull = r_full.json()
            assert dfull["parsed_request"]["ticker"] == "RELIANCE.NS"
            assert dfull["report_triggered"] is True
            assert len(dfull["plan"]) == 5
            assert all(s["status"] in ("completed", "partial") for s in dfull["plan"])
            assert "Supervised Multi-Agent Investment Research Report" in dfull["final_report"]["markdown_content"]
            assert "## Agent-by-Agent Verdicts" in dfull["final_report"]["markdown_content"]
            assert len(dfull["final_report"]["agent_verdicts"]) == 5
            print(
                f"[PASS] Persistent Failure & Full Orchestration Checks: "
                f"AAPL(news unavailable after 3 tries), RELIANCE.NS({len(dfull['plan'])} agents completed, "
                f"verdict={dfull['final_report']['recommendation']})"
            )
    finally:
        app.dependency_overrides.clear()


if __name__ == "__main__":
    test_topology_and_parsing_and_validation()
    asyncio.run(test_retry_recovery_and_persistent_failure())
    asyncio.run(test_fastapi_supervisor_routes_and_persistent_failure())
    print("\nALL MODULE 7 LANGGRAPH SUPERVISOR TESTS PASSED!")
