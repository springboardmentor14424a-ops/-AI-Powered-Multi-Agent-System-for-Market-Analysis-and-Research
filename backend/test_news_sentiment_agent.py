import os

os.environ["DISABLE_SQLALCHEMY_CEXT"] = "1"
os.environ["ENABLE_LIVE_FINANCE_API"] = "0"

from fastapi.testclient import TestClient
from app.main import app
from app.services.news_sentiment_analyzer import NewsSentimentAnalysisEngine
from app.services.agent_engine import SentimentAgent


def test_catalog_news_and_announcements():
    res = NewsSentimentAnalysisEngine.analyze(ticker="RELIANCE", market="NSE")
    assert res["ticker"] == "RELIANCE"
    assert res["market"] == "NSE"
    assert res["overall_sentiment"] in ["Positive", "Negative", "Neutral"]
    assert 0 <= res["sentiment_score"] <= 100
    assert len(res["permitted_sources"]) >= 5
    assert len(res["official_announcements"]) >= 1
    assert len(res["news_articles"]) >= 1
    assert res["event_counts"]["earnings_announcements"] >= 1
    assert res["event_counts"]["acquisitions"] >= 1
    assert res["event_counts"]["regulatory_developments"] >= 1

    # Verify source links, publication dates, and sentiment classification on every item
    all_items = res["official_announcements"] + res["news_articles"]
    for item in all_items:
        assert item["sentiment"] in ["Positive", "Negative", "Neutral"]
        assert item["source_name"]
        assert item["url"]
        assert item["published_at"]
        assert item["why_it_matters_to_investors"]

    # Should identify at least one conflict/uncertainty in the curated baseline
    assert len(res["conflicts_and_uncertainties"]) >= 1
    print(
        f"[PASS] Catalog News & Sentiment (RELIANCE): overall={res['overall_sentiment']} "
        f"({res['sentiment_score_display']}), items={res['total_items_analyzed']}, "
        f"conflicts/uncertainties={len(res['conflicts_and_uncertainties'])}"
    )


def test_acquisition_example_and_conflicts_detection():
    custom_items = [
        {
            "title": "Acme Tech announces $1.2B strategic acquisition of CloudScale AI",
            "summary": "In an official SEC 8-K filing, Acme Tech confirmed an acquisition to expand enterprise AI revenue and margin.",
            "source_name": "SEC EDGAR Filings",
            "url": "https://www.sec.gov/edgar/acme-8k",
            "published_at": "2026-12-10T14:00:00Z",
            "is_official_announcement": True,
        },
        {
            "title": "Acme Tech beats Q4 earnings estimates with record profit growth",
            "summary": "Quarterly revenue and EPS beat Wall Street consensus on strong cloud demand.",
            "source_name": "Reuters",
            "url": "https://www.reuters.com/markets/acme-q4-earnings",
            "published_at": "2026-12-09T18:30:00Z",
            "is_official_announcement": False,
        },
        {
            "title": "Regulators open antitrust probe into Acme Tech acquisition; analysts warn of deal delay",
            "summary": "The FTC regulatory investigation could fine or delay closing of the acquisition, creating downside risk.",
            "source_name": "Bloomberg",
            "url": "https://www.bloomberg.com/news/acme-antitrust",
            "published_at": "2026-12-11T08:15:00Z",
            "is_official_announcement": False,
        },
        {
            "title": "Unconfirmed rumor claims Acme Tech may consider a secondary stock offering",
            "summary": "Reportedly, people familiar with the matter say management might explore dilution, pending confirmation.",
            "source_name": "Market Wire",
            "url": "",
            "published_at": None,
            "is_official_announcement": False,
        },
    ]

    res = NewsSentimentAnalysisEngine.analyze(
        ticker="ACME",
        market="NASDAQ",
        company_name="Acme Tech Inc.",
        custom_items=custom_items,
    )

    assert res["total_items_analyzed"] == 4
    assert res["sentiment_breakdown"]["positive"] >= 2
    assert res["sentiment_breakdown"]["negative"] >= 1
    assert res["sentiment_breakdown"]["neutral"] >= 1

    assert res["event_counts"]["earnings_announcements"] >= 1
    assert res["event_counts"]["acquisitions"] >= 2
    assert res["event_counts"]["regulatory_developments"] >= 1
    assert res["event_counts"]["official_announcements"] == 1

    # Verify acquisition key event summarizes announcement, source, and investor impact
    acq_events = [e for e in res["key_events"] if e["category"] == "Acquisition / M&A"]
    assert len(acq_events) == 1
    assert acq_events[0]["source_name"] == "SEC EDGAR Filings"
    assert acq_events[0]["url"] == "https://www.sec.gov/edgar/acme-8k"
    assert "investors" in acq_events[0]["why_it_matters_to_investors"].lower()

    # Verify conflict & uncertainty detection
    conflict_types = [c["type"] for c in res["conflicts_and_uncertainties"]]
    assert any("Conflicting" in t for t in conflict_types)
    assert any("Uncertain" in t for t in conflict_types)

    print(
        f"[PASS] Custom Audit (ACME): pos={res['sentiment_breakdown']['positive']}, "
        f"neg={res['sentiment_breakdown']['negative']}, neu={res['sentiment_breakdown']['neutral']}, "
        f"conflicts={len(res['conflicts_and_uncertainties'])}"
    )


def test_api_endpoints_and_sentiment_agent():
    client = TestClient(app)

    r_get = client.get("/api/v1/market/news-sentiment/INFY?market=NSE")
    assert r_get.status_code == 200
    data = r_get.json()
    assert data["ticker"] == "INFY"
    assert data["overall_sentiment"] in ["Positive", "Negative", "Neutral"]
    assert len(data["sources"]) >= 3
    print(f"[PASS] GET /api/v1/market/news-sentiment/INFY -> HTTP 200 ({data['overall_sentiment']}, {data['sentiment_score_display']})")

    r_post = client.post(
        "/api/v1/market/news-sentiment/audit",
        json={
            "ticker": "TCS",
            "market": "NSE",
            "company_name": "Tata Consultancy Services Ltd",
            "items": [
                {
                    "title": "TCS announces acquisition of European AI engineering firm",
                    "summary": "Official NSE filing confirms strategic acquisition to accelerate cloud and AI growth.",
                    "source_name": "NSE India Corporate Announcements",
                    "url": "https://www.nseindia.com/example",
                    "published_at": "2026-12-10T10:00:00Z",
                    "is_official_announcement": True,
                }
            ],
        },
    )
    assert r_post.status_code == 200
    post_data = r_post.json()
    assert post_data["ticker"] == "TCS"
    assert post_data["event_counts"]["acquisitions"] == 1
    assert post_data["official_announcements"][0]["sentiment"] == "Positive"
    print("[PASS] POST /api/v1/market/news-sentiment/audit -> HTTP 200")

    agent_out = SentimentAgent.analyze("AAPL", "NASDAQ")
    assert agent_out["agent_name"] == "Sentiment Agent"
    assert "overall_sentiment" in agent_out
    assert "key_events" in agent_out
    assert "conflicts_and_uncertainties" in agent_out
    print(f"[PASS] SentimentAgent.analyze -> {agent_out['overall_sentiment']} ({agent_out['sentiment_score']})")


if __name__ == "__main__":
    test_catalog_news_and_announcements()
    test_acquisition_example_and_conflicts_detection()
    test_api_endpoints_and_sentiment_agent()
    print("ALL MODULE 5 NEWS & SENTIMENT ANALYSIS AGENT TESTS PASSED!")
