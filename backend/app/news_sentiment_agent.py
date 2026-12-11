"""
Module 5: News and Sentiment Analysis Agent
Sources:
  1. Yahoo Finance news feed (via yfinance)
  2. SEC EDGAR company submissions (official filings/announcements for US-listed issuers)

This module performs transparent rule-based sentiment/event classification. It does not
claim to understand every article or verify facts beyond the source metadata/content.
"""
from __future__ import annotations

from datetime import datetime, timezone
from functools import lru_cache
from typing import Any, Dict, List, Optional
import re
import time

import requests
import yfinance as yf


SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
SEC_ARCHIVES_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{accession}/{document}"
SEC_HEADERS = {
    # SEC requires a descriptive User-Agent with contact information.
    "User-Agent": "StockResearchAnalyst/1.0 contact developer@example.com",
    "Accept-Encoding": "gzip, deflate",
    "Host": "www.sec.gov",
}
NEWS_TIMEOUT = 15

POSITIVE_WORDS = {
    "beats", "beat", "growth", "record", "surge", "surges", "profit", "profitable",
    "upgrade", "upgraded", "approval", "approved", "award", "partnership", "strong",
    "raises", "raised", "increase", "increased", "expansion", "acquisition completed",
    "dividend", "buyback", "outperform", "launch", "launched", "wins", "win"
}
NEGATIVE_WORDS = {
    "misses", "miss", "loss", "decline", "declines", "drop", "drops", "cut", "cuts",
    "downgrade", "downgraded", "lawsuit", "investigation", "probe", "fraud", "recall",
    "warning", "weak", "layoff", "layoffs", "bankruptcy", "default", "fine", "penalty",
    "resigns", "resignation", "delay", "delayed", "falls", "fell"
}

EVENT_KEYWORDS = {
    "earnings": ["earnings", "quarterly results", "annual results", "revenue", "eps", "profit warning"],
    "acquisition": ["acquisition", "acquires", "acquired", "merger", "merges", "takeover", "buyout"],
    "regulatory": ["regulatory", "regulator", "sec investigation", "antitrust", "fda", "approval", "compliance", "lawsuit", "probe", "investigation", "fine"],
    "corporate_announcement": ["appoints", "appointed", "resigns", "resignation", "dividend", "share buyback", "partnership", "launches", "announces", "announced", "guidance"]
}


def _clean_text(value: Any) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def _epoch_to_iso(value: Any) -> Optional[str]:
    try:
        if value is None:
            return None
        number = int(value)
        if number > 10**12:
            number //= 1000
        return datetime.fromtimestamp(number, tz=timezone.utc).isoformat()
    except (TypeError, ValueError, OSError, OverflowError):
        return None


def classify_sentiment(text: str) -> Dict[str, Any]:
    """Simple explainable keyword sentiment; neutral when evidence is weak or tied."""
    normalized = _clean_text(text).lower()
    positive_hits = sorted({word for word in POSITIVE_WORDS if word in normalized})
    negative_hits = sorted({word for word in NEGATIVE_WORDS if word in normalized})
    score = len(positive_hits) - len(negative_hits)
    if score > 0:
        label = "positive"
    elif score < 0:
        label = "negative"
    else:
        label = "neutral"
    return {
        "label": label,
        "score": score,
        "positive_terms": positive_hits,
        "negative_terms": negative_hits,
        "method": "transparent keyword-based classification"
    }


def identify_event_types(text: str) -> List[str]:
    normalized = _clean_text(text).lower()
    found = []
    for event_type, keywords in EVENT_KEYWORDS.items():
        if any(keyword in normalized for keyword in keywords):
            found.append(event_type)
    return found or ["general_market_news"]


def _unwrap_yahoo_item(item: Dict[str, Any]) -> Dict[str, Any]:
    """Handle both legacy yfinance news objects and newer nested content objects."""
    content = item.get("content") if isinstance(item.get("content"), dict) else item
    provider = content.get("provider") or {}
    canonical = content.get("canonicalUrl") or {}
    click = content.get("clickThroughUrl") or {}
    title = _clean_text(content.get("title") or item.get("title"))
    summary = _clean_text(
        content.get("summary") or content.get("description") or item.get("summary")
    )
    publisher = _clean_text(
        provider.get("displayName") if isinstance(provider, dict)
        else content.get("publisher") or item.get("publisher")
    ) or "Yahoo Finance"
    link = (
        canonical.get("url") if isinstance(canonical, dict) else None
    ) or (
        click.get("url") if isinstance(click, dict) else None
    ) or content.get("link") or item.get("link") or item.get("url")
    pub_date = content.get("pubDate") or item.get("providerPublishTime") or item.get("pubDate")
    if isinstance(pub_date, str):
        try:
            parsed = datetime.fromisoformat(pub_date.replace("Z", "+00:00"))
            pub_date = parsed.astimezone(timezone.utc).isoformat()
        except ValueError:
            pass
    else:
        pub_date = _epoch_to_iso(pub_date)
    return {
        "title": title,
        "summary": summary,
        "source": publisher,
        "url": link,
        "published_at": pub_date,
        "source_type": "financial_news"
    }


def fetch_yahoo_news(ticker: str, limit: int = 20) -> List[Dict[str, Any]]:
    try:
        raw_items = yf.Ticker(ticker).news or []
    except Exception as exc:
        return []
    results = []
    for item in raw_items[:limit]:
        if not isinstance(item, dict):
            continue
        normalized = _unwrap_yahoo_item(item)
        if normalized["title"]:
            results.append(normalized)
    return results


@lru_cache(maxsize=1)
def _sec_ticker_map() -> Dict[str, str]:
    response = requests.get(SEC_TICKERS_URL, headers=SEC_HEADERS, timeout=NEWS_TIMEOUT)
    response.raise_for_status()
    payload = response.json()
    mapping = {}
    for row in payload.values():
        ticker = _clean_text(row.get("ticker")).upper()
        cik = str(row.get("cik_str", "")).zfill(10)
        if ticker and cik:
            mapping[ticker] = cik
    return mapping


def fetch_sec_announcements(ticker: str, limit: int = 15) -> List[Dict[str, Any]]:
    """Retrieve recent SEC filings, an official announcement source for US issuers."""
    try:
        cik = _sec_ticker_map().get(ticker.upper())
        if not cik:
            return []
        response = requests.get(
            SEC_SUBMISSIONS_URL.format(cik=cik),
            headers={**SEC_HEADERS, "Host": "data.sec.gov"},
            timeout=NEWS_TIMEOUT
        )
        response.raise_for_status()
        recent = response.json().get("filings", {}).get("recent", {})
        forms = recent.get("form", [])
        dates = recent.get("filingDate", [])
        accessions = recent.get("accessionNumber", [])
        documents = recent.get("primaryDocument", [])
        descriptions = recent.get("primaryDocDescription", [])
        accepted = {"8-K", "6-K", "10-Q", "10-K", "20-F", "40-F", "SC 13D", "SC 13G"}
        items = []
        for index, form in enumerate(forms):
            if form not in accepted:
                continue
            accession = accessions[index].replace("-", "")
            document = documents[index]
            url = SEC_ARCHIVES_URL.format(cik=int(cik), accession=accession, document=document)
            description = descriptions[index] if index < len(descriptions) else ""
            title = f"{ticker.upper()} filed {form}"
            if description:
                title += f": {_clean_text(description)}"
            items.append({
                "title": title,
                "summary": f"Official SEC filing. Form: {form}. Filing date: {dates[index]}.",
                "source": "U.S. Securities and Exchange Commission (SEC EDGAR)",
                "url": url,
                "published_at": f"{dates[index]}T00:00:00+00:00",
                "source_type": "official_company_filing",
                "filing_form": form
            })
            if len(items) >= limit:
                break
        return items
    except Exception:
        # A SEC outage, unmapped ticker, or network issue should not hide Yahoo news.
        return []


def _summarize_item(item: Dict[str, Any]) -> str:
    title = item.get("title", "")
    summary = item.get("summary", "")
    if summary:
        return summary[:500]
    events = identify_event_types(title)
    if "earnings" in events:
        return "The headline appears related to company earnings or financial results."
    if "acquisition" in events:
        return "The headline appears related to a merger, acquisition, or takeover."
    if "regulatory" in events:
        return "The headline appears related to regulatory, legal, or compliance developments."
    return "No article summary was supplied by the source; review the linked source for details."


