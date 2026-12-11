import re
from datetime import datetime, timezone

import requests
import yfinance as yf

POSITIVE_WORDS = {
    "growth", "gain", "gains", "rise", "rises", "surge", "surges", "jump",
    "jumps", "record", "profit", "profits", "beat", "beats", "strong",
    "upgrade", "upgraded", "boost", "bullish", "expands", "expansion",
    "wins", "outperform", "rally", "soars", "partnership", "approval",
    "approved", "higher", "improves",
}

NEGATIVE_WORDS = {
    "fall", "falls", "drop", "drops", "decline", "declines", "loss",
    "losses", "miss", "misses", "weak", "downgrade", "downgraded", "cut",
    "cuts", "slump", "plunge", "plunges", "probe", "fine", "fined",
    "penalty", "lawsuit", "fraud", "ban", "risk", "risks", "concern",
    "concerns", "bearish", "lower", "slows", "slowdown",
}

EARNINGS_WORDS = {
    "earnings", "results", "quarter", "quarterly", "q1", "q2", "q3", "q4",
    "revenue", "ebitda", "pat", "dividend", "guidance",
}

ACQUISITION_WORDS = {
    "acquisition", "acquire", "acquires", "acquired", "merger", "merge",
    "merges", "takeover", "buyout", "stake", "deal", "venture",
    "investment", "invests",
}

REGULATORY_WORDS = {
    "sebi", "rbi", "regulator", "regulatory", "probe", "investigation",
    "fine", "fined", "penalty", "approval", "approved", "licence",
    "license", "tax", "court", "ban", "antitrust", "cci",
}

UNCERTAIN_WORDS = {
    "may", "might", "could", "reportedly", "rumour", "rumor", "plans",
    "seeks", "expected", "likely", "talks", "considering", "considers",
    "possible", "unconfirmed",
}

WHY_IT_MATTERS = {
    "Earnings": "Earnings show how the business is performing and often move the share price.",
    "Acquisition / Deal": "Deals and investments can change the company's future growth, cost and risk.",
    "Regulatory": "Regulatory actions can bring penalties or approvals that affect the business.",
    "General": "General company news; useful background but not a major event on its own.",
}

# ---------- Official announcements (NSE corporate filings) ----------
ANN_EARNINGS_WORDS = {
    "results", "quarter", "quarterly", "earnings", "dividend",
    "audited", "unaudited", "ebitda", "revenue",
}

ANN_DEAL_WORDS = {
    "acquisition", "acquire", "acquires", "acquired", "merger", "amalgamation",
    "arrangement", "takeover", "stake", "investment", "invests", "joint",
    "venture", "subsidiary", "slump", "divestment", "disinvestment",
}

ANN_REGULATORY_WORDS = {
    "sebi", "regulation", "regulations", "penalty", "fine", "fined", "orders",
    "order", "notice", "action", "actions", "court", "tribunal", "nclt",
    "litigation", "approval", "approved", "licence", "license",
}

ANN_CREDIT_WORDS = {
    "credit", "rating", "ratings", "crisil", "icra",
}

ANN_INVESTOR_WORDS = {
    "investor", "investors", "analyst", "analysts", "conference", "forum",
    "presentation", "earnings call", "schedule", "institutional", "summit",
}

ANN_BOARD_WORDS = {
    "board", "director", "directors", "appointment", "resignation",
    "cessation", "kmp", "personnel", "committee", "agm", "egm",
}

ANN_WHY_IT_MATTERS = {
    "Earnings": "Results and dividends show how the business is performing and often move the share price.",
    "Acquisition / Deal": "Deals, investments and restructuring can change the company's future growth and risk.",
    "Regulatory": "Regulatory actions and approvals can bring penalties or open new opportunities.",
    "Credit rating": "Credit ratings show how safe lenders think the company is, which affects its borrowing cost.",
    "Investor meeting": "Meetings with investors and analysts show what the company is telling the market.",
    "Board / Management": "Changes in the board or management can affect how the company is run.",
    "General": "Routine filing; useful for the record but not a major event on its own.",
}

NSE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/companies-listing/corporate-filings-announcements",
}


def get_recent_news(ticker, limit=10):
    raw = yf.Ticker(ticker).news or []
    news = []
    for item in raw[:limit]:
        c = item.get("content", item)
        news.append({
            "title": c.get("title"),
            "summary": c.get("summary") or "",
            "source": (c.get("provider") or {}).get("displayName") or item.get("publisher"),
            "date": c.get("pubDate"),
            "link": (c.get("canonicalUrl") or {}).get("url") or item.get("link"),
        })
    return news


def classify_sentiment(text):
    words = set(re.findall(r"[a-z']+", (text or "").lower()))
    positive = len(words & POSITIVE_WORDS)
    negative = len(words & NEGATIVE_WORDS)
    if positive > negative:
        return "Positive"
    if negative > positive:
        return "Negative"
    return "Neutral"


def detect_event_type(text):
    words = set(re.findall(r"[a-z0-9']+", (text or "").lower()))
    if words & EARNINGS_WORDS:
        return "Earnings"
    if words & ACQUISITION_WORDS:
        return "Acquisition / Deal"
    if words & REGULATORY_WORDS:
        return "Regulatory"
    return "General"


