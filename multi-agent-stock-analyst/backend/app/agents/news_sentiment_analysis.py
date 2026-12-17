import re
import time
from datetime import datetime, timezone

import yfinance as yf
from fastapi import APIRouter, Depends, HTTPException, Query

from app.auth import get_current_user
from app.market_utils import resolve_ticker

router = APIRouter(
    prefix="/news",
    tags=["News and Sentiment"]
)

# ---------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------

CACHE_TTL_SECONDS = 300
_CACHE = {}

# Press-release wires: items from these providers are issued by the
# company itself, so they are treated as official announcements.
OFFICIAL_PROVIDERS = (
    "business wire",
    "pr newswire",
    "prnewswire",
    "globenewswire",
    "globe newswire",
    "accesswire",
    "newsfile",
    "company press release",
)

# ---------------------------------------------------------
# SENTIMENT LEXICON (finance-focused, rule based)
# ---------------------------------------------------------

POSITIVE_WORDS = {
    "surge": 2, "surges": 2, "surged": 2, "soar": 2, "soars": 2,
    "soared": 2, "jump": 1.5, "jumps": 1.5, "jumped": 1.5,
    "rally": 1.5, "rallies": 1.5, "gain": 1, "gains": 1, "gained": 1,
    "rise": 1, "rises": 1, "rose": 1, "climb": 1, "climbs": 1,
    "growth": 1, "grow": 1, "grows": 1, "profit": 1, "profits": 1,
    "profitable": 1, "beat": 2, "beats": 2, "record": 1.5,
    "upgrade": 2, "upgrades": 2, "upgraded": 2, "outperform": 2,
    "strong": 1, "stronger": 1, "bullish": 2, "win": 1.5, "wins": 1.5,
    "won": 1.5, "approval": 1.5, "approved": 1.5, "approves": 1.5,
    "expands": 1, "expansion": 1, "boost": 1.5, "boosts": 1.5,
    "buyback": 1, "raises": 1, "raised": 1, "positive": 1,
    "partnership": 1, "partners": 0.5, "milestone": 1, "optimistic": 1.5,
    "recovery": 1, "recovers": 1, "rebound": 1.5, "rebounds": 1.5,
    "dividend": 0.5, "launches": 0.5, "secures": 1, "bags": 1,
    "tops": 1.5, "exceeds": 1.5, "outpaces": 1.5,
}

NEGATIVE_WORDS = {
    "fall": 1, "falls": 1, "fell": 1, "drop": 1.5, "drops": 1.5,
    "dropped": 1.5, "plunge": 2, "plunges": 2, "plunged": 2,
    "slump": 2, "slumps": 2, "decline": 1, "declines": 1,
    "declined": 1, "loss": 1.5, "losses": 1.5, "miss": 2, "misses": 2,
    "missed": 2, "downgrade": 2, "downgrades": 2, "downgraded": 2,
    "weak": 1, "weaker": 1, "bearish": 2, "lawsuit": 1.5, "sues": 1.5,
    "probe": 1.5, "investigation": 1.5, "fraud": 2.5, "scam": 2.5,
    "penalty": 1.5, "fine": 1, "fined": 1.5, "ban": 1.5, "banned": 1.5,
    "recall": 1.5, "default": 2, "layoffs": 1.5, "cuts": 1, "cut": 1,
    "slashes": 1.5, "warning": 1, "warns": 1.5, "warned": 1.5,
    "concern": 1, "concerns": 1, "risk": 0.5, "risks": 0.5,
    "crisis": 2, "debt": 0.5, "resigns": 1.5, "resignation": 1.5,
    "violation": 1.5, "violations": 1.5, "selloff": 2, "sell-off": 2,
    "underperform": 2, "tumbles": 2, "tumble": 2, "sinks": 1.5,
    "sink": 1.5, "halt": 1, "halts": 1, "delisted": 2, "shortfall": 1.5,
    "fails": 1.5, "failed": 1.5, "disappoints": 2, "disappointing": 2,
    "slows": 1, "slowdown": 1, "headwinds": 1, "negative": 1,
    "tariff": 0.5, "tariffs": 0.5, "bankruptcy": 2.5, "insolvency": 2.5,
}

NEGATIONS = {"no", "not", "never", "without", "isn't", "wasn't", "won't"}

# ---------------------------------------------------------
# EVENT DETECTION RULES (ordered by priority)
# ---------------------------------------------------------

EVENT_RULES = [
    (
        "Earnings",
        re.compile(
            r"\b(earnings|quarterly results|q[1-4]|fy ?\d{2,4}|net profit|"
            r"net income|eps|revenue|financial results|results|guidance|outlook)\b",
            re.I,
        ),
        "Earnings show whether the business is growing and how it compares "
        "with analyst expectations. Results above or below estimates often "
        "move the share price quickly.",
    ),
    (
        "Acquisition / M&A",
        re.compile(
            r"\b(acquir\w*|acquisition|merger|merges|takeover|buyout|"
            r"stake (?:sale|purchase|buy)|divest\w*|demerger|joint venture)\b",
            re.I,
        ),
        "Acquisitions and mergers can change a company's growth outlook, "
        "debt load and valuation. Investors usually look at the deal price, "
        "how it is financed and the expected synergies.",
    ),
    (
        "Regulatory",
        re.compile(
            r"\b(sebi|rbi|sec|regulator\w*|regulatory|antitrust|cci|"
            r"competition commission|compliance|licen[cs]e|show[- ]cause|"
            r"tax notice|probe|investigation|penalty|fined?)\b",
            re.I,
        ),
        "Regulatory actions can bring fines, restrictions or approvals that "
        "directly affect operations, costs and investor confidence.",
    ),
    (
        "Legal",
        re.compile(
            r"\b(lawsuit|litigation|court|sues|settlement|tribunal)\b",
            re.I,
        ),
        "Legal disputes can lead to financial liabilities or force changes "
        "in business practices, so they add uncertainty for investors.",
    ),
    (
        "Dividend / Buyback",
        re.compile(
            r"\b(dividend|buyback|buy-back|bonus issue|stock split)\b",
            re.I,
        ),
        "Dividends and buybacks show how the company returns cash to "
        "shareholders and signal management confidence in future cash flows.",
    ),
    (
        "Management Change",
        re.compile(
            r"\b(ceo|cfo|chairman|managing director|resign\w*|appoint\w*|"
            r"steps? down)\b",
            re.I,
        ),
        "Changes in senior leadership can shift strategy and execution, "
        "and sudden exits may signal internal problems.",
    ),
    (
        "Fundraising",
        re.compile(
            r"\b(ipo|fpo|rights issue|qip|debt offering|raises \$|"
            r"raises rs|bond issue)\b",
            re.I,
        ),
        "Raising capital can fund growth but may dilute existing "
        "shareholders or increase leverage.",
    ),
    (
        "Analyst Action",
        re.compile(
            r"\b(upgrade[sd]?|downgrade[sd]?|price target|initiates coverage|"
            r"target price)\b",
            re.I,
        ),
        "Analyst rating changes reflect professional expectations and can "
        "influence short-term demand for the stock.",
    ),
]

# The event types highlighted in the "Key Corporate Events" section
KEY_EVENT_TYPES = {
    "Earnings",
    "Acquisition / M&A",
    "Regulatory",
    "Legal",
    "Dividend / Buyback",
    "Management Change",
    "Fundraising",
}

# Wording that signals unconfirmed or speculative reporting
HEDGE_PATTERN = re.compile(
    r"\b(reportedly|rumou?rs?|unconfirmed|allegedly|speculat\w*|"
    r"sources? (?:say|said|familiar)|according to sources|"
    r"in talks|talks to|considering|could|might|may(?!\s+\d)|"
    r"likely to|expected to|plans? to|eyes?)\b",
    re.I,
)

