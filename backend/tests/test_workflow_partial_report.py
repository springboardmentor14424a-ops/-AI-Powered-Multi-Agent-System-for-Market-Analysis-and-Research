from __future__ import annotations

import asyncio

import pytest

from app.workflows import supervisor_graph as workflow


def test_fundamental_failure_still_generates_partial_report(monkeypatch):
    async def broken_fundamental(**kwargs):
        raise RuntimeError("Simulated fundamental failure")

    async def successful_technical(**kwargs):
        return {
            "agent": "technical",
            "status": "completed",
            "trendBias": "mixed",
            "findings": [],
            "dataGaps": [],
            "limitations": [],
            "chartSeries": [],
        }

    async def successful_news(**kwargs):
        return {
            "agent": "news",
            "status": "completed",
            "trendBias": "neutral",
            "findings": [],
            "dataGaps": [],
            "limitations": [],
            "newsItems": [],
        }

    def successful_risk(**kwargs):
        return {
            "output": {
                "agent": "risk",
                "status": "completed",
                "trendBias": "neutral",
                "findings": [],
                "dataGaps": [],
                "limitations": [],
            },
            "conflicts": [],
            "scenarios": {},
        }

    monkeypatch.setattr(
        workflow, "run_fundamental_agent", broken_fundamental
    )
    monkeypatch.setattr(
        workflow, "run_technical_agent", successful_technical
    )
    monkeypatch.setattr(
        workflow, "run_news_agent", successful_news
    )
    monkeypatch.setattr(
        workflow, "run_risk_agent", successful_risk
    )

    bars = [
        {
            "date": "2026-01-01",
            "open": 100,
            "high": 105,
            "low": 95,
            "close": 101,
            "volume": 1000,
        },
        {
            "date": "2026-01-02",
            "open": 101,
            "high": 106,
            "low": 98,
            "close": 103,
            "volume": 1200,
        },
    ]

    initial_state = {
        "taskId": "resilience-test-task",
        "userId": "test-user",
        "instrument": {
            "ticker": "TEST",
            "companyName": "Test Company",
            "exchange": "NSE",
            "currency": "INR",
        },
        "period": "1Y",
        "dataSourceMode": "csv_import",
        "customBars": bars,
    }

    result = asyncio.run(
        workflow.execute_supervisor_workflow(
            initial_state=initial_state,
            is_cancelled=lambda: False,
        )
    )

    assert result["agentStatuses"]["fundamental"] == "failed"
    assert result["agentStatuses"]["technical"] == "completed"
    assert result["agentStatuses"]["news"] == "completed"
    assert result["agentStatuses"]["risk"] == "completed"

    assert result["status"] == "partial"
    assert result["report"] is not None
    assert result["report"]["status"] == "partial"

    assert any(
        "fundamental agent failed unexpectedly" in gap
        for gap in result["report"]["missingInformation"]
    )

    assert any(
        "fundamental agent output is unavailable" in limitation
        for limitation in result["report"]["uncertaintyAndLimitations"]
    )


def _workflow_state(mode="csv_import"):
    bars = [
        {"date": "2026-01-01", "open": 100, "high": 105,
         "low": 95, "close": 101, "volume": 1000},
        {"date": "2026-01-02", "open": 101, "high": 106,
         "low": 98, "close": 103, "volume": 1200},
    ]
    return {
        "taskId": "module7-regression-task",
        "userId": "test-user",
        "instrument": {
            "ticker": "TEST",
            "companyName": "Test Company",
            "exchange": "NSE",
            "currency": "INR",
        },
        "period": "1Y",
        "dataSourceMode": mode,
        "customBars": bars,
    }


def _successful_agent(name):
    return {
        "agent": name,
        "status": "completed",
        "trendBias": "neutral",
        "findings": [],
        "dataGaps": [],
        "limitations": [],
    }


def _successful_risk(**kwargs):
    return {
        "output": _successful_agent("risk"),
        "conflicts": [],
        "scenarios": {},
    }


def test_risk_failure_still_generates_partial_report(monkeypatch):
    async def successful_fundamental(**kwargs):
        return _successful_agent("fundamental")

    async def successful_technical(**kwargs):
        return {
            **_successful_agent("technical"),
            "chartSeries": [],
        }

    async def successful_news(**kwargs):
        return {
            **_successful_agent("news"),
            "newsItems": [],
        }

    def broken_risk(**kwargs):
        raise RuntimeError("Simulated risk failure")

    monkeypatch.setattr(workflow, "run_fundamental_agent", successful_fundamental)
    monkeypatch.setattr(workflow, "run_technical_agent", successful_technical)
    monkeypatch.setattr(workflow, "run_news_agent", successful_news)
    monkeypatch.setattr(workflow, "run_risk_agent", broken_risk)

    result = asyncio.run(
        workflow.execute_supervisor_workflow(
            initial_state=_workflow_state(),
            is_cancelled=lambda: False,
        )
    )

    assert result["agentStatuses"]["risk"] == "failed"
    assert result["agentResults"]["risk"]["error"].startswith("RuntimeError:")
    assert result["status"] == "partial"
    assert result["report"] is not None
    assert result["report"]["status"] == "partial"
    assert any(
        "Risk agent failed unexpectedly" in gap
        for gap in result["report"]["missingInformation"]
    )


def test_cancellation_before_collection_skips_provider_and_agents(monkeypatch):
    calls = []

    async def unexpected_provider_call(*args, **kwargs):
        calls.append("provider")
        raise AssertionError("Provider must not run after cancellation")

    async def unexpected_agent_call(**kwargs):
        calls.append("agent")
        raise AssertionError("Agents must not run after cancellation")

    monkeypatch.setattr(workflow, "fetch_market_history", unexpected_provider_call)
    monkeypatch.setattr(workflow, "run_fundamental_agent", unexpected_agent_call)
    monkeypatch.setattr(workflow, "run_technical_agent", unexpected_agent_call)
    monkeypatch.setattr(workflow, "run_news_agent", unexpected_agent_call)

    result = asyncio.run(
        workflow.execute_supervisor_workflow(
            initial_state=_workflow_state(mode="live"),
            is_cancelled=lambda: True,
        )
    )

    assert result["status"] == "cancelled"
    assert calls == []
    assert result["agentStatuses"]["fundamental"] == "pending"
    assert result["agentStatuses"]["technical"] == "pending"
    assert result["agentStatuses"]["news"] == "pending"


def test_specialist_agents_execute_concurrently(monkeypatch):
    import threading

    barrier = threading.Barrier(3, timeout=4)
    started = []

    def concurrent_agent(name):
        def run(**kwargs):
            started.append(name)
            barrier.wait()
            return _successful_agent(name)
        return run

    monkeypatch.setattr(
        workflow, "run_fundamental_agent", concurrent_agent("fundamental")
    )
    monkeypatch.setattr(
        workflow, "run_technical_agent", concurrent_agent("technical")
    )
    monkeypatch.setattr(
        workflow, "run_news_agent", concurrent_agent("news")
    )
    monkeypatch.setattr(workflow, "run_risk_agent", _successful_risk)

    result = asyncio.run(
        workflow.execute_supervisor_workflow(
            initial_state=_workflow_state(),
            is_cancelled=lambda: False,
        )
    )

    assert set(started) == {"fundamental", "technical", "news"}
    assert result["status"] == "completed"
    assert result["report"] is not None


def test_market_provider_failure_propagates_to_worker_boundary(monkeypatch):
    async def broken_market_history(*args, **kwargs):
        raise RuntimeError("Simulated market provider outage")

    monkeypatch.setattr(
        workflow, "fetch_market_history", broken_market_history
    )

    with pytest.raises(RuntimeError, match="Simulated market provider outage"):
        asyncio.run(
            workflow.execute_supervisor_workflow(
                initial_state=_workflow_state(mode="live"),
                is_cancelled=lambda: False,
            )
        )