def is_uncertain(text):
    words = set(re.findall(r"[a-z']+", (text or "").lower()))
    return len(words & UNCERTAIN_WORDS) > 0


def detect_announcement_type(text):
    lowered = (text or "").lower()
    words = set(re.findall(r"[a-z0-9']+", lowered))
    if words & ANN_EARNINGS_WORDS:
        return "Earnings"
    if words & ANN_DEAL_WORDS:
        return "Acquisition / Deal"
    if words & ANN_REGULATORY_WORDS:
        return "Regulatory"
    if words & ANN_CREDIT_WORDS:
        return "Credit rating"
    if (words & ANN_INVESTOR_WORDS) or "earnings call" in lowered:
        return "Investor meeting"
    if words & ANN_BOARD_WORDS:
        return "Board / Management"
    return "General"


def _shorten(text, limit=300):
    """Cut long text at the last full word and add '...' so it never stops mid-word."""
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0]
    return cut.rstrip(" ,;:-") + "..."


def _to_iso_date(value):
    """NSE gives dates like '01-Dec-2026 16:23:50'. Turn them into a standard date."""
    if not value:
        return None
    try:
        return datetime.strptime(value, "%d-%b-%Y %H:%M:%S").isoformat()
    except ValueError:
        return value


def get_official_announcements(ticker, limit=10):
    """Official company filings from NSE India. Works for NSE (.NS) stocks only.
    If NSE does not answer, we return an empty list and a short note instead of failing."""
    if not ticker.upper().endswith(".NS"):
        return {
            "status": "unavailable",
            "note": "Official announcements are available for NSE (.NS) stocks only.",
            "items": [],
        }

    symbol = ticker[:-3]
    try:
        session = requests.Session()
        session.headers.update(NSE_HEADERS)
        session.get("https://www.nseindia.com", timeout=15)  # collects the cookie NSE expects
        url = f"https://www.nseindia.com/api/corporate-announcements?index=equities&symbol={symbol}"
        response = session.get(url, timeout=15)
        if response.status_code != 200:
            return {
                "status": "unavailable",
                "note": f"NSE did not return announcements (status {response.status_code}).",
                "items": [],
            }
        raw = response.json()
    except Exception as exc:
        return {
            "status": "unavailable",
            "note": f"Could not reach NSE: {exc}",
            "items": [],
        }

    items = []
    for a in raw[:limit]:
        subject = a.get("desc") or ""
        details = a.get("attchmntText") or ""
        text = subject + " " + details
        announcement_type = detect_announcement_type(text)
        items.append({
            "date": _to_iso_date(a.get("an_dt") or a.get("sort_date")),
            "subject": subject,
            "summary": _shorten(details, 300),
            "link": a.get("attchmntFile"),
            "event_type": announcement_type,
            "sentiment": classify_sentiment(text),
            "why_it_matters": ANN_WHY_IT_MATTERS[announcement_type],
        })
    return {"status": "ok", "note": "", "items": items}


def run_news_agent(ticker, limit=10):
    news = get_recent_news(ticker, limit)
    stories = []
    counts = {"Positive": 0, "Negative": 0, "Neutral": 0}
    seen_titles = set()

    for n in news:
        title_key = (n["title"] or "").strip().lower()
        if title_key in seen_titles:
            continue  # same headline already counted, skip the copy
        seen_titles.add(title_key)

        text = (n["title"] or "") + " " + (n["summary"] or "")
        sentiment = classify_sentiment(text)
        event_type = detect_event_type(text)
        counts[sentiment] += 1
        stories.append({
            "title": n["title"],
            "source": n["source"],
            "date": n["date"],
            "link": n["link"],
            "sentiment": sentiment,
            "event_type": event_type,
            "uncertain": is_uncertain(text),
            "why_it_matters": WHY_IT_MATTERS[event_type],
        })

    key_events = [s for s in stories if s["event_type"] != "General"]

    conflicts = []
    for event_type in ("Earnings", "Acquisition / Deal", "Regulatory"):
        group = [s for s in stories if s["event_type"] == event_type]
        has_positive = any(s["sentiment"] == "Positive" for s in group)
        has_negative = any(s["sentiment"] == "Negative" for s in group)
        if has_positive and has_negative:
            conflicts.append(
                f"Conflicting reports on {event_type}: some stories are positive and some are negative."
            )

    uncertain_reports = [s["title"] for s in stories if s["uncertain"]]

    if counts["Positive"] > counts["Negative"]:
        overall = "Positive"
    elif counts["Negative"] > counts["Positive"]:
        overall = "Negative"
    elif counts["Positive"] > 0:
        overall = "Mixed"
    else:
        overall = "Neutral"

    announcements = get_official_announcements(ticker)

    return {
        "ticker": ticker,
        "news_count": len(stories),
        "overall_sentiment": overall,
        "sentiment_counts": counts,
        "key_events": key_events,
        "conflicts": conflicts,
        "uncertain_reports": uncertain_reports,
        "stories": stories,
        "announcements": announcements["items"],
        "announcements_status": announcements["status"],
        "announcements_note": announcements["note"],
        "announcements_source": "NSE India corporate announcements",
        "source": "Yahoo Finance (via yfinance)",
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }