import pandas as pd

import helpers
from app.agents import sentiment as sentiment_agent
from app.analysis.news_sentiment import (
    NEWS_DISCLAIMER,
    analyze_news_sentiment,
    classify_event_category,
    is_uncertain_text,
)
from app.data import news as news_data
from app.data.news import NewsData


def _rich_news(rows: list[dict]) -> NewsData:
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["date"])
    return NewsData(df, ["Yahoo Finance live headlines", "SEC EDGAR official filings"])


def test_event_classification_earnings_acquisition_regulatory():
    assert classify_event_category("Acme Corp announces $4B acquisition of CloudCo") == "acquisition"
    assert classify_event_category("Acme reports record Q3 earnings and raises full-year guidance") == "earnings"
    assert classify_event_category("SEC opens regulatory probe into disclosures; company faces fine") == "regulatory"
    assert classify_event_category("Board appoints new CEO and approves share buyback") == "leadership_ops"
    assert classify_event_category("Shares trade steady ahead of weekend market close") == "market_commentary"

    assert is_uncertain_text("Acme reportedly exploring potential deal, sources say")
    assert not is_uncertain_text("Acme completes acquisition of CloudCo on Tuesday")


def test_news_sentiment_summarizes_events_links_dates_and_investor_impact():
    nd = _rich_news(
        [
            {
                "date": "2026-11-28",
                "title": "Acme Corp announces acquisition of DataGrid AI to expand cloud profit growth",
                "url": "https://www.businesswire.com/news/acme-acquisition",
                "publisher": "Business Wire",
                "summary": "Official press release detailing the $2.1B acquisition and expected margin expansion.",
                "is_official": True,
            },
            {
                "date": "2026-11-25",
                "title": "Acme beats Q3 earnings estimates as profit surges to record high",
                "url": "https://finance.yahoo.com/news/acme-q3-earnings",
                "publisher": "Yahoo Finance",
                "summary": "Quarterly revenue and EPS topped analyst consensus.",
                "is_official": False,
            },
            {
                "date": "2026-11-20",
                "title": "Regulators approve Acme expansion license after compliance review",
                "url": "https://www.sec.gov/Archives/edgar/data/1/0001/doc.htm",
                "publisher": "SEC EDGAR",
                "summary": "Form 8-K regulatory approval filing.",
                "is_official": True,
            },
        ]
    )

    res = analyze_news_sentiment(nd, 90, market="NASDAQ", ticker="ACME", company_name="Acme Corp")
    assert res.label == "Positive"
    assert res.counts == {"total": 3, "positive": 3, "neutral": 0, "negative": 0}
    assert res.event_counts["acquisition"] == 1
    assert res.event_counts["earnings"] == 1
    assert res.event_counts["regulatory"] == 1
    assert res.event_counts["official_announcements"] == 2
    assert res.disclaimer == NEWS_DISCLAIMER

    acq_ev = next(e for e in res.corporate_events if e.category == "acquisition")
    assert acq_ev.url == "https://www.businesswire.com/news/acme-acquisition"
    assert acq_ev.date == "2026-11-28"
    assert acq_ev.is_official is True
    assert "market share" in acq_ev.investor_impact.lower() or "acquisition" in acq_ev.investor_impact.lower()

    agent_res = sentiment_agent.analyze(nd, 90, market="NASDAQ", ticker="ACME", company_name="Acme Corp")
    assert agent_res.available and agent_res.label == "Positive"
    assert "analysis" in agent_res.metrics


def test_conflicting_reports_and_uncertain_information_detection():
    nd = _rich_news(
        [
            {
                "date": "2026-11-29",
                "title": "Acme acquisition boosts long-term profit growth outlook",
                "url": "https://example.com/pos-acq",
                "publisher": "MarketWatch",
                "summary": "Analysts upgrade shares on strong acquisition synergies.",
                "is_official": False,
            },
            {
                "date": "2026-11-28",
                "title": "Acme acquisition faces antitrust lawsuit and potential fine, analysts downgrade",
                "url": "https://example.com/neg-acq",
                "publisher": "Reuters",
                "summary": "Regulatory challenge creates deal risk.",
                "is_official": False,
            },
            {
                "date": "2026-11-27",
                "title": "Acme reportedly in talks for unconfirmed stake sale, sources say",
                "url": "https://example.com/rumor",
                "publisher": "Financial Post",
                "summary": "Unconfirmed talks may or might conclude next quarter.",
                "is_official": False,
            },
        ]
    )

    res = analyze_news_sentiment(nd, 90, market="NASDAQ", ticker="ACME", company_name="Acme Corp")
    conflict_types = {c["type"] for c in res.conflicts_and_uncertainties}
    assert "conflicting_sentiment" in conflict_types
    assert "category_conflict" in conflict_types
    assert "uncertain_reporting" in conflict_types
    assert any(a.uncertain for a in res.articles)


def test_live_news_extracts_urls_publishers_and_official_press_releases(monkeypatch):
    class FakeTicker:
        def __init__(self, symbol):
            self.news = [
                {
                    "content": {
                        "title": "Company announces major acquisition and strategic partnership",
                        "pubDate": "2026-11-30T14:00:00Z",
                        "contentType": "PRESS_RELEASE",
                        "summary": "Official press release summary.",
                        "provider": {"displayName": "Business Wire"},
                        "canonicalUrl": {"url": "https://www.businesswire.com/release/123"},
                    }
                },
                {
                    "title": "Analysts review quarterly earnings momentum for the stock",
                    "providerPublishTime": 1764374400,
                    "publisher": "Yahoo Finance",
                    "link": "https://finance.yahoo.com/news/456",
                },
            ]

    import yfinance

    monkeypatch.setattr(yfinance, "Ticker", FakeTicker)
    df = news_data.fetch_live_news("AAPL")
    assert len(df) == 2
    pr_row = df[df["publisher"] == "Business Wire"].iloc[0]
    assert pr_row["url"] == "https://www.businesswire.com/release/123"
    assert bool(pr_row["is_official"]) is True


def test_sec_submissions_parser_builds_official_announcements():
    submissions = {
        "filings": {
            "recent": {
                "form": ["8-K", "10-Q", "4"],
                "filingDate": ["2026-11-25", "2026-11-01", "2026-10-20"],
                "accessionNumber": ["0000320193-26-000101", "0000320193-26-000090", "0000320193-26-000050"],
                "primaryDocument": ["a8k.htm", "a10q.htm", "form4.xml"],
                "primaryDocDescription": ["8-K", "10-Q", "4"],
                "items": [["2.02", "2.01"], [], []],
            }
        }
    }
    df = news_data.parse_sec_submissions(submissions, 320193, "Apple Inc.")
    assert len(df) == 2  # Form 4 excluded
    assert bool(df.iloc[-1]["is_official"]) is True
    assert "sec.gov/Archives/edgar/data/320193/" in df.iloc[-1]["url"]
    assert "Acquisition" in df.iloc[-1]["title"] or "Results of Operations" in df.iloc[-1]["title"]


def test_news_endpoint_direct_and_retrieval_logging(monkeypatch):
    from app.database import SessionLocal, init_db
    from app.models import DataRetrieval, User
    from app.routers.market_data import news_sentiment

    rich = _rich_news(
        [
            {
                "date": "2026-12-01",
                "title": "TCS beats Q3 earnings estimates as profit surges",
                "url": "https://example.com/tcs-1",
                "publisher": "Economic Times",
                "summary": "Strong revenue growth across cloud services.",
                "is_official": False,
            },
            {
                "date": "2026-11-29",
                "title": "TCS announces acquisition of European engineering firm",
                "url": "https://example.com/tcs-2",
                "publisher": "PR Newswire",
                "summary": "Official announcement of strategic acquisition.",
                "is_official": True,
            },
            {
                "date": "2026-11-27",
                "title": "TCS faces regulatory compliance inquiry in overseas unit",
                "url": "https://example.com/tcs-3",
                "publisher": "Reuters",
                "summary": "Inquiry reportedly pending review.",
                "is_official": False,
            },
        ]
    )
    monkeypatch.setattr("app.data.news.get_news", lambda m, t, c: rich)

    init_db()
    with SessionLocal() as db:
        user = User(full_name="News User", email="news_direct@example.com", password_hash=None)
        db.add(user)
        db.commit()
        db.refresh(user)

        res = news_sentiment(market="NSE", ticker="TCS", period="6 months", user=user, db=db)
        assert res["market"] == "NSE" and res["ticker"] == "TCS"
        analysis = res["analysis"]
        assert analysis["counts"]["total"] == 3
        assert len(analysis["corporate_events"]) >= 2
        assert len(analysis["conflicts_and_uncertainties"]) >= 1
        assert all(a["url"].startswith("https://") for a in analysis["articles"])

        logged = db.query(DataRetrieval).filter_by(user_id=user.id, dataset="news").one()
        assert logged.ticker == "TCS" and logged.rows == 3
