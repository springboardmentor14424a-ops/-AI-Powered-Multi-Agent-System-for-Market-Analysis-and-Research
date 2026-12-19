import helpers
from app.agents.supervisor import (
    SUPERVISOR_GRAPH,
    resolve_research_target_from_prompt,
    run_supervised_analysis,
    understand_request,
)
from app.data import DataUnavailable
from app.database import SessionLocal, init_db
from app.models import COMPLETED, ResearchTask, User
from app.schemas import OrchestrateIn, ResearchDetail
from app.workflow import run_workflow


class _Task:
    company_name = "Apple Inc."
    ticker = "AAPL"
    market = "NASDAQ"
    analysis_period = "1 year"
    research_goal = None


def test_resolve_research_target_from_prompt():
    target = resolve_research_target_from_prompt(
        "Run comprehensive research and risk analysis for Reliance Industries over 1y"
    )
    assert target["ticker"] == "RELIANCE"
    assert target["market"] == "NSE"
    assert target["analysis_period"] == "1 year"

    t2 = resolve_research_target_from_prompt(
        "Analyze momentum and earnings for TCS over 6m"
    )
    assert t2["ticker"] == "TCS"
    assert t2["market"] == "NSE"
    assert t2["analysis_period"] == "6 months"

    t3 = resolve_research_target_from_prompt("Custom study", ticker_override="NVDA")
    assert t3["ticker"] == "NVDA"
    assert t3["market"] == "NASDAQ"


def test_understand_request_detects_intent_and_focus_agents():
    req = understand_request(
        "Apple Inc.",
        "AAPL",
        "NASDAQ",
        "1 year",
        "Evaluate valuation margins and revenue growth vs downside risk",
    )
    assert req.intent == "comprehensive"
    assert "Fundamentals" in req.focus_agents
    assert req.focus_agents[-1] == "Risk"

    tech_req = understand_request(
        "Apple Inc.",
        "AAPL",
        "NASDAQ",
        "6 months",
        "Check RSI, MACD, and moving average momentum trend",
    )
    assert tech_req.intent == "technical_focus"
    assert tech_req.focus_agents[0] == "Technical"
    assert "Risk" in tech_req.focus_agents


def test_langgraph_supervisor_plans_tracks_and_validates():
    snapshots: list[dict] = []
    task = _Task()
    task.research_goal = "Focus on earnings news and volatility risk"

    report, final_snap = run_supervised_analysis(task, on_progress=snapshots.append)

    assert final_snap["graph_engine"] == "LangGraph"
    assert final_snap["progress_pct"] == 100
    assert final_snap["current_step"] == "completed"
    assert len(snapshots) >= 6
    assert [s["progress_pct"] for s in snapshots] == sorted(s["progress_pct"] for s in snapshots)

    step_ids = [s["step_id"] for s in final_snap["plan"]]
    assert step_ids[0] == "understand_request"
    assert step_ids[1] == "fetch_prices"
    assert step_ids[-2] == "identify_conflicts"
    assert step_ids[-1] == "validate_synthesize"
    assert all(s["status"] == "completed" for s in final_snap["plan"])

    outputs = final_snap["agent_outputs"]
    assert set(outputs.keys()) == {"Technical", "Fundamentals", "Sentiment", "Risk"}
    assert all(v["validated"] is True for v in outputs.values())

    validation = final_snap["validation"]
    assert validation["passed"] is True
    assert validation["final_report_triggered"] is True
    assert validation["overall_status"] == "valid"
    assert len(validation["checks"]) == 5
    assert "SUPERVISOR ORCHESTRATION (LangGraph)" in report


def test_supervisor_retries_transient_price_failure_and_recovers(monkeypatch):
    calls = {"n": 0}

    def flaky_prices(market, ticker, days):
        calls["n"] += 1
        if calls["n"] <= 2:
            raise DataUnavailable("Temporary upstream timeout")
        return helpers.make_prices()

    monkeypatch.setattr("app.data.prices.get_prices", flaky_prices)
    report, snap = run_supervised_analysis(_Task(), max_retries=2)

    assert calls["n"] == 3
    assert snap["validation"]["passed"] is True
    assert any(r["step_id"] == "fetch_prices" and r["outcome"] == "recovered" for r in snap["retry_log"])
    assert "SUPERVISOR ORCHESTRATION (LangGraph)" in report


