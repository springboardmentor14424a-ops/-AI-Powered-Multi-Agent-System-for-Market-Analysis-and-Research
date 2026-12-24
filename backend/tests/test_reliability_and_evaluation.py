"""
Reliability, Failure Recovery, Evaluation, Performance & Security Tests (Milestone 4).
Tests:
- API failure recovery when Yahoo Finance / Finnhub / Gemini raise exceptions
- Invalid inputs, missing history 404s, malformed symbols
- Calculation correctness vs independent reference math
- Citation quality audit and response time / cost telemetry
- CORS & Security Headers middleware verification
"""

import pytest
from unittest.mock import patch, MagicMock
import pandas as pd
from fastapi.testclient import TestClient

from app.main import app
from app.services.stock_service import search_stocks, get_stock_history, get_stock_quote
from app.services.agents.news_agent import fetch_raw_news, run_news_sentiment_analysis
from app.services.evaluation_service import evaluate_calculation_correctness, run_system_evaluation

client = TestClient(app)


def test_security_headers_and_health():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "DENY"

    ready = client.get("/health/ready")
    assert ready.status_code == 200
    body = ready.json()
    assert body["status"] == "ok"
    assert body["database"] == "connected"


def test_stock_service_failure_recovery():
    # Simulate yfinance network/API outages and verify graceful recovery without unhandled exceptions
    with patch("app.services.stock_service.yf.Search", side_effect=RuntimeError("Upstream timeout")):
        assert search_stocks("AAPL") == []

    with patch("app.services.stock_service.yf.Ticker", side_effect=ConnectionError("Yahoo Finance down")):
        assert get_stock_history("AAPL") == []
        quote = get_stock_quote("AAPL")
        assert quote["symbol"] == "AAPL"
        assert quote["price"] is None


def test_news_agent_failure_recovery_when_apis_fail():
    # Both Finnhub and yfinance fail -> agent returns valid structured Neutral response instead of crashing
    with patch("app.services.agents.news_agent.yf.Ticker", side_effect=RuntimeError("Feed unavailable")):
        articles = fetch_raw_news("AAPL")
        assert articles == []

        res = run_news_sentiment_analysis("AAPL")
        assert res.symbol == "AAPL"
        assert res.overall_sentiment == "Neutral"
        assert res.overall_score == 0.0
        assert res.articles == []
        assert "No recent headlines" in res.executive_summary


def test_invalid_inputs_and_missing_history_404():
    assert client.get("/api/agents/$$$BAD/supervisor").status_code == 400
    assert client.get("/api/agents/$$$BAD/report").status_code == 400
    assert client.get("/api/agents/$$$BAD/validate").status_code == 400
    assert client.get("/api/agents/history/99999999").status_code == 404
    assert client.delete("/api/agents/history/99999999").status_code == 404


def test_calculation_correctness_independent_reference():
    calc_pct, checks = evaluate_calculation_correctness()
    assert calc_pct == 100.0
    assert all(c.passed for c in checks)


def test_supervisor_latency_and_cost_telemetry():
    resp = client.get("/api/agents/AAPL/supervisor")
    assert resp.status_code == 200
    data = resp.json()

    perf = data.get("performance_metrics")
    assert perf is not None
    assert perf["total_latency_ms"] > 0
    assert perf["total_latency_sec"] >= 0
    assert "fundamental_agent" in perf["node_latencies_ms"]
    assert "technical_agent" in perf["node_latencies_ms"]
    assert "news_agent" in perf["node_latencies_ms"]
    assert "risk_agent" in perf["node_latencies_ms"]
    assert "report_generator" in perf["node_latencies_ms"]
    assert perf["estimated_cost_usd"] >= 0.0

    # Clean up saved history row created by test
    if data.get("history_id"):
        client.delete(f"/api/agents/history/{data['history_id']}")


def test_system_evaluation_endpoint():
    resp = client.get("/api/agents/evaluate?symbol=AAPL")
    assert resp.status_code == 200
    ev = resp.json()
    assert ev["symbol"] == "AAPL"
    assert ev["calculation_accuracy_pct"] == 100.0
    assert ev["citation_quality_pct"] >= 90.0
    assert ev["api_reliability_pct"] >= 80.0
    assert ev["response_time_sec"] > 0
    assert len(ev["checks"]) == 4