TAG_PATTERN = re.compile(r"<[^>]+>")


class NewsSentimentAgent:

    # ---------------------------------------------
    # 1. DATE AND TEXT HELPERS
    # ---------------------------------------------
    @staticmethod
    def _parse_date(value):
        if value is None:
            return None
        try:
            if isinstance(value, (int, float)):
                return datetime.fromtimestamp(value, tz=timezone.utc)
            text = str(value).strip()
            if text.endswith("Z"):
                text = text[:-1] + "+00:00"
            parsed = datetime.fromisoformat(text)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed
        except (ValueError, OSError, OverflowError):
            return None

    @staticmethod
    def _clean_text(text, limit=320):
        if not text:
            return ""
        text = TAG_PATTERN.sub("", str(text))
        text = re.sub(r"\s+", " ", text).strip()
        if len(text) > limit:
            text = text[:limit].rsplit(" ", 1)[0] + "..."
        return text

    # ---------------------------------------------
    # 2. FETCH NEWS FROM YAHOO FINANCE
    # ---------------------------------------------
    def _fetch_items(self, stock, tab, count):
        """
        Uses stock.get_news() (newer yfinance) and falls back to
        stock.news for older versions.
        """
        try:
            items = stock.get_news(count=count, tab=tab)
            if items:
                return items
        except Exception:
            pass

        if tab == "news":
            try:
                return stock.news or []
            except Exception:
                return []

        return []

    def fetch_news(self, yahoo_ticker, limit):
        stock = yf.Ticker(yahoo_ticker)

        news_items = self._fetch_items(stock, "news", limit)
        press_items = self._fetch_items(stock, "press releases", limit)

        return news_items, press_items

    # ---------------------------------------------
    # 3. NORMALIZE ONE YAHOO NEWS ITEM
    #    (handles both the old and new Yahoo formats)
    # ---------------------------------------------
    def normalize_item(self, item, from_press_tab=False):
        if not isinstance(item, dict):
            return None

        content = item.get("content")

        if isinstance(content, dict):
            title = content.get("title")
            summary = content.get("summary") or content.get("description")
            provider = (content.get("provider") or {}).get("displayName")
            link = (
                (content.get("canonicalUrl") or {}).get("url")
                or (content.get("clickThroughUrl") or {}).get("url")
            )
            published = self._parse_date(
                content.get("pubDate") or content.get("displayTime")
            )
        else:
            title = item.get("title")
            summary = item.get("summary")
            provider = item.get("publisher")
            link = item.get("link")
            published = self._parse_date(item.get("providerPublishTime"))

        title = self._clean_text(title, 220)

        if not title:
            return None

        provider = provider or "Unknown source"

        is_official = from_press_tab or any(
            name in provider.lower() for name in OFFICIAL_PROVIDERS
        )

        return {
            "title": title,
            "summary": self._clean_text(summary),
            "source": provider,
            "url": link,
            "published_at": published.isoformat() if published else None,
            "is_official": is_official,
            "_published_dt": published,
        }

    # ---------------------------------------------
    # 4. SENTIMENT SCORING
    # ---------------------------------------------
    @staticmethod
    def _tokenize(text):
        return re.findall(r"[a-z][a-z'\-]*", text.lower())

    def _score_text(self, text):
        tokens = self._tokenize(text)
        score = 0.0

        for i, token in enumerate(tokens):
            weight = 0.0

            if token in POSITIVE_WORDS:
                weight = POSITIVE_WORDS[token]
            elif token in NEGATIVE_WORDS:
                weight = -NEGATIVE_WORDS[token]

            if weight == 0.0:
                continue

            # Flip the sign when preceded by a negation ("no profit growth")
            window = tokens[max(0, i - 2):i]
            if any(word in NEGATIONS for word in window):
                weight = -weight

            score += weight

        return score

    def classify_sentiment(self, title, summary):
        # Headline carries the most weight, summary adds context
        score = self._score_text(title) + 0.5 * self._score_text(summary)

        if score >= 1:
            label = "Positive"
        elif score <= -1:
            label = "Negative"
        else:
            label = "Neutral"

        confidence = min(abs(score) / 4, 1.0)

        return label, round(score, 2), round(confidence, 2)

    # ---------------------------------------------
    # 5. EVENT DETECTION
    # ---------------------------------------------
    def detect_events(self, title, summary):
        text = f"{title}. {summary}"
        events = []
        explanation = ""

        for name, pattern, why in EVENT_RULES:
            # The headline decides the event; the summary alone is not enough
            # for the broad "Earnings" pattern to avoid false matches.
            target = title if name == "Earnings" else text

            if pattern.search(target):
                events.append(name)

                if not explanation:
                    explanation = why

        return events, explanation

    # ---------------------------------------------
    # 6. UNCERTAINTY DETECTION
    # ---------------------------------------------
    @staticmethod
    def detect_uncertainty(title, summary):
        match = HEDGE_PATTERN.search(f"{title}. {summary}")

        if match:
            return True, match.group(0).lower()

        return False, None

    # ---------------------------------------------
    # 7. DETECT CONFLICTING REPORTS
    # ---------------------------------------------
    @staticmethod
    def detect_conflicts(articles):
        groups = {}

        for article in articles:
            event = article["primary_event"]

            if event == "General":
                continue

            groups.setdefault(event, []).append(article)

        conflicts = []

        for event, items in groups.items():
            positive = [a for a in items if a["sentiment"] == "Positive"]
            negative = [a for a in items if a["sentiment"] == "Negative"]

            if positive and negative:
                conflicts.append({
                    "event": event,
                    "positive_count": len(positive),
                    "negative_count": len(negative),
                    "message": (
                        f"Reports about {event.lower()} disagree: "
                        f"{len(positive)} positive and "
                        f"{len(negative)} negative."
                    ),
                    "positive_headlines": [a["title"] for a in positive[:3]],
                    "negative_headlines": [a["title"] for a in negative[:3]],
                })

        return conflicts

    # ---------------------------------------------
    # 8. OVERALL SENTIMENT
    # ---------------------------------------------
    @staticmethod
    def overall_sentiment(articles):
        positive = sum(1 for a in articles if a["sentiment"] == "Positive")
        negative = sum(1 for a in articles if a["sentiment"] == "Negative")
        neutral = len(articles) - positive - negative

        if positive == 0 and negative == 0:
            label = "Neutral"
        elif positive >= 1.5 * negative:
            label = "Positive"
        elif negative >= 1.5 * positive:
            label = "Negative"
        else:
            label = "Mixed"

        average = (
            round(sum(a["score"] for a in articles) / len(articles), 2)
            if articles else 0.0
        )

        return {
            "sentiment": label,
            "positive": positive,
            "negative": negative,
            "neutral": neutral,
            "average_score": average,
            "article_count": len(articles),
        }

    # ---------------------------------------------
    # 9. FULL ANALYSIS
    # ---------------------------------------------
    def analyze(self, ticker, market, limit):
        cache_key = (ticker.upper(), market.upper(), limit)
        cached = _CACHE.get(cache_key)

        if cached and time.time() - cached[0] < CACHE_TTL_SECONDS:
            return cached[1]

        yahoo_ticker = resolve_ticker(ticker, market)

        news_items, press_items = self.fetch_news(yahoo_ticker, limit)

        normalized = []

        for item in press_items:
            record = self.normalize_item(item, from_press_tab=True)

            if record:
                normalized.append(record)

        for item in news_items:
            record = self.normalize_item(item)

            if record:
                normalized.append(record)

        # Remove duplicate headlines (a press release can appear in both tabs)
        unique = {}

        for record in normalized:
            key = re.sub(r"\W+", "", record["title"].lower())

            if key in unique:
                unique[key]["is_official"] = (
                    unique[key]["is_official"] or record["is_official"]
                )
                continue

            unique[key] = record

        records = list(unique.values())

        records.sort(
            key=lambda r: r["_published_dt"]
            or datetime.min.replace(tzinfo=timezone.utc),
            reverse=True,
        )

        records = records[:limit]

        articles = []

        for index, record in enumerate(records):
            sentiment, score, confidence = self.classify_sentiment(
                record["title"],
                record["summary"],
            )

            events, why = self.detect_events(
                record["title"],
                record["summary"],
            )

            uncertain, hedge_word = self.detect_uncertainty(
                record["title"],
                record["summary"],
            )

            primary_event = events[0] if events else "General"

            articles.append({
                "id": index,
                "title": record["title"],
                "summary": record["summary"],
                "source": record["source"],
                "url": record["url"],
                "published_at": record["published_at"],
                "is_official": record["is_official"],
                "sentiment": sentiment,
                "score": score,
                "confidence": confidence,
                "events": events,
                "primary_event": primary_event,
                "why_it_matters": (
                    why if primary_event in KEY_EVENT_TYPES else ""
                ),
                "uncertain": uncertain,
                "uncertainty_reason": (
                    f"Contains hedging language (\"{hedge_word}\"); "
                    "treat as unconfirmed."
                    if uncertain else None
                ),
            })

        overall = self.overall_sentiment(articles)
        conflicts = self.detect_conflicts(articles)

        key_events = [
            a for a in articles if a["primary_event"] in KEY_EVENT_TYPES
        ]

        official = [a for a in articles if a["is_official"]]

        event_counts = {}

        for article in key_events:
            event_counts[article["primary_event"]] = (
                event_counts.get(article["primary_event"], 0) + 1
            )

        if articles:
            event_text = (
                " Key events: "
                + ", ".join(f"{k} ({v})" for k, v in event_counts.items())
                + "."
                if event_counts else ""
            )

            summary = (
                f"{len(articles)} recent articles found for {yahoo_ticker}: "
                f"{overall['positive']} positive, "
                f"{overall['negative']} negative and "
                f"{overall['neutral']} neutral. "
                f"Overall sentiment is {overall['sentiment'].lower()}."
                f"{event_text}"
            )

            if conflicts:
                summary += (
                    f" {len(conflicts)} conflicting event report(s) "
                    "need a closer look."
                )
        else:
            summary = f"No recent news was found for {yahoo_ticker}."

        result = {
            "success": True,
            "ticker": yahoo_ticker,
            "source": "Yahoo Finance",
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "overall": overall,
            "summary": summary,
            "key_events": key_events,
            "official_announcements": official,
            "conflicts": conflicts,
            "articles": articles,
            "disclaimer": (
                "Sentiment is classified with a keyword-based method on "
                "headlines and summaries, so treat it as a guide, not "
                "investment advice. Official announcements are limited to "
                "company press releases available through Yahoo Finance."
            ),
        }

        # Only cache real results, so a failed retrieval can be retried
        if articles:
            _CACHE[cache_key] = (time.time(), result)

        return result


# CREATE AGENT INSTANCE
news_agent = NewsSentimentAgent()


# ---------------------------------------------
# FASTAPI ENDPOINT
# ---------------------------------------------
@router.get("/analyze/{ticker}")
def analyze_news(
    ticker: str,
    market: str = Query("NSE"),
    limit: int = Query(15, ge=5, le=30),
    current_user=Depends(get_current_user)
):
    try:
        return news_agent.analyze(
            ticker=ticker,
            market=market,
            limit=limit
        )

    except HTTPException:
        raise

    except ValueError as e:
        raise HTTPException(
            status_code=400,
            detail=str(e)
        )

    except Exception as e:
        print("News Sentiment Error:", str(e))

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve news and sentiment analysis."
        )