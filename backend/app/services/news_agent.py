from __future__ import annotations

import logging
import re
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import joblib
import yfinance as yf

logger = logging.getLogger(__name__)

# Resolves to backend/news_sentiment_model.pkl
BASE_DIR = Path(__file__).resolve().parents[2]
MODEL_PATH = BASE_DIR / "news_sentiment_model.pkl"

_SENTIMENT_PIPELINE = None
_MODEL_LOAD_ERROR: str | None = None


def _load_sentiment_pipeline():
    global _SENTIMENT_PIPELINE, _MODEL_LOAD_ERROR
    if _SENTIMENT_PIPELINE is not None:
        return _SENTIMENT_PIPELINE

    if not MODEL_PATH.exists():
        _MODEL_LOAD_ERROR = f"Model file not found at {MODEL_PATH}"
        logger.warning(_MODEL_LOAD_ERROR)
        return None

    try:
        _SENTIMENT_PIPELINE = joblib.load(MODEL_PATH)
        _MODEL_LOAD_ERROR = None
        logger.info("Loaded sentiment model from %s", MODEL_PATH)
    except Exception as exc:  # pragma: no cover
        _MODEL_LOAD_ERROR = f"Failed to load sentiment model: {exc}"
        logger.exception(_MODEL_LOAD_ERROR)
        _SENTIMENT_PIPELINE = None

    return _SENTIMENT_PIPELINE


# Pre-warm at module import
_load_sentiment_pipeline()


