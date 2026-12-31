from __future__ import annotations

import asyncio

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
