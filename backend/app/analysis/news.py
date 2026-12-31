import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import joblib
from pydantic import BaseModel

MODEL_PATH = Path(__file__).resolve().parents[2] / "ml" / "models" / "news_sentiment_model.joblib"
_sentiment_model = None

POSITIVE_WORDS = {
    "beat", "beats", "beating", "growth", "surge", "surges", "surged", "rally", "rallies",
    "profit", "profits", "profitable", "record", "upgrade", "upgraded", "outperform", "bullish",
    "strong", "stronger", "gain", "gains", "soar", "soars", "soared", "expand", "expansion",
    "buyback", "dividend", "approval", "approved", "breakthrough", "partnership", "win", "wins",
    "exceeds", "exceeded", "optimistic", "boost", "boosted", "higher", "upside",
}

NEGATIVE_WORDS = {
    "miss", "misses", "missed", "drop", "drops", "dropped", "fall", "falls", "fell", "plunge",
    "plunges", "loss", "losses", "downgrade", "downgraded", "underperform", "bearish", "weak",
    "weaker", "decline", "declines", "declined", "lawsuit", "investigation", "probe", "fine",
    "fined", "penalty", "recall", "layoff", "layoffs", "cut", "cuts", "warning", "warns",
    "slump", "slumps", "risk", "risks", "threat", "existential", "delay", "delayed", "lower",
    "downside", "fraud", "default", "bankruptcy", "selloff",
}

EVENT_PATTERNS = [
    ("earnings", re.compile(r"\b(earnings|eps|quarterly|q[1-4]|revenue|guidance|results|profit)\b", re.I)),
    ("acquisition", re.compile(r"\b(acquir\w*|acquisition|merger|merge|buyout|takeover|stake)\b", re.I)),
    ("regulatory", re.compile(r"\b(sec|fda|ftc|doj|antitrust|regulat\w*|lawsuit|probe|investigation|fine|compliance)\b", re.I)),
    ("dividend_buyback", re.compile(r"\b(dividend|buyback|repurchase|split)\b", re.I)),
    ("leadership", re.compile(r"\b(ceo|cfo|executive|board|appoint\w*|resign\w*|step down)\b", re.I)),
]


EVENT_RELEVANCE = {
    "earnings": "Earnings results and guidance directly affect valuation multiples, profitability expectations, and near-term price volatility.",
    "acquisition": "Mergers and acquisitions can reshape revenue growth, market share, and debt levels, while introducing integration and valuation risks.",
    "regulatory": "Regulatory probes, fines, or legal actions can lead to financial penalties, operational constraints, or reputational impact.",
    "dividend_buyback": "Dividends and share buybacks signal capital-allocation priorities and directly affect shareholder cash returns.",
    "leadership": "Executive or board transitions can influence strategic direction, execution continuity, and investor confidence.",
}


class EventHighlight(BaseModel):
    event_type: str
    headline: str
    summary: str | None = None
    source_name: str | None = None
    source_url: str | None = None
    published_at: str | None = None
    investor_relevance: str


class NewsArticle(BaseModel):
    title: str
    summary: str | None = None
    publisher: str | None = None
    url: str | None = None
    published_at: str | None = None
    sentiment: Literal["positive", "negative", "neutral"]
    sentiment_score: float
    event_type: str | None = None


class NewsSentimentAnalysis(BaseModel):
    ticker: str
    symbol: str
    market: str
    source: str
    retrieved_at: datetime
    available: bool
    article_count: int
    overall_sentiment: Literal["positive", "negative", "neutral", "mixed", "unavailable"]
    sentiment_counts: dict[str, int]
    conflicting_reports: bool
    conflict_summary: str | None = None
    key_events: list[str]
    event_highlights: list[EventHighlight] = []
    articles: list[NewsArticle]
    summary: str
    limitations: list[str]


def _load_model():
    global _sentiment_model
    if _sentiment_model is None and MODEL_PATH.exists():
        _sentiment_model = joblib.load(MODEL_PATH)
    return _sentiment_model


def classify_sentiment(text: str) -> tuple[Literal["positive", "negative", "neutral"], float]:
    """Classify financial headline/summary text into positive, negative, or neutral."""
    clean = (text or "").strip()
    if not clean:
        return "neutral", 0.0

    model = _load_model()
    if model is not None:
        try:
            pred = str(model.predict([clean])[0]).lower()
            if pred in ("positive", "negative", "neutral"):
                score = 0.0
                if hasattr(model, "predict_proba"):
                    probs = model.predict_proba([clean])[0]
                    score = round(float(max(probs)), 3)
                return pred, score  # type: ignore[return-value]
        except Exception:
            pass

    tokens = re.findall(r"[a-z]+", clean.lower())
    pos = sum(1 for t in tokens if t in POSITIVE_WORDS)
    neg = sum(1 for t in tokens if t in NEGATIVE_WORDS)
    total = pos + neg
    if total == 0:
        return "neutral", 0.0
    score = round((pos - neg) / total, 3)
    if pos > neg:
        return "positive", score
    if neg > pos:
        return "negative", score
    return "neutral", 0.0


def detect_event_type(text: str) -> str | None:
    for event_name, pattern in EVENT_PATTERNS:
        if pattern.search(text or ""):
            return event_name
    return None


def analyze_news(raw_news: dict, ticker: str, market: str) -> NewsSentimentAnalysis:
    symbol = raw_news.get("symbol", ticker.strip().upper())
    source = raw_news.get("source", "Yahoo Finance (via yfinance)")
    retrieved_at = raw_news.get("retrieved_at") or datetime.now(timezone.utc)
    raw_items = raw_news.get("items") or []

    limitations = [
        "News coverage depends on Yahoo Finance feed availability and may omit local or paywalled sources.",
        "Automated sentiment reflects headline/summary tone and is not investment advice.",
    ]

    if not raw_items:
        return NewsSentimentAnalysis(
            ticker=ticker.strip().upper(),
            symbol=symbol,
            market=market,
            source=source,
            retrieved_at=retrieved_at,
            available=False,
            article_count=0,
            overall_sentiment="unavailable",
            sentiment_counts={"positive": 0, "negative": 0, "neutral": 0},
            conflicting_reports=False,
            conflict_summary=None,
            key_events=[],
            articles=[],
            summary=f"No recent news articles were returned for {symbol}.",
            limitations=limitations + ["No recent news items were available from the provider."],
        )

    articles: list[NewsArticle] = []
    counts = {"positive": 0, "negative": 0, "neutral": 0}
    events_seen: list[str] = []
    event_highlights: list[EventHighlight] = []

    for item in raw_items:
        title = (item.get("title") or "").strip()
        if not title:
            continue
        summary = (item.get("summary") or "").strip() or None
        combined = f"{title}. {summary or ''}"
        sentiment, score = classify_sentiment(combined)
        event_type = detect_event_type(combined)
        counts[sentiment] += 1
        if event_type and event_type not in events_seen:
            events_seen.append(event_type)
            event_highlights.append(
                EventHighlight(
                    event_type=event_type,
                    headline=title,
                    summary=summary,
                    source_name=item.get("publisher"),
                    source_url=item.get("url"),
                    published_at=item.get("published_at"),
                    investor_relevance=EVENT_RELEVANCE.get(
                        event_type,
                        "Corporate announcements can shift market expectations and risk perception.",
                    ),
                )
            )

        articles.append(
            NewsArticle(
                title=title,
                summary=summary,
                publisher=item.get("publisher"),
                url=item.get("url"),
                published_at=item.get("published_at"),
                sentiment=sentiment,
                sentiment_score=score,
                event_type=event_type,
            )
        )

    n = len(articles)
    if n == 0:
        return NewsSentimentAnalysis(
            ticker=ticker.strip().upper(),
            symbol=symbol,
            market=market,
            source=source,
            retrieved_at=retrieved_at,
            available=False,
            article_count=0,
            overall_sentiment="unavailable",
            sentiment_counts=counts,
            conflicting_reports=False,
            conflict_summary=None,
            key_events=[],
            articles=[],
            summary=f"No usable news headlines were returned for {symbol}.",
            limitations=limitations + ["Returned news items had empty titles."],
        )

    pos, neg, neu = counts["positive"], counts["negative"], counts["neutral"]
    conflicting = (pos >= 2 and neg >= 2) or (pos > 0 and neg > 0 and min(pos, neg) / n >= 0.25)
    conflict_summary = None
    if conflicting:
        conflict_summary = (
            f"Conflicting coverage detected: {pos} positive vs {neg} negative articles out of {n}."
        )

    if conflicting and abs(pos - neg) <= 1:
        overall: Literal["positive", "negative", "neutral", "mixed", "unavailable"] = "mixed"
    elif pos > neg and pos >= neu:
        overall = "positive"
    elif neg > pos and neg >= neu:
        overall = "negative"
    elif pos > neg and pos >= 2:
        overall = "positive"
    elif neg > pos and neg >= 2:
        overall = "negative"
    else:
        overall = "neutral"

    summary_text = (
        f"Analyzed {n} recent articles for {symbol}: {pos} positive, {neg} negative, {neu} neutral "
        f"(overall: {overall})."
    )
    if events_seen:
        summary_text += f" Key themes: {', '.join(events_seen)}."
    if conflict_summary:
        summary_text += f" {conflict_summary}"

    return NewsSentimentAnalysis(
        ticker=ticker.strip().upper(),
        symbol=symbol,
        market=market,
        source=source,
        retrieved_at=retrieved_at,
        available=True,
        article_count=n,
        overall_sentiment=overall,
        sentiment_counts=counts,
        conflicting_reports=conflicting,
        conflict_summary=conflict_summary,
        key_events=events_seen,
        event_highlights=event_highlights,
        articles=articles,
        summary=summary_text,
        limitations=limitations,
    )