def test_supervisor_respects_retry_limit_and_handles_incomplete_news(monkeypatch):
    calls = {"n": 0}

    def always_missing_news(*a):
        calls["n"] += 1
        raise DataUnavailable("News provider unreachable.")

    monkeypatch.setattr("app.data.news.get_news", always_missing_news)
    report, snap = run_supervised_analysis(_Task(), max_retries=1)

    # 1 initial attempt + 1 configured retry = 2 calls
    assert calls["n"] == 2
    assert snap["agent_outputs"]["Sentiment"]["status"] == "unavailable"
    assert snap["agent_outputs"]["Sentiment"]["attempts"] == 2
    assert any(i["agent"] == "Sentiment" and i["status"] == "failed_retrieval" for i in snap["incomplete_outputs"])
    assert any(r["step_id"] == "sentiment" and r["outcome"] == "exhausted" for r in snap["retry_log"])
    assert snap["validation"]["passed"] is True
    assert snap["validation"]["overall_status"] == "partial_valid"
    assert snap["validation"]["final_report_triggered"] is True
    assert "SENTIMENT AGENT: Unavailable" in report


def test_supervisor_identifies_conflicting_findings(monkeypatch):
    monkeypatch.setattr("app.data.prices.get_prices", lambda m, t, d: helpers.trend_prices(up=True, n=300))
    monkeypatch.setattr(
        "app.data.fundamentals.get_fundamentals",
        lambda m, t: helpers.make_fundamentals(
            revenue_growth=-0.12, net_margin=-0.06, roe=-0.03, debt_to_equity=2.6, liabilities_to_assets=0.88
        ),
    )
    report, snap = run_supervised_analysis(_Task())
    assert len(snap["conflicts"]) >= 1
    assert any("Technical" in c["agents"] and "Fundamentals" in c["agents"] for c in snap["conflicts"])


def test_orchestrate_endpoint_direct_ephemeral_and_saved():
    from fastapi import BackgroundTasks
    from app.routers.research import orchestrate_research

    assert SUPERVISOR_GRAPH is not None
    init_db()
    with SessionLocal() as db:
        user = User(full_name="Orch User", email="orch_direct@example.com", password_hash=None)
        db.add(user)
        db.commit()
        db.refresh(user)

        # Ephemeral run (save_history=False) with recoverable glitch demo
        bg = BackgroundTasks()
        ephemeral = orchestrate_research(
            payload=OrchestrateIn(
                prompt="Run comprehensive research and risk analysis for Apple over 1y",
                max_retries=2,
                demo_mode="recoverable_price_glitch",
                save_history=False,
            ),
            background=bg,
            user=user,
            db=db,
        )
        assert ephemeral["id"] == 0
        assert ephemeral["ticker"] == "AAPL"
        assert ephemeral["orchestration"]["validation"]["final_report_triggered"] is True
        assert any(r["outcome"] == "recovered" for r in ephemeral["orchestration"]["retry_log"])

        # Saved run (save_history=True)
        saved_task = orchestrate_research(
            payload=OrchestrateIn(
                prompt="Analyze Reliance Industries over 1y",
                max_retries=1,
                demo_mode="live",
                save_history=True,
            ),
            background=BackgroundTasks(),
            user=user,
            db=db,
        )
        task_id = saved_task.id

    run_workflow(task_id)
    with SessionLocal() as db:
        done_task = db.get(ResearchTask, task_id)
        assert done_task is not None and done_task.status == COMPLETED
        detail = ResearchDetail.model_validate(done_task)
        assert detail.orchestration is not None
        assert detail.orchestration["progress_pct"] == 100
        assert detail.orchestration["validation"]["passed"] is True
