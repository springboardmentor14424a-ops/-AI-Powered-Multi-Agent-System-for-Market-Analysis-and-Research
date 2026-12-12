"""Sentiment agent: scores news headlines and official announcements with the trained
classifier (or keyword fallback), summarizes corporate events, and flags conflicts/uncertainty."""
from __future__ import annotations

from ..analysis.news_sentiment import analyze_news_sentiment
from ..data.news import NewsData
from .base import AgentResult, clip, unavailable

NAME = "Sentiment"


def analyze(
    news: NewsData,
    days: int,
    market: str = "",
    ticker: str = "",
    company_name: str = "",
    period_label: str | None = None,
) -> AgentResult:
    if news.frame.empty:
        return unavailable(NAME, "No headlines found.")

    try:
        ns = analyze_news_sentiment(
            news,
            days,
            market=market,
            ticker=ticker,
            company_name=company_name,
            period_label=period_label,
        )
    except ValueError as e:
        return unavailable(NAME, str(e))

    score = clip(ns.score)
    mean_score = sum(a.score for a in ns.articles) / len(ns.articles)
    metrics = {
        "articles": ns.counts["total"],
        "positive": ns.counts["positive"],
        "neutral": ns.counts["neutral"],
        "negative": ns.counts["negative"],
        "mean": mean_score,
        "event_counts": ns.event_counts,
        "analysis": ns.to_dict(),
    }

    return AgentResult(
        NAME,
        score,
        ns.label,
        ns.summary_points,
        ns.sources,
        ns.warnings,
        metrics,
    )
