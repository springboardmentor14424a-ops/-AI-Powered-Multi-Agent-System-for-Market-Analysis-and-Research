"""
Module 5 Verification Suite: News and Sentiment Analysis Agent
Verifies:
1. Serialized ML model artifact (trained strictly on yiogrdg/FinancialPhraseBank) loads and achieves >= 79% held-out test accuracy.
2. Live retrieval from permitted sources (Yahoo Finance API/RSS, Google News RSS, SEC EDGAR) for US & Indian equities.
3. Event categorization (Acquisition/M&A, Earnings, Regulatory, Capital Actions) & Official Announcement detection.
4. Conflicting reports detection and speculative/uncertain wording detection.
5. Investor-impact summary generation + attached source links & publication dates.
6. FastAPI router HTTP responses via ASGI test client.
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
from services.news_sentiment import (
    _build_corporate_event_summaries,
    _detect_conflicts,
    _extract_event_metadata,
    _extract_uncertainty,
    analyze_company_news_and_sentiment,
    classify_texts_batch,
    get_sentiment_model_metadata,
)


def test_ml_artifact_and_inference():
    meta = get_sentiment_model_metadata()
    assert meta["dataset_name"] == "yiogrdg/FinancialPhraseBank"
    test_acc = meta["best_metrics"]["test_accuracy"]
    assert test_acc >= 0.79, f"Expected >= 0.79 accuracy, got {test_acc}"
    assert len(meta["benchmark_results"]) >= 10

    preds = classify_texts_batch([
        "Operating profit increased by 25% driven by strong demand",
        "Company reported sharp decline in net income and cut jobs",
        "The annual general meeting will be held next month",
    ])
    assert len(preds) == 3
    assert preds[0]["sentiment"] == "positive"
    assert preds[1]["sentiment"] == "negative"
    assert preds[2]["sentiment"] == "neutral"
    for p in preds:
        assert abs(sum(p["probabilities"].values()) - 1.0) < 0.02
    print(f"[PASS] ML Artifact Check: {meta['model_name']} (test_accuracy={test_acc:.4f}, {len(meta['benchmark_results'])} benchmarked models)")


def test_events_conflicts_and_uncertainty_logic():
    acq_item = {
        "title": "Acme Corp announces strategic acquisition of Beta AI for $2.5B",
        "summary": "Official press release confirming merger completion.",
        "source": "PR Newswire",
        "is_official_hint": True,
    }
    primary, keys, is_off = _extract_event_metadata(acq_item)
    assert "acquisition" in keys
    assert primary == "Acquisition / M&A"
    assert is_off is True

    reg_item = {
        "title": "DOJ opens antitrust investigation and imposes regulatory fine",
        "summary": "",
        "source": "Reuters",
        "is_official_hint": False,
    }
    _, reg_keys, _ = _extract_event_metadata(reg_item)
    assert "regulatory" in reg_keys

    uncertain_item = {
        "title": "Company reportedly in talks for potential buyout, sources say",
        "summary": "Details remain unconfirmed and preliminary.",
    }
    markers = _extract_uncertainty(uncertain_item)
    assert "reportedly" in markers
    assert any(m in markers for m in ("in talks", "sources say", "unconfirmed", "preliminary"))

    sample_articles = [
        {
            "id": "art-1",
            "title": "Acme Corp announces $2.5B acquisition boosting cloud growth outlook",
            "summary": "",
            "source": "SEC EDGAR Official Filing",
            "source_url": "https://www.sec.gov/Archives/edgar/data/123/test.htm",
            "published_display": "2026-12-01",
            "sentiment": "positive",
            "confidence": 0.88,
            "primary_event": "Acquisition / M&A",
            "event_keys": ["acquisition"],
            "is_official_announcement": True,
        },
        {
            "id": "art-2",
            "title": "Analysts warn Acme acquisition integration costs threaten profit margins",
            "summary": "",
            "source": "MarketWatch",
            "source_url": "https://www.marketwatch.com/story/test",
            "published_display": "2026-12-02",
            "sentiment": "negative",
            "confidence": 0.79,
            "primary_event": "Acquisition / M&A",
            "event_keys": ["acquisition"],
            "is_official_announcement": False,
        },
    ]

    conflict_report = _detect_conflicts(sample_articles, "Acme", "ACME")
    assert conflict_report["conflict_detected"] is True
    assert len(conflict_report["conflicts"]) >= 1
    assert conflict_report["conflicts"][0]["topic"] == "Acquisition / M&A"

    summaries = _build_corporate_event_summaries(sample_articles, "Acme Corp")
    acq_summary = next(s for s in summaries if s["event_key"] == "acquisition")
    assert "Why this matters to investors:" in acq_summary["investor_impact"]
    assert len(acq_summary["investor_catalysts"]) >= 2
    assert acq_summary["risk_watch"].startswith("Key ")
    assert len(acq_summary["highlights"]) == 2
    assert acq_summary["source"] == "SEC EDGAR Official Filing"
    assert acq_summary["source_url"].startswith("https://")
    print("[PASS] Event Classification, Investor Impact, Conflict & Uncertainty Unit Checks")


async def _dummy_db():
    yield None


async def test_live_retrieval_and_fastapi_routes():
    # Direct service check on US + Indian stocks
    aapl = await analyze_company_news_and_sentiment(
        ticker="AAPL", company_name="Apple Inc.", market="NASDAQ", sector="Technology"
    )
    assert aapl["total_articles"] >= 5, f"Expected >=5 live AAPL articles, got {aapl['total_articles']}"
    assert "SEC EDGAR API" in aapl["sources_queried"] or aapl["event_counts"]["official_announcements"] >= 1
    for art in aapl["articles"]:
        assert art["sentiment"] in {"positive", "neutral", "negative"}
        assert art["source_url"].startswith(("http://", "https://"))
        assert art["published_display"]
        assert art["source"]

    reliance = await analyze_company_news_and_sentiment(
        ticker="RELIANCE.NS", company_name="Reliance Industries Limited", market="NSE", sector="Energy"
    )
    assert reliance["total_articles"] >= 5, f"Expected >=5 live RELIANCE.NS articles, got {reliance['total_articles']}"

    # ASGI FastAPI router checks
    app.dependency_overrides[get_db] = _dummy_db
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            r_meta = await client.get("/api/agent/news/model/info")
            assert r_meta.status_code == 200
            assert r_meta.json()["best_metrics"]["test_accuracy"] >= 0.79

            r_news = await client.get("/api/agent/news/MSFT", params={"market": "NASDAQ", "company_name": "Microsoft Corporation"})
            assert r_news.status_code == 200
            payload = r_news.json()
            assert payload["ticker"] == "MSFT"
            assert payload["total_articles"] >= 5
            assert "overall_sentiment" in payload
            assert "conflicting_reports" in payload
            assert "uncertain_information" in payload
            assert "corporate_event_summaries" in payload
    finally:
        app.dependency_overrides.clear()

    print(
        f"[PASS] Live API + FastAPI Router Check: AAPL={aapl['total_articles']} items "
        f"({aapl['overall_sentiment']['label']}), RELIANCE.NS={reliance['total_articles']} items "
        f"({reliance['overall_sentiment']['label']}), MSFT={payload['total_articles']} items "
        f"({payload['overall_sentiment']['label']})"
    )


if __name__ == "__main__":
    test_ml_artifact_and_inference()
    test_events_conflicts_and_uncertainty_logic()
    asyncio.run(test_live_retrieval_and_fastapi_routes())
    print("\nALL MODULE 5 VERIFICATION CHECKS PASSED!")