def normalize_headline(text: str) -> str:
    cleaned = re.sub(r"https?://\S+|www\.\S+", " ", str(text or ""))
    cleaned = re.sub(r"[^a-zA-Z0-9%$₹.\-\s]", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip().lower()


def _normalize_label(raw: str) -> str:
    val = str(raw or "").strip().lower()
    if val in {"positive", "pos", "bullish", "1"}:
        return "Positive"
    if val in {"negative", "neg", "bearish", "-1"}:
        return "Negative"
    return "Neutral"


def predict_sentiment(text: str) -> dict[str, Any]:
    """Run ML sentiment prediction using news_sentiment_model.pkl with safe fallback."""
    cleaned = normalize_headline(text)
    if not cleaned:
        return {"sentiment": "Neutral", "confidence": 0.5, "source": "fallback_empty"}

    model = _load_sentiment_pipeline()
    if model is not None:
        try:
            raw_pred = model.predict([cleaned])[0]
            label = _normalize_label(str(raw_pred))
            confidence = 0.72
            if hasattr(model, "predict_proba"):
                probs = model.predict_proba([cleaned])[0]
                confidence = float(max(probs))
            return {
                "sentiment": label,
                "confidence": round(confidence, 3),
                "source": "ml_pipeline",
            }
        except Exception as exc:
            logger.warning("ML inference failed, falling back to lexicon rules: %s", exc)

    # Fallback heuristic if model artifact has not been generated yet
    pos_hits = len(
        re.findall(
            r"\b(beat|beats|growth|surge|rally|profit|gain|upgrade|approval|partnership|record|rise|rises)\b",
            cleaned,
        )
    )
    neg_hits = len(
        re.findall(
            r"\b(loss|losses|drop|fall|falls|probe|fine|penalty|downgrade|lawsuit|miss|misses|decline|cut)\b",
            cleaned,
        )
    )
    if pos_hits > neg_hits:
        return {"sentiment": "Positive", "confidence": 0.62, "source": "rule_fallback"}
    if neg_hits > pos_hits:
        return {"sentiment": "Negative", "confidence": 0.62, "source": "rule_fallback"}
    return {"sentiment": "Neutral", "confidence": 0.55, "source": "rule_fallback"}


def classify_event_type(title: str, summary: str = "") -> str:
    combined = f"{title} {summary}".lower()
    if re.search(r"\b(earnings|quarterly|q[1-4]\b|fy\d{2,4}|revenue|net profit|eps|guidance|dividend)\b", combined):
        return "Earnings"
    if re.search(r"\b(acqui\w*|merger|m&a|stake|takeover|buyout|joint venture|deal)\b", combined):
        return "Acquisition"
    if re.search(r"\b(regulator\w*|sebi|sec|fda|rbi|compliance|approval|filing|probe|fine|antitrust)\b", combined):
        return "Regulatory"
    if re.search(r"\b(ceo|cfo|md|board|appoint\w*|resign\w*|leadership|management|executive)\b", combined):
        return "Management"
    return "General"


def build_investor_impact(event_type: str, sentiment: str, company_name: str) -> str:
    if event_type == "Acquisition":
        return (
            f"Strategic M&A activity for {company_name} can reshape revenue scale and market share; "
            "evaluate deal valuation, balance-sheet funding, and integration timelines."
        )
    if event_type == "Earnings":
        return (
            f"Quarterly financial disclosures directly test {company_name}'s revenue growth, "
            "operating margin durability, and forward guidance against consensus expectations."
        )
    if event_type == "Regulatory":
        return (
            f"Regulatory or exchange developments may affect compliance costs, product approvals, "
            f"or operating flexibility for {company_name}."
        )
    if event_type == "Management":
        return (
            f"Leadership or board changes at {company_name} can signal shifts in capital allocation, "
            "governance, or strategic execution."
        )
    if sentiment == "Positive":
        return f"Constructive market coverage that may support near-term investor sentiment around {company_name}."
    if sentiment == "Negative":
        return f"Cautionary headline risk that could weigh on near-term multiples or volatility for {company_name}."
    return f"Informational market coverage for {company_name}; verify primary filings before acting on headline tone."


def detect_conflicts(enriched_articles: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Identify rare conflicting/unconfirmed coverage and present probabilistic likely vs unlikely framing."""
    conflicts: list[dict[str, str]] = []

    disputed_articles = [
        a
        for a in enriched_articles
        if re.search(
            r"\b(conflicting|disputed|rumor|unconfirmed|denied|contradict\w*|speculat\w*|uncertain)\b",
            f"{a.get('title', '')} {a.get('summary', '')}",
            flags=re.IGNORECASE,
        )
    ]

    for art in disputed_articles[:3]:
        conflicts.append(
            {
                "statement": art.get("title", "Unconfirmed or disputed report detected."),
                "likely": "Pending official exchange filing or company confirmation",
                "unlikely": "100% certainty based solely on unverified press reports",
            }
        )

    pos_articles = [a for a in enriched_articles if a.get("sentiment") == "Positive"]
    neg_articles = [a for a in enriched_articles if a.get("sentiment") == "Negative"]

    if not conflicts and pos_articles and neg_articles:
        conflicts.append(
            {
                "statement": (
                    f"Divergent coverage detected ({len(pos_articles)} positive vs. "
                    f"{len(neg_articles)} negative items) across recent sources."
                ),
                "likely": "Heightened short-term price sensitivity as investors weigh competing catalysts",
                "unlikely": "One-sided consensus until upcoming earnings or official disclosures clarify impact",
            }
        )

    return conflicts


def _fetch_yfinance_news(symbol: str, limit: int = 12) -> list[dict[str, Any]]:
    """Retrieve permitted financial headlines from yfinance with safe normalization."""
    candidates = [symbol]
    if "." in symbol:
        base_symbol = symbol.split(".")[0]
        if base_symbol and base_symbol not in candidates:
            candidates.append(base_symbol)

    raw_news: list[Any] = []
    for candidate in candidates:
        try:
            ticker_obj = yf.Ticker(candidate)
            fetched = getattr(ticker_obj, "news", None) or []
            if fetched:
                raw_news = fetched
                break
        except Exception as exc:
            logger.warning("yfinance news fetch failed for %s: %s", candidate, exc)

    normalized: list[dict[str, Any]] = []
    for item in raw_news[:limit]:
        if not isinstance(item, dict):
            continue
        # Handle both legacy yfinance flat dicts and newer nested 'content' dicts
        content = item.get("content") if isinstance(item.get("content"), dict) else item

        title = (
            content.get("title")
            or item.get("title")
            or ""
        ).strip()
        if not title:
            continue

        provider = content.get("provider") if isinstance(content.get("provider"), dict) else {}
        source = (
            provider.get("displayName")
            or content.get("publisher")
            or item.get("publisher")
            or "Financial Wire"
        )

        canonical = content.get("canonicalUrl") if isinstance(content.get("canonicalUrl"), dict) else {}
        click_through = content.get("clickThroughUrl") if isinstance(content.get("clickThroughUrl"), dict) else {}
        url = (
            canonical.get("url")
            or click_through.get("url")
            or content.get("link")
            or item.get("link")
            or ""
        )

        pub_raw = content.get("pubDate") or item.get("providerPublishTime")
        if isinstance(pub_raw, (int, float)):
            pub_date = datetime.fromtimestamp(pub_raw, tz=timezone.utc).isoformat()
        elif pub_raw:
            pub_date = str(pub_raw)
        else:
            pub_date = datetime.now(timezone.utc).isoformat()

        summary = (
            content.get("summary")
            or content.get("description")
            or item.get("summary")
            or ""
        ).strip()

        normalized.append(
            {
                "title": title,
                "source": source,
                "published_at": pub_date,
                "url": url,
                "summary": summary,
            }
        )

    return normalized


def _fetch_google_rss_news(query: str, market: str = "NSE", limit: int = 12) -> list[dict[str, Any]]:
    """Fallback headline fetcher via Google News RSS when yfinance returns empty for regional tickers."""
    encoded_q = urllib.parse.quote(f"{query} stock OR shares OR earnings")
    if market.upper() in {"NSE", "BSE", "INDIA"}:
        url = f"https://news.google.com/rss/search?q={encoded_q}&hl=en-IN&gl=IN&ceid=IN:en"
    else:
        url = f"https://news.google.com/rss/search?q={encoded_q}&hl=en-US&gl=US&ceid=US:en"

    try:
        resp = httpx.get(url, timeout=8.0, follow_redirects=True)
        resp.raise_for_status()
        root = ET.fromstring(resp.text)
    except Exception as exc:
        logger.warning("RSS news fallback failed for '%s': %s", query, exc)
        return []

    items: list[dict[str, Any]] = []
    for node in root.findall(".//item")[:limit]:
        title = (node.findtext("title") or "").strip()
        link = (node.findtext("link") or "").strip()
        pub_date = (node.findtext("pubDate") or "").strip()
        source_el = node.find("source")
        source = source_el.text.strip() if source_el is not None and source_el.text else "Google News"
        if title:
            items.append(
                {
                    "title": title,
                    "source": source,
                    "published_at": pub_date,
                    "url": link,
                    "summary": "",
                }
            )
    return items


def analyze_stock_news(
    symbol: str,
    company_name: str | None = None,
    market: str = "NSE",
    provided_articles: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Main entry point for the News & Sentiment Analysis Agent.
    Returns structured `news_details` consumed by NewsAgentPage.jsx and the CIO Report Agent.
    """
    display_name = company_name or symbol
    if isinstance(provided_articles, list) and len(provided_articles) > 0:
        raw_items = provided_articles
    else:
        raw_items = _fetch_yfinance_news(symbol)
        if not raw_items:
            base_ticker = symbol.split(".")[0]
            search_query = f"{display_name} {base_ticker}" if company_name and company_name != symbol else base_ticker
            raw_items = _fetch_google_rss_news(search_query, market=market)

    enriched_articles: list[dict[str, Any]] = []
    polarity_values: list[float] = []
    category_counts: dict[str, int] = {}

    for item in raw_items:
        title = str(item.get("title") or item.get("headline") or "").strip()
        if not title:
            continue
        summary = str(item.get("summary") or item.get("snippet") or "").strip()
        combined_text = f"{title}. {summary}".strip()

        pred = predict_sentiment(combined_text)
        sentiment = pred["sentiment"]
        confidence = pred["confidence"]

        event_type = item.get("event_type") or classify_event_type(title, summary)
        investor_impact = item.get("investor_impact") or build_investor_impact(
            event_type, sentiment, display_name
        )

        is_disputed = bool(
            re.search(
                r"\b(conflicting|disputed|rumor|unconfirmed|denied|contradict\w*)\b",
                combined_text,
                flags=re.IGNORECASE,
            )
        )

        if sentiment == "Positive":
            polarity_values.append(confidence)
        elif sentiment == "Negative":
            polarity_values.append(-confidence)
        else:
            polarity_values.append(0.0)

        category_counts[event_type] = category_counts.get(event_type, 0) + 1

        enriched_articles.append(
            {
                "title": title,
                "source": item.get("source") or item.get("publisher") or "Permitted Financial Source",
                "published_at": item.get("published_at") or item.get("date") or "",
                "url": item.get("url") or item.get("link") or "",
                "summary": summary or f"{event_type} coverage involving {display_name}.",
                "sentiment": sentiment,
                "confidence": confidence,
                "event_type": event_type,
                "investor_impact": investor_impact,
                "conflicting": is_disputed,
            }
        )

    avg_score = round(sum(polarity_values) / len(polarity_values), 3) if polarity_values else 0.0
    if avg_score >= 0.15:
        overall_sentiment = "Positive"
    elif avg_score <= -0.15:
        overall_sentiment = "Negative"
    else:
        overall_sentiment = "Neutral"

    conflicts = detect_conflicts(enriched_articles)
    key_themes = [cat for cat, _ in sorted(category_counts.items(), key=lambda x: -x[1]) if cat != "General"]
    if not key_themes and enriched_articles:
        key_themes = ["Market Coverage"]

    model_loaded = _load_sentiment_pipeline() is not None
    if enriched_articles:
        summary_text = (
            f"Analyzed {len(enriched_articles)} recent news items and announcements for "
            f"{display_name} ({symbol}, {market}). Overall sentiment is {overall_sentiment} "
            f"(score {avg_score:+.2f}), led by {', '.join(key_themes).lower()} developments. "
            "All findings reflect probabilistic news tone rather than guaranteed price direction."
        )
    else:
        summary_text = (
            f"No recent headlines were returned from the live news feed for {display_name} ({symbol}). "
            "Check official exchange filings (NSE/BSE or SEC) directly for material corporate announcements."
        )

    return {
        "symbol": symbol,
        "company_name": display_name,
        "market": market,
        "overall_sentiment": overall_sentiment,
        "sentiment_score": avg_score,
        "key_themes": key_themes,
        "summary": summary_text,
        "articles": enriched_articles,
        "conflicts": conflicts,
        "ml_training": {
            "model_name": "TF-IDF + LogisticRegression (FinancialPhraseBank)",
            "status": (
                "Loaded news_sentiment_model.pkl • Active"
                if model_loaded
                else f"Fallback Rules Active ({_MODEL_LOAD_ERROR or 'model not trained yet'})"
            ),
            "dataset_size": len(enriched_articles),
        },
    }


analyze_news_sentiment = analyze_stock_news