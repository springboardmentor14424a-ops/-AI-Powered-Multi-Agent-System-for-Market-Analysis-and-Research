import os
import re
import html
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional

import pandas as pd
import yfinance as yf
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

# Cached ML sentiment pipeline (trained once on cleaned Kaggle dataset)
_SENTIMENT_MODEL: Optional[Pipeline] = None

MARKET_SUFFIX = {
    "NSE": ".NS",
    "BSE": ".BO",
    "NASDAQ": "",
    "NYSE": "",
}


def resolve_symbol(symbol: str, market: str = "NSE") -> str:
    sym = symbol.strip().upper()
    if "." in sym:
        return sym
    suffix = MARKET_SUFFIX.get(market.strip().upper(), "")
    return f"{sym}{suffix}"


def clean_text(text: str) -> str:
    if not isinstance(text, str):
        return ""
    text = html.unescape(text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"http\S+|www\.\S+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def detect_event_type(text: str) -> str:
    t = text.lower()
    if any(k in t for k in ["earnings", "quarter", "q1", "q2", "q3", "q4", "revenue", "profit", "eps", "results"]):
        return "Earnings"
    if any(k in t for k in ["acquir", "acquisition", "merger", "buyout", "stake", "deal", "takeover", "joint venture"]):
        return "Acquisition / M&A"
    if any(k in t for k in ["sebi", "sec", "regulat", "antitrust", "lawsuit", "fine", "penalty", "probe", "compliance"]):
        return "Regulatory / Legal"
    if any(k in t for k in ["dividend", "buyback", "split", "launch", "partnership", "contract", "invest", "expansion"]):
        return "Corporate Announcement"
    return "General News"


def detect_uncertainty(text: str) -> List[str]:
    t = text.lower()
    cues = [
        "rumor", "rumour", "unconfirmed", "alleged", "reportedly",
        "sources say", "may ", "might ", "could ", "uncertain", "speculat"
    ]
    return [cue.strip() for cue in cues if cue in t]


def _load_or_train_sentiment_model() -> Optional[Pipeline]:
    global _SENTIMENT_MODEL
    if _SENTIMENT_MODEL is not None:
        return _SENTIMENT_MODEL

    base_dir = os.path.dirname(os.path.abspath(__file__))
    csv_path = os.path.normpath(os.path.join(base_dir, "..", "datasets", "news", "financial_sentiment_clean.csv"))

    if not os.path.exists(csv_path):
        return None

    df = pd.read_csv(csv_path).dropna(subset=["text", "sentiment"])
    if len(df) < 50:
        return None

    pipeline = Pipeline([
        ("tfidf", TfidfVectorizer(max_features=5000, ngram_range=(1, 2), stop_words="english")),
        ("clf", LogisticRegression(max_iter=1000, class_weight="balanced"))
    ])
    pipeline.fit(df["text"].astype(str), df["sentiment"].astype(str).str.lower())
    _SENTIMENT_MODEL = pipeline
    return _SENTIMENT_MODEL


def classify_sentiment(text: str) -> Dict[str, Any]:
    model = _load_or_train_sentiment_model()
    if model is not None:
        pred = model.predict([text])[0]
        probs = model.predict_proba([text])[0]
        classes = list(model.classes_)
        confidence = float(probs[classes.index(pred)])
        return {
            "label": pred,
            "confidence": round(confidence, 3),
            "method": "TF-IDF + LogisticRegression (Financial PhraseBank/FiQA)"
        }

    # Lightweight lexicon fallback if cleaned CSV is unavailable
    t = text.lower()
    pos_words = ["growth", "profit", "surge", "beat", "expansion", "deal", "upgrade", "bullish", "strong", "gain"]
    neg_words = ["loss", "drop", "fall", "lawsuit", "fine", "probe", "downgrade", "bearish", "weak", "decline"]
    pos_score = sum(w in t for w in pos_words)
    neg_score = sum(w in t for w in neg_words)
    if pos_score > neg_score:
        return {"label": "positive", "confidence": 0.65, "method": "Lexicon Fallback"}
    if neg_score > pos_score:
        return {"label": "negative", "confidence": 0.65, "method": "Lexicon Fallback"}
    return {"label": "neutral", "confidence": 0.60, "method": "Lexicon Fallback"}


def _explain_investor_impact(event_type: str, sentiment: str, title: str) -> str:
    impact_map = {
        "Earnings": "Earnings updates directly impact valuation multiples and near-term price momentum.",
        "Acquisition / M&A": "M&A and joint ventures can expand market share or alter capital allocation and debt.",
        "Regulatory / Legal": "Regulatory or legal developments introduce compliance risk and potential cost headwinds.",
        "Corporate Announcement": "Strategic announcements signal management's growth priorities and capital deployment.",
        "General News": "Broader market coverage shapes short-term investor sentiment around the stock."
    }
    return f"[{sentiment.upper()}] {impact_map.get(event_type, '')}"


def run_news_sentiment_analysis(symbol: str, market: str = "NSE", max_articles: int = 12) -> Dict[str, Any]:
    resolved = resolve_symbol(symbol, market)
    ticker = yf.Ticker(resolved)

    try:
        raw_articles = ticker.get_news(count=max_articles, tab="all") or []
    except Exception:
        raw_articles = ticker.news or []

    if not raw_articles:
        raise ValueError(f"No recent financial news found for {resolved}")

    analyzed_articles = []
    seen_titles = set()

    for item in raw_articles:
        content = item.get("content", item)
        title = clean_text(content.get("title", ""))
        if not title or title.lower() in seen_titles:
            continue
        seen_titles.add(title.lower())

        summary = clean_text(content.get("summary", content.get("description", "")))
        pub_date = content.get("pubDate") or content.get("providerPublishTime") or ""
        if isinstance(pub_date, (int, float)):
            pub_date = datetime.fromtimestamp(pub_date, tz=timezone.utc).isoformat()

        provider = (content.get("provider") or {}).get("displayName", content.get("publisher", "Yahoo Finance"))
        url = (content.get("canonicalUrl") or {}).get("url") or content.get("link", "")
        content_type = content.get("contentType", "STORY")
        is_official = content_type.upper() == "PRESS_RELEASE" or any(
            k in provider.lower() for k in ["pr newswire", "business wire", "globenewswire", "accesswire"]
        )

        combined_text = f"{title}. {summary}".strip(". ")
        event_type = detect_event_type(combined_text)
        uncertainty_cues = detect_uncertainty(combined_text)
        sentiment_info = classify_sentiment(combined_text)

        analyzed_articles.append({
            "title": title,
            "summary": summary or title,
            "source": provider,
            "url": url,
            "published_at": pub_date,
            "content_type": "Official Announcement" if is_official else "Financial News",
            "event_type": event_type,
            "sentiment": sentiment_info["label"],
            "confidence": sentiment_info["confidence"],
            "is_uncertain": len(uncertainty_cues) > 0,
            "uncertainty_cues": uncertainty_cues,
            "investor_impact": _explain_investor_impact(event_type, sentiment_info["label"], title),
        })

    # Aggregate sentiment counts
    counts = {"positive": 0, "negative": 0, "neutral": 0}
    event_breakdown: Dict[str, int] = {}
    uncertain_articles = []

    for art in analyzed_articles:
        counts[art["sentiment"]] = counts.get(art["sentiment"], 0) + 1
        event_breakdown[art["event_type"]] = event_breakdown.get(art["event_type"], 0) + 1
        if art["is_uncertain"]:
            uncertain_articles.append(art["title"])

    total = len(analyzed_articles)
    sentiment_score = round((counts["positive"] - counts["negative"]) / max(total, 1), 3)

    if sentiment_score >= 0.2:
        overall_sentiment = "Positive"
    elif sentiment_score <= -0.2:
        overall_sentiment = "Negative"
    else:
        overall_sentiment = "Neutral / Mixed"

    # Detect conflicting reports (both bullish and bearish news present)
    has_conflict = counts["positive"] > 0 and counts["negative"] > 0
    conflict_note = (
        f"Conflicting sentiment detected: {counts['positive']} positive vs {counts['negative']} negative reports."
        if has_conflict
        else "No major sentiment conflict across recent coverage."
    )

    # Highlight key corporate events (non-general news first)
    key_events = [a for a in analyzed_articles if a["event_type"] != "General News"][:5]
    if not key_events:
        key_events = analyzed_articles[:3]

    return {
        "symbol": symbol.strip().upper(),
        "resolved_symbol": resolved,
        "market": market.strip().upper(),
        "analyzed_at": datetime.now(timezone.utc).isoformat(),
        "total_articles": total,
        "overall_sentiment": overall_sentiment,
        "sentiment_score": sentiment_score,
        "sentiment_counts": counts,
        "event_breakdown": event_breakdown,
        "conflicting_reports": {
            "has_conflict": has_conflict,
            "note": conflict_note
        },
        "uncertain_reports_count": len(uncertain_articles),
        "key_corporate_events": key_events,
        "articles": analyzed_articles,
    }