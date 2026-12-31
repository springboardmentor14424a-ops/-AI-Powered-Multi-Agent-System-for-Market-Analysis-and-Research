from datetime import datetime, timezone

from app.analysis.news import analyze_news, classify_sentiment, detect_event_type


def test_classify_sentiment_positive_negative_neutral():
    pos_label, pos_score = classify_sentiment("Company beats earnings and surges on record profit growth")
    neg_label, neg_score = classify_sentiment("Firm faces regulatory probe and lawsuit after earnings miss")
    neu_label, _ = classify_sentiment("Company announces annual shareholder meeting date")

    assert pos_label == "positive"
    assert pos_score > 0
    assert neg_label == "negative"
    assert neg_score < 0
    assert neu_label == "neutral"


def test_detect_event_type():
    assert detect_event_type("Q3 quarterly earnings beat expectations") == "earnings"
    assert detect_event_type("Firm announces $2B acquisition of rival") == "acquisition"
    assert detect_event_type("SEC opens antitrust investigation") == "regulatory"
    assert detect_event_type("Board approves share buyback and dividend") == "dividend_buyback"


def test_analyze_news_empty_is_unavailable_not_invented():
    raw = {
        "ticker": "TEST",
        "symbol": "TEST.NS",
        "market": "NSE",
        "source": "Yahoo Finance (via yfinance)",
        "retrieved_at": datetime.now(timezone.utc),
        "items": [],
    }
    res = analyze_news(raw, "TEST", "NSE")
    assert res.available is False
    assert res.overall_sentiment == "unavailable"
    assert res.article_count == 0
    assert res.articles == []


def test_analyze_news_detects_conflicting_reports_and_preserves_sources():
    raw = {
        "ticker": "AAPL",
        "symbol": "AAPL",
        "market": "NASDAQ",
        "source": "Yahoo Finance (via yfinance)",
        "retrieved_at": datetime.now(timezone.utc),
        "items": [
            {
                "title": "Apple beats quarterly earnings with record profit surge",
                "summary": "Strong growth across services.",
                "publisher": "Reuters",
                "url": "https://example.com/1",
                "published_at": "2026-12-30T10:00:00Z",
            },
            {
                "title": "Apple faces antitrust lawsuit and regulatory probe",
                "summary": "Regulators warn of potential fine.",
                "publisher": "Bloomberg",
                "url": "https://example.com/2",
                "published_at": "2026-12-30T12:00:00Z",
            },
        ],
    }
    res = analyze_news(raw, "AAPL", "NASDAQ")
    assert res.available is True
    assert res.article_count == 2
    assert res.conflicting_reports is True
    assert res.overall_sentiment == "mixed"
    assert "earnings" in res.key_events
    assert "regulatory" in res.key_events
    assert res.articles[0].url == "https://example.com/1"
    assert res.articles[1].published_at == "2026-12-30T12:00:00Z"


def test_news_endpoint_records_sources_without_error(monkeypatch):
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.database import Base, get_db
    from app.deps import get_current_user
    from app.main import app
    from app.models import SourceDocument, User
    from app.services import news_agent

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    db = TestingSession()
    user = User(full_name="Test", email="news@example.com", password_hash="x")
    db.add(user)
    db.commit()
    db.refresh(user)
    uid = user.user_id
    db.close()

    def override_db():
        s = TestingSession()
        try:
            yield s
        finally:
            s.close()

    def override_user():
        s = TestingSession()
        try:
            return s.get(User, uid)
        finally:
            s.close()

    monkeypatch.setattr(
        news_agent.market_data,
        "fetch_news",
        lambda ticker, market, limit=15: {
            "ticker": ticker,
            "symbol": f"{ticker}.NS",
            "market": market,
            "source": "Yahoo Finance (via yfinance)",
            "retrieved_at": datetime.now(timezone.utc),
            "items": [
                {
                    "title": "TCS beats quarterly profit expectations",
                    "summary": "Strong growth.",
                    "publisher": "Reuters",
                    "url": "https://example.com/tcs-1",
                    "published_at": "2026-12-30T10:00:00Z",
                }
            ],
        },
    )

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = override_user
    try:
        with TestClient(app) as tc:
            r = tc.get("/news/TCS?market=NSE")
            assert r.status_code == 200
            body = r.json()
            assert body["article_count"] == 1
            assert body["overall_sentiment"] == "positive"

        check_db = TestingSession()
        assert check_db.query(SourceDocument).count() == 1
        check_db.close()
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