def _find_conflicting_reports(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Flag headline pairs with substantial word overlap and opposite sentiment."""
    conflicts = []
    used_pairs = set()
    stop_words = {
        "company", "shares", "stock", "market", "reports", "report", "says",
        "the", "and", "for", "with", "from", "that", "this", "after"
    }

    def tokens(title: str) -> set:
        return {
            word for word in re.findall(r"[a-z0-9]{4,}", title.lower())
            if word not in stop_words
        }

    for i, first in enumerate(items):
        first_tokens = tokens(first.get("title", ""))
        if not first_tokens:
            continue
        for second in items[i + 1:]:
            second_tokens = tokens(second.get("title", ""))
            if not second_tokens:
                continue
            union = first_tokens | second_tokens
            overlap = len(first_tokens & second_tokens) / max(1, len(union))
            labels = {
                first.get("sentiment", {}).get("label"),
                second.get("sentiment", {}).get("label")
            }
            pair = tuple(sorted((first.get("url") or first.get("title", ""),
                                 second.get("url") or second.get("title", ""))))
            if overlap >= 0.35 and labels == {"positive", "negative"} and pair not in used_pairs:
                used_pairs.add(pair)
                conflicts.append({
                    "topic": first.get("title", ""),
                    "message": (
                        "These headlines share several terms but receive opposite keyword sentiment labels. "
                        "They may describe different aspects of the event; open both sources and verify the facts."
                    ),
                    "reports": [
                        {"title": row.get("title"), "source": row.get("source"),
                         "url": row.get("url"),
                         "sentiment": row.get("sentiment", {}).get("label")}
                        for row in (first, second)
                    ]
                })
    return conflicts

def run_news_sentiment_analysis(
    ticker: str,
    limit: int = 20,
    include_official_filings: bool = True
) -> Dict[str, Any]:
    ticker = _clean_text(ticker).upper()
    if not ticker:
        raise ValueError("Ticker symbol is required.")
    limit = max(1, min(int(limit), 50))

    news = fetch_yahoo_news(ticker, limit=limit)
    official = fetch_sec_announcements(ticker, limit=min(limit, 20)) if include_official_filings else []
    combined = news + official

    normalized = []
    seen = set()
    for item in combined:
        identity = (item.get("url") or item.get("title", "")).strip().lower()
        if identity in seen:
            continue
        seen.add(identity)
        text_for_analysis = f"{item.get('title', '')}. {item.get('summary', '')}"
        sentiment = classify_sentiment(text_for_analysis)
        events = identify_event_types(text_for_analysis)
        normalized.append({
            **item,
            "summary": _summarize_item(item),
            "sentiment": sentiment,
            "event_types": events,
            "uncertainty_note": (
                "Classification is automated and may be uncertain; the source article or filing was not independently fact-checked."
            )
        })

    normalized.sort(key=lambda row: row.get("published_at") or "", reverse=True)
    normalized = normalized[:limit]
    sentiment_counts = {"positive": 0, "negative": 0, "neutral": 0}
    for item in normalized:
        sentiment_counts[item["sentiment"]["label"]] += 1

    conflicts = _find_conflicting_reports(normalized)
    event_counts = {}
    for item in normalized:
        for event in item["event_types"]:
            event_counts[event] = event_counts.get(event, 0) + 1

    if not normalized:
        status = "no_data"
        summary = (
            f"No recent news or official SEC filings were returned for {ticker}. "
            "This can occur for unsupported symbols, unavailable feeds, or network restrictions."
        )
    else:
        status = "ok"
        summary = (
            f"Retrieved {len(normalized)} items for {ticker}: "
            f"{sentiment_counts['positive']} positive, {sentiment_counts['negative']} negative, "
            f"{sentiment_counts['neutral']} neutral by keyword classification. "
            f"Detected event categories: {', '.join(sorted(event_counts)) or 'none'}."
        )

    return {
        "ticker": ticker,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": status,
        "sources_used": ["Yahoo Finance"] + (
            ["SEC EDGAR (official filings)"] if include_official_filings else []
        ),
        "items": normalized,
        "sentiment_summary": sentiment_counts,
        "event_summary": event_counts,
        "conflicting_reports": conflicts,
        "analysis_summary": summary,
        "methodology": (
            "Sentiment and event labels are rule-based keyword classifications of available headlines "
            "and summaries. SEC EDGAR filings are official issuer filings, but filings are not necessarily "
            "company press releases. Always open source links and verify material facts."
        ),
        "disclaimer": (
            "This module provides informational news classification, not investment advice. "
            "Automated sentiment can miss context, sarcasm, negation, or nuanced financial language."
        )
    }
