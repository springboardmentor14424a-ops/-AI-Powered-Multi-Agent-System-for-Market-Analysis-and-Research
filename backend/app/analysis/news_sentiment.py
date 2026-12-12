"""Comprehensive news and corporate announcement sentiment analysis module.

Analyzes recent financial news and official company announcements for a stock:
  - Classifies each article as positive, negative, or neutral.
  - Summarizes important corporate events and official announcements.
  - Identifies earnings announcements, acquisitions, and regulatory developments,
    explaining why each event may matter to investors.
  - Preserves source links, publishers, and publication dates.
  - Flags conflicting reports and uncertain or unconfirmed information.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from ..data.news import NewsData
from ..data.sentiment_model import score_texts

MIN_ARTICLES = 3
MAX_ARTICLES = 300
NEUTRAL_BAND = 0.15

NEWS_DISCLAIMER = (
    "News sentiment and corporate event classifications are generated automatically from "
    "available headlines and filings. External coverage may be delayed, incomplete, or "
    "conflicting; verify critical announcements against primary exchange or regulatory filings."
)

CATEGORY_LABELS = {
    "earnings": "Earnings & Guidance",
    "acquisition": "Acquisitions & M&A",
    "regulatory": "Regulatory & Legal",
    "leadership_ops": "Leadership & Operations",
    "market_commentary": "Market Commentary",
}

_EVENT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "acquisition",
        re.compile(
            r"\b(acquir(?:e|es|ed|ing)|acquisition|merger|merge[sd]?|buyout|takeover|"
            r"stake\s+in|divest(?:iture|s|ed)?|spin-?off|joint\s+venture|m&a|form\s+s-4|2\.01)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "regulatory",
        re.compile(
            r"\b(sec\b|fda\b|ftc\b|doj\b|sebi\b|rbi\b|antitrust|regulator(?:y|s)?|regulation|"
            r"compliance|lawsuit|sue[sd]?|litigation|probe|investigation|subpoena|fine[sd]?|"
            r"penalty|penalties|settlement|tariff|approval|approved|delisting|form\s+8-k|3\.01|7\.01)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "earnings",
        re.compile(
            r"\b(earnings|quarter(?:ly)?|q[1-4]\b|eps\b|revenue|profit|net\s+income|guidance|"
            r"outlook|results|beats?\s+estimates|miss(?:es|ed)?\s+estimates|dividend|"
            r"form\s+10-q|form\s+10-k|2\.02)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "leadership_ops",
        re.compile(
            r"\b(ceo\b|cfo\b|chief\s+executive|board\s+of\s+directors|appoint(?:s|ed|ment)?|"
            r"resign(?:s|ed|ation)?|departure|layoffs?|restructur(?:e|ing)|contract|"
            r"partnership|collaboration|product\s+launch|expansion|buyback|repurchase|5\.02)\b",
            re.IGNORECASE,
        ),
    ),
]

_UNCERTAINTY_PATTERN = re.compile(
    r"\b(rumou?r(?:s|ed)?|reportedly|sources\s+say|people\s+familiar|unconfirmed|"
    r"alleged(?:ly)?|speculat(?:e|ion|ing)|considering|exploring|in\s+talks|"
    r"potential(?:ly)?|may\b|might\b|could\b|uncertain(?:ty)?|preliminary|pending|"
    r"subject\s+to|probe|investigation)\b",
    re.IGNORECASE,
)


def classify_event_category(text: str) -> str:
    for category, pattern in _EVENT_PATTERNS:
        if pattern.search(text):
            return category
    return "market_commentary"


def is_uncertain_text(text: str) -> bool:
    return bool(_UNCERTAINTY_PATTERN.search(text))


def _sentiment_label(score: float) -> str:
    if score > NEUTRAL_BAND:
        return "positive"
    if score < -NEUTRAL_BAND:
        return "negative"
    return "neutral"


def _investor_impact(category: str, sentiment: str, is_official: bool) -> str:
    prefix = "Official filing/announcement: " if is_official else ""
    if category == "acquisition":
        if sentiment == "positive":
            return (
                f"{prefix}Acquisitions can expand market share, product capabilities, or revenue scale, "
                "though investors still monitor purchase price, financing, and integration execution."
            )
        if sentiment == "negative":
            return (
                f"{prefix}Deal-related concerns (such as regulatory pushback, overpayment, or integration risk) "
                "can weigh on capital allocation expectations and near-term share volatility."
            )
        return (
            f"{prefix}M&A activity can materially reshape strategic growth and balance-sheet leverage; "
            "investors typically evaluate deal terms, synergies, and closing conditions."
        )
    if category == "earnings":
        if sentiment == "positive":
            return (
                f"{prefix}Stronger-than-expected revenue, profit, or guidance reinforces operating momentum "
                "and can support forward earnings estimates."
            )
        if sentiment == "negative":
            return (
                f"{prefix}Earnings shortfalls, margin compression, or cautious guidance can trigger downward "
                "revisions to valuation multiples and cash-flow expectations."
            )
        return (
            f"{prefix}Quarterly results and management guidance provide key evidence on demand trends, "
            "cost discipline, and capital returns."
        )
    if category == "regulatory":
        if sentiment == "positive":
            return (
                f"{prefix}Favorable regulatory approvals or resolved legal overhangs reduce compliance "
                "uncertainty and can unlock commercial expansion."
            )
        if sentiment == "negative":
            return (
                f"{prefix}Regulatory probes, fines, or litigation introduce legal cost uncertainty, "
                "potential operational restrictions, and reputational risk."
            )
        return (
            f"{prefix}Regulatory developments and statutory filings can affect operating approvals, "
            "compliance costs, and long-term business risk."
        )
    if category == "leadership_ops":
        return (
            f"{prefix}Leadership changes, major contracts, buybacks, or restructuring signal shifts in "
            "execution strategy, cost structure, and capital allocation."
        )
    return (
        f"{prefix}Market commentary reflects evolving investor sentiment and near-term trading narratives."
    )


@dataclass
class NewsArticleItem:
    title: str
    date: str
    publisher: str
    url: str
    sentiment: str  # "positive" | "negative" | "neutral"
    score: float
    category: str
    category_label: str
    is_official: bool
    uncertain: bool
    summary: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "date": self.date,
            "publisher": self.publisher,
            "url": self.url,
            "sentiment": self.sentiment,
            "score": round(self.score, 3),
            "category": self.category,
            "category_label": self.category_label,
            "is_official": self.is_official,
            "uncertain": self.uncertain,
            "summary": self.summary,
        }


@dataclass
class CorporateEventItem:
    category: str
    category_label: str
    title: str
    date: str
    publisher: str
    url: str
    is_official: bool
    sentiment: str
    score: float
    summary: str
    investor_impact: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "category_label": self.category_label,
            "title": self.title,
            "date": self.date,
            "publisher": self.publisher,
            "url": self.url,
            "is_official": self.is_official,
            "sentiment": self.sentiment,
            "score": round(self.score, 3),
            "summary": self.summary,
            "investor_impact": self.investor_impact,
        }


@dataclass
class NewsSentimentAnalysis:
    market: str
    ticker: str
    company_name: str
    period: str
    date_range: dict[str, str]
    score: float
    label: str  # "Positive" | "Negative" | "Mixed"
    scoring_method: str
    counts: dict[str, int]
    event_counts: dict[str, int]
    articles: list[NewsArticleItem] = field(default_factory=list)
    corporate_events: list[CorporateEventItem] = field(default_factory=list)
    conflicts_and_uncertainties: list[dict[str, Any]] = field(default_factory=list)
    summary_points: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    disclaimer: str = NEWS_DISCLAIMER

    def to_dict(self) -> dict[str, Any]:
        return {
            "market": self.market,
            "ticker": self.ticker,
            "company_name": self.company_name,
            "period": self.period,
            "date_range": self.date_range,
            "score": round(self.score, 2),
            "label": self.label,
            "scoring_method": self.scoring_method,
            "counts": self.counts,
            "event_counts": self.event_counts,
            "articles": [a.to_dict() for a in self.articles],
            "corporate_events": [e.to_dict() for e in self.corporate_events],
            "conflicts_and_uncertainties": self.conflicts_and_uncertainties,
            "summary_points": self.summary_points,
            "sources": self.sources,
            "warnings": self.warnings,
            "disclaimer": self.disclaimer,
        }


def analyze_news_sentiment(
    news: NewsData,
    days: int,
    market: str = "",
    ticker: str = "",
    company_name: str = "",
    period_label: str | None = None,
) -> NewsSentimentAnalysis:
    """Analyze news articles and official announcements within the analysis window."""
    df = news.frame.copy()
    if df.empty:
        raise ValueError("No headlines found.")

    newest = df["date"].max()
    window = df[df["date"] >= newest - pd.Timedelta(days=days)].tail(MAX_ARTICLES).copy()
    if len(window) < MIN_ARTICLES:
        raise ValueError(
            f"Only {len(window)} headline(s) in the window; at least {MIN_ARTICLES} are needed."
        )

    for col, default in (("url", ""), ("publisher", ""), ("summary", "")):
        if col not in window.columns:
            window[col] = default
        else:
            window[col] = window[col].fillna(default).astype(str)
    if "is_official" not in window.columns:
        window["is_official"] = False
    else:
        window["is_official"] = window["is_official"].fillna(False).astype(bool)

    texts_to_score = [
        f"{row['title']} {row['summary']}".strip() if row["summary"] else str(row["title"])
        for _, row in window.iterrows()
    ]
    scores, method = score_texts(texts_to_score)
    window = window.assign(score=scores)

    articles: list[NewsArticleItem] = []
    for (_, row), combined_text in zip(window.iterrows(), texts_to_score):
        sc = float(row["score"])
        sent = _sentiment_label(sc)
        cat = classify_event_category(combined_text)
        unc = is_uncertain_text(combined_text)
        pub = str(row["publisher"] or "").strip() or "Market News Feed"
        summary_text = str(row["summary"] or "").strip() or str(row["title"])
        articles.append(
            NewsArticleItem(
                title=str(row["title"]),
                date=row["date"].strftime("%Y-%m-%d"),
                publisher=pub,
                url=str(row["url"] or "").strip(),
                sentiment=sent,
                score=sc,
                category=cat,
                category_label=CATEGORY_LABELS[cat],
                is_official=bool(row["is_official"]),
                uncertain=unc,
                summary=summary_text,
            )
        )

    # Sort newest first for presentation
    articles.sort(key=lambda a: (a.date, abs(a.score)), reverse=True)

    mean_score = float(window["score"].mean())
    pos_count = sum(1 for a in articles if a.sentiment == "positive")
    neg_count = sum(1 for a in articles if a.sentiment == "negative")
    neu_count = len(articles) - pos_count - neg_count
    overall_score = max(-1.0, min(1.0, mean_score * 1.5))
    overall_label = "Positive" if overall_score > 0.15 else "Negative" if overall_score < -0.15 else "Mixed"

    event_counts = {
        "earnings": sum(1 for a in articles if a.category == "earnings"),
        "acquisition": sum(1 for a in articles if a.category == "acquisition"),
        "regulatory": sum(1 for a in articles if a.category == "regulatory"),
        "leadership_ops": sum(1 for a in articles if a.category == "leadership_ops"),
        "official_announcements": sum(1 for a in articles if a.is_official),
    }

    # Highlight important corporate events & official announcements
    priority_cats = {"acquisition", "earnings", "regulatory", "leadership_ops"}
    important = [a for a in articles if a.is_official or a.category in priority_cats]
    important.sort(key=lambda a: (a.is_official, a.category in {"acquisition", "earnings", "regulatory"}, a.date), reverse=True)

    corporate_events: list[CorporateEventItem] = [
        CorporateEventItem(
            category=a.category,
            category_label=a.category_label,
            title=a.title,
            date=a.date,
            publisher=a.publisher,
            url=a.url,
            is_official=a.is_official,
            sentiment=a.sentiment,
            score=a.score,
            summary=a.summary,
            investor_impact=_investor_impact(a.category, a.sentiment, a.is_official),
        )
        for a in important[:10]
    ]

    # Identify conflicting reports & uncertain information
    conflicts_and_uncertainties: list[dict[str, Any]] = []

    if pos_count > 0 and neg_count > 0:
        has_strong_conflict = any(a.score > 0.25 for a in articles) and any(a.score < -0.25 for a in articles)
        if has_strong_conflict or (pos_count >= 2 and neg_count >= 2):
            pos_ex = next((a.title for a in articles if a.sentiment == "positive"), "")
            neg_ex = next((a.title for a in articles if a.sentiment == "negative"), "")
            conflicts_and_uncertainties.append(
                {
                    "type": "conflicting_sentiment",
                    "severity": "warning",
                    "title": "Conflicting Positive & Negative Coverage",
                    "detail": (
                        f"Coverage includes both bullish ({pos_count}) and bearish ({neg_count}) reports "
                        "over the same window, indicating diverging interpretations or offsetting news."
                    ),
                    "examples": [x for x in (pos_ex, neg_ex) if x],
                }
            )

    for cat in ("acquisition", "earnings", "regulatory"):
        cat_items = [a for a in articles if a.category == cat]
        if any(a.sentiment == "positive" for a in cat_items) and any(a.sentiment == "negative" for a in cat_items):
            conflicts_and_uncertainties.append(
                {
                    "type": "category_conflict",
                    "severity": "warning",
                    "title": f"Mixed Signals in {CATEGORY_LABELS[cat]}",
                    "detail": (
                        f"Both positive and negative reports appeared under {CATEGORY_LABELS[cat]}, "
                        "suggesting unresolved takeaways or competing views."
                    ),
                    "examples": [a.title for a in cat_items[:3]],
                }
            )

    uncertain_articles = [a for a in articles if a.uncertain]
    if uncertain_articles:
        conflicts_and_uncertainties.append(
            {
                "type": "uncertain_reporting",
                "severity": "info",
                "title": f"Uncertain or Unconfirmed Information ({len(uncertain_articles)} item(s))",
                "detail": (
                    "Some items use speculative, unconfirmed, or pending-outcome language "
                    "(e.g., 'reportedly', 'considering', 'in talks', 'probe', or 'pending')."
                ),
                "examples": [f"{a.title} ({a.publisher}, {a.date})" for a in uncertain_articles[:3]],
            }
        )

    # Narrative summary points for the multi-agent report
    date_start = window["date"].min().strftime("%Y-%m-%d")
    date_end = window["date"].max().strftime("%Y-%m-%d")
    summary_points = [
        f"{len(articles)} headlines from {date_start} to {date_end}: "
        f"{pos_count} positive, {neu_count} neutral, {neg_count} negative (average {mean_score:+.2f}).",
    ]

    if event_counts["official_announcements"] > 0:
        summary_points.append(
            f"Official announcements/filings reviewed: {event_counts['official_announcements']}."
        )

    highlighted_parts = []
    for key, lbl in (("earnings", "earnings"), ("acquisition", "acquisitions"), ("regulatory", "regulatory/legal")):
        if event_counts[key] > 0:
            highlighted_parts.append(f"{event_counts[key]} {lbl}")
    if highlighted_parts:
        summary_points.append("Corporate events detected: " + ", ".join(highlighted_parts) + ".")

    for ev in corporate_events[:3]:
        src_str = f"{ev.publisher}, {ev.date}" + (f" ({ev.url})" if ev.url else "")
        summary_points.append(
            f"[{ev.category_label}] {ev.title} [{ev.sentiment}; {src_str}] — {ev.investor_impact}"
        )

    # Also include most positive / negative headlines for transparency
    pos_sorted = sorted((a for a in articles if a.sentiment == "positive"), key=lambda a: a.score, reverse=True)
    neg_sorted = sorted((a for a in articles if a.sentiment == "negative"), key=lambda a: a.score)
    for a in pos_sorted[:2]:
        summary_points.append(f"Most positive: \"{a.title[:110]}\" ({a.score:+.2f}, {a.publisher}, {a.date})")
    for a in neg_sorted[:2]:
        summary_points.append(f"Most negative: \"{a.title[:110]}\" ({a.score:+.2f}, {a.publisher}, {a.date})")

    if conflicts_and_uncertainties:
        summary_points.append(
            f"Conflict/uncertainty flags: {'; '.join(c['title'] for c in conflicts_and_uncertainties)}."
        )

    warnings: list[str] = []
    age = (pd.Timestamp.today().normalize() - newest.normalize()).days
    if age > 30:
        warnings.append(
            f"The newest headline is from {newest:%Y-%m-%d} ({age} days ago), so this sentiment reflects that period, not today."
        )
    if "fallback" in method:
        warnings.append("Scored with a simple keyword list. Run scripts/train_sentiment.py for the trained model.")

    return NewsSentimentAnalysis(
        market=market,
        ticker=ticker,
        company_name=company_name or ticker,
        period=period_label or f"{days} days",
        date_range={"start": date_start, "end": date_end},
        score=overall_score,
        label=overall_label,
        scoring_method=method,
        counts={
            "total": len(articles),
            "positive": pos_count,
            "neutral": neu_count,
            "negative": neg_count,
        },
        event_counts=event_counts,
        articles=articles,
        corporate_events=corporate_events,
        conflicts_and_uncertainties=conflicts_and_uncertainties,
        summary_points=summary_points,
        sources=list(news.sources) + [f"Scoring: {method}"],
        warnings=warnings,
    )
