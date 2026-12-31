from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.analysis.news import NewsArticle, NewsSentimentAnalysis
from app.database import Base, get_db
from app.deps import get_current_user
from app.main import app
from app.models import AgentResult, ResearchTask, SourceDocument, User
from app.services import supervisor
from app.services.market_data import NoDataError, ProviderError


def _fake_history(ticker: str = "AAPL", market: str = "NASDAQ", days: int = 260) -> dict:
    dates = pd.bdate_range("2025-01-01", periods=days)
    # Upward trend so analyze_trend returns Uptrend
    closes = np.linspace(100.0, 160.0, days)
    prices = [
        {
            "date": str(d)[:10],
            "open": float(c * 0.99),
            "high": float(c * 1.01),
            "low": float(c * 0.98),
            "close": float(c),
            "volume": 1_000_000,
        }
        for d, c in zip(dates, closes)
    ]
    return {
        "ticker": ticker,
        "symbol": ticker,
        "market": market,
        "period": "5Y",
        "source": "Yahoo Finance (via yfinance)",
        "retrieved_at": datetime.now(timezone.utc),
        "prices": prices,
        "validation": {
            "rows_received": days,
            "rows_returned": days,
            "duplicates_removed": 0,
            "missing_removed": 0,
            "inconsistent_removed": 0,
        },
    }


def _fake_fundamental(ticker: str = "AAPL", market: str = "NASDAQ") -> dict:
    return {
        "ticker": ticker,
        "symbol": ticker,
        "market": market,
        "company_name": "Apple Inc.",
        "sector": "Technology",
        "currency": "USD",
        "analyzed_at": datetime.now(timezone.utc),
        "revenue_and_earnings": {
            "latest_revenue": 100_000,
            "revenue_growth": 0.05,
            "latest_net_income": 10_000,
            "earnings_growth": -0.15,  # triggers conflict vs Uptrend
        },
        "profitability": {
            "gross_margin": 0.4,
            "operating_margin": 0.25,
            "net_margin": 0.1,
            "roe": 0.2,
        },
        "debt_and_stability": {
            "total_debt": 50_000,
            "cash_and_equivalents": 20_000,
            "stockholders_equity": 50_000,
            "debt_to_equity": 1.0,
            "asset_turnover": 1.0,
        },
        "valuation_ratios": {"pe_ratio": 25.0, "pb_ratio": 5.0, "roe": 0.2},
        "ml_outlook": {"available": False},
        "historical_performance": [],
        "peer_comparison": [],
        "data_quality_flags": [],
        "summary": "Earnings declined -15.0%.",
    }


def _fake_news(ticker: str = "AAPL", market: str = "NASDAQ") -> NewsSentimentAnalysis:
    return NewsSentimentAnalysis(
        ticker=ticker,
        symbol=ticker,
        market=market,
        source="Yahoo Finance (via yfinance)",
        retrieved_at=datetime.now(timezone.utc),
        available=True,
        article_count=2,
        overall_sentiment="negative",
        sentiment_counts={"positive": 0, "negative": 2, "neutral": 0},
        conflicting_reports=False,
        conflict_summary=None,
        key_events=["regulatory"],
        articles=[
            NewsArticle(
                title="Regulatory probe weighs on shares",
                summary="Investigation opened.",
                publisher="Reuters",
                url="https://example.com/news-1",
                published_at="2026-12-30T10:00:00Z",
                sentiment="negative",
                sentiment_score=-1.0,
                event_type="regulatory",
            )
        ],
        summary="2 negative articles.",
        limitations=["Headline tone only."],
    )


@pytest.fixture()
def client_and_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    db = TestingSession()
    u1 = User(full_name="Analyst", email="analyst@example.com", password_hash="x")
    u2 = User(full_name="Other", email="other@example.com", password_hash="x")
    db.add_all([u1, u2])
    db.commit()
    db.refresh(u1)
    db.refresh(u2)
    db.close()

    active = {"id": u1.user_id}

    def override_db():
        s = TestingSession()
        try:
            yield s
        finally:
            s.close()

    def override_user():
        s = TestingSession()
        try:
            return s.get(User, active["id"])
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = override_user

    with TestClient(app) as tc:
        tc.active = active
        tc.u1_id = u1.user_id
        tc.u2_id = u2.user_id
        tc.Session = TestingSession
        yield tc

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def test_supervisor_full_success_persists_all_agents_and_sources(client_and_db, monkeypatch):
    tc = client_and_db
    monkeypatch.setattr(supervisor, "analyze_fundamentals", _fake_fundamental)
    monkeypatch.setattr(supervisor.market_data, "fetch_history", lambda t, m, p: _fake_history(t, m))
    monkeypatch.setattr(
        supervisor, "analyze_company_news", lambda t, m, db=None, user_id=None: _fake_news(t, m)
    )

    r = tc.post("/research", json={"ticker": "AAPL", "market": "NASDAQ", "requested_period": "1Y"})
    assert r.status_code == 201
    task = r.json()
    assert task["status"] == "Completed"
    assert task["completed_at"] is not None

    detail = tc.get(f"/research/{task['task_id']}")
    assert detail.status_code == 200
    body = detail.json()
    assert len(body["agent_results"]) == 4
    by_name = {a["agent_name"]: a for a in body["agent_results"]}
    assert set(by_name.keys()) == {"fundamental", "technical", "news", "risk"}
    for name, res in by_name.items():
        assert res["status"] == "ok", name
        assert res["output_json"]["agent_name"] == name

    # Verify Risk received Technical (Uptrend) + Fundamental (-15% earnings) + News (negative)
    risk_data = by_name["risk"]["output_json"]["data"]
    conflict_titles = {c["title"] for c in risk_data["conflicts"]}
    assert "Technical uptrend vs. declining earnings" in conflict_titles
    assert "Technical uptrend vs. negative news sentiment" in conflict_titles

    # Verify sources persisted for the task
    source_types = {s["source_type"] for s in body["sources"]}
    assert {"financial_statements", "price_data", "news_article"}.issubset(source_types)

    # Privacy: other user cannot view this task
    tc.active["id"] = tc.u2_id
    assert tc.get(f"/research/{task['task_id']}").status_code == 404


def test_supervisor_retries_transient_error_and_handles_partial_failure(client_and_db, monkeypatch):
    tc = client_and_db
    news_calls = {"count": 0}

    def flaky_news(t, m, db=None, user_id=None):
        news_calls["count"] += 1
        if news_calls["count"] < 3:
            raise ProviderError("Temporary Yahoo timeout")
        return _fake_news(t, m)

    def no_fundamental(t, m):
        raise NoDataError("No financials for TEST")

    monkeypatch.setattr(supervisor, "analyze_fundamentals", no_fundamental)
    monkeypatch.setattr(supervisor.market_data, "fetch_history", lambda t, m, p: _fake_history(t, m))
    monkeypatch.setattr(supervisor, "analyze_company_news", flaky_news)

    r = tc.post("/research", json={"ticker": "TEST", "market": "NASDAQ", "requested_period": "1Y"})
    assert r.status_code == 201
    task = r.json()
    assert task["status"] == "Completed"
    assert news_calls["count"] == 3

    detail = tc.get(f"/research/{task['task_id']}").json()
    by_name = {a["agent_name"]: a for a in detail["agent_results"]}

    # NoDataError is not retried
    assert by_name["fundamental"]["status"] == "unavailable"
    assert by_name["fundamental"]["output_json"]["attempts"] == 1
    assert "No financials for TEST" in by_name["fundamental"]["error_message"]

    # News succeeded on 3rd attempt
    assert by_name["news"]["status"] == "ok"
    assert by_name["news"]["output_json"]["attempts"] == 3

    # Risk still succeeded and flagged missing fundamental output
    assert by_name["risk"]["status"] == "ok"
    missing = by_name["risk"]["output_json"]["data"]["missing_or_outdated"]
    assert any("Fundamental analysis output was unavailable" in m for m in missing)


def test_supervisor_marks_task_failed_when_all_agents_fail(client_and_db, monkeypatch):
    tc = client_and_db
    monkeypatch.setattr(
        supervisor, "analyze_fundamentals", lambda t, m: (_ for _ in ()).throw(ProviderError("down"))
    )
    monkeypatch.setattr(
        supervisor.market_data,
        "fetch_history",
        lambda t, m, p: (_ for _ in ()).throw(ProviderError("down")),
    )
    monkeypatch.setattr(
        supervisor,
        "analyze_company_news",
        lambda t, m, db=None, user_id=None: (_ for _ in ()).throw(ProviderError("down")),
    )

    r = tc.post("/research", json={"ticker": "FAIL", "market": "NASDAQ", "requested_period": "1Y"})
    assert r.status_code == 201
    task = r.json()
    assert task["status"] == "Failed"

    db = tc.Session()
    results = db.query(AgentResult).filter(AgentResult.task_id == task["task_id"]).all()
    assert len(results) == 4
    assert all(res.status == "failed" for res in results)
    db.close()


def test_supervisor_demo_simulate_modes(client_and_db, monkeypatch):
    tc = client_and_db
    monkeypatch.setattr(supervisor, "analyze_fundamentals", _fake_fundamental)
    monkeypatch.setattr(supervisor.market_data, "fetch_history", lambda t, m, p: _fake_history(t, m))
    monkeypatch.setattr(
        supervisor, "analyze_company_news", lambda t, m, db=None, user_id=None: _fake_news(t, m)
    )

    # 1. Transient retry demo mode -> news succeeds on attempt 2/3
    r1 = tc.post(
        "/research",
        json={"ticker": "AAPL", "market": "NASDAQ", "simulate_mode": "transient_news_retry"},
    )
    assert r1.status_code == 201
    d1 = tc.get(f"/research/{r1.json()['task_id']}").json()
    news1 = next(a for a in d1["agent_results"] if a["agent_name"] == "news")
    assert news1["status"] == "ok"
    assert news1["output_json"]["attempts"] == 2
    assert news1["output_json"]["duration_ms"] is not None

    # 2. Missing news demo mode -> news unavailable on attempt 1/3, rest succeed
    r2 = tc.post(
        "/research",
        json={"ticker": "AAPL", "market": "NASDAQ", "simulate_mode": "missing_news"},
    )
    assert r2.status_code == 201
    d2 = tc.get(f"/research/{r2.json()['task_id']}").json()
    news2 = next(a for a in d2["agent_results"] if a["agent_name"] == "news")
    assert news2["status"] == "unavailable"
    assert news2["output_json"]["attempts"] == 1
