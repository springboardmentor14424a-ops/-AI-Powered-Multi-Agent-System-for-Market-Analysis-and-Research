"""
News and Sentiment Agent.
Integrates Finnhub API (with Yahoo Finance news fallback) to retrieve real financial news:
headlines, descriptions, sources, publication dates, and original URLs.
Analyzes sentiment with Google Gemini API and structured classification.
"""

from typing import List, Dict, Any, Optional
import os
import re
import logging
from datetime import datetime, timedelta
import yfinance as yf
from app.config import get_settings
from app.schemas.agent_schemas import NewsArticle, NewsSentimentResponse
from app.services.gemini_service import generate_gemini_content, generate_gemini_json

logger = logging.getLogger(__name__)


def _classify_sentiment_heuristic(text: str) -> tuple[str, float]:
    """
    Financial sentiment lexicons using word-boundary matching for accurate, deterministic classification.
    Returns (label, score between -1.0 and 1.0).
    """
    lower = text.lower()

    pos_words = [
        "surge", "surges", "surging", "gain", "gains", "jump", "jumps", "rally", "rallies",
        "beat", "beats", "record", "growth", "profit", "profits", "profitable", "bull", "bullish",
        "upgrade", "upgrades", "outperform", "soar", "soars", "positive", "optimistic",
        "boost", "boosts", "dividend", "strong", "breakthrough", "expands", "expansion",
        "momentum", "innovation", "buyback", "rebound", "upside", "tailwind"
    ]
    neg_words = [
        "plunge", "plunges", "drop", "drops", "fall", "falls", "slump", "slumps",
        "loss", "losses", "miss", "misses", "bear", "bearish", "downgrade", "downgrades",
        "underperform", "lawsuit", "investigation", "decline", "declines", "warning",
        "layoffs", "debt crisis", "fraud", "scandal", "crash", "recession", "weak",
        "headwind", "headwinds", "antitrust", "fine", "fined", "penalty", "selloff", "tumble"
    ]

    pos_count = sum(1 for w in pos_words if re.search(rf"\b{re.escape(w)}\b", lower))
    neg_count = sum(1 for w in neg_words if re.search(rf"\b{re.escape(w)}\b", lower))

    total = pos_count + neg_count
    if total == 0:
        return "Neutral", 0.0

    score = (pos_count - neg_count) / float(total)
    score = round(max(-1.0, min(1.0, score)), 2)

    if score >= 0.2:
        return "Positive", score
    elif score <= -0.2:
        return "Negative", score
    else:
        return "Neutral", score


def fetch_raw_news(symbol: str) -> List[Dict[str, Any]]:
    """
    Fetches real news from Finnhub API if FINNHUB_API_KEY is available;
    falls back cleanly to yfinance news feed so real market news is ALWAYS retrieved.
    """
    settings = get_settings()
    finnhub_key = settings.FINNHUB_API_KEY or os.getenv("FINNHUB_API_KEY") or ""
    articles: List[Dict[str, Any]] = []

    # 1. Try Finnhub API
    if finnhub_key:
        try:
            import finnhub
            finnhub_client = finnhub.Client(api_key=finnhub_key)
            to_date = datetime.utcnow().strftime("%Y-%m-%d")
            from_date = (datetime.utcnow() - timedelta(days=30)).strftime("%Y-%m-%d")
            raw = finnhub_client.company_news(symbol, _from=from_date, to=to_date)
            if raw and isinstance(raw, list):
                for item in raw[:15]:
                    dt_str = datetime.utcfromtimestamp(item.get("datetime", 0)).strftime("%Y-%m-%d %H:%M UTC") if item.get("datetime") else "Recent"
                    articles.append({
                        "headline": item.get("headline", ""),
                        "description": item.get("summary", ""),
                        "source": item.get("source", "Finnhub News"),
                        "published_at": dt_str,
                        "url": item.get("url", f"https://finance.yahoo.com/quote/{symbol}"),
                    })
        except Exception as e:
            logger.warning(f"Finnhub news query error for {symbol}: {e}")

    # 2. Fallback to Yahoo Finance News (real live financial news with dates & links)
    if not articles:
        try:
            import re as _re
            ticker = yf.Ticker(symbol)
            yf_news = getattr(ticker, "news", [])
            if yf_news and isinstance(yf_news, list):
                for item in yf_news[:12]:
                    # Support both new yfinance nested 'content' schema and legacy flat schema
                    content = item.get("content") if isinstance(item.get("content"), dict) else item

                    title = (content.get("title") or content.get("headline") or "").strip()
                    if not title:
                        continue

                    # URL extraction
                    link = None
                    if isinstance(content.get("canonicalUrl"), dict):
                        link = content["canonicalUrl"].get("url")
                    if not link and isinstance(content.get("clickThroughUrl"), dict):
                        link = content["clickThroughUrl"].get("url")
                    if not link:
                        link = content.get("link") or content.get("url") or f"https://finance.yahoo.com/quote/{symbol}"

                    # Publisher extraction
                    publisher = None
                    if isinstance(content.get("provider"), dict):
                        publisher = content["provider"].get("displayName")
                    if not publisher:
                        publisher = content.get("publisher") or content.get("source") or "Yahoo Finance"

                    # Publication timestamp
                    pub_date_iso = content.get("pubDate") or content.get("displayTime")
                    pub_time = content.get("providerPublishTime")
                    if pub_date_iso:
                        dt_str = str(pub_date_iso).replace("T", " ").replace("Z", " UTC")
                    elif pub_time:
                        dt_str = datetime.utcfromtimestamp(pub_time).strftime("%Y-%m-%d %H:%M UTC")
                    else:
                        dt_str = "Recent"

                    # Summary / Description cleanup
                    raw_desc = content.get("summary") or content.get("description") or ""
                    clean_desc = _re.sub(r"<[^>]+>", "", str(raw_desc)).strip()
                    if not clean_desc and "relatedTickers" in content and content["relatedTickers"]:
                        clean_desc = f"Related tickers: {', '.join(content['relatedTickers'])}"

                    articles.append({
                        "headline": title,
                        "description": clean_desc,
                        "source": publisher,
                        "published_at": dt_str,
                        "url": link,
                    })
        except Exception as e:
            logger.warning(f"Yahoo Finance news query error for {symbol}: {e}")

    return articles


def run_news_sentiment_analysis(symbol: str) -> NewsSentimentResponse:
    """
    Retrieves company news and runs sentiment analysis using Google Gemini (batch JSON scoring)
    and financial lexicon classification fallback.
    """
    raw_articles = fetch_raw_news(symbol)

    # Attempt Gemini batch sentiment scoring if API key is configured
    ai_scores_by_idx: Dict[int, tuple[str, float]] = {}
    if raw_articles:
        batch_lines = [
            f"{idx}: {art.get('headline', '').strip()} | {art.get('description', '').strip()[:180]}"
            for idx, art in enumerate(raw_articles[:15])
        ]
        gemini_batch = generate_gemini_json(
            prompt=f"""
Classify the financial market sentiment for stock {symbol} for each numbered news item below.
Return a JSON object: {{"items": [{{"index": 0, "sentiment": "Positive|Negative|Neutral", "score": 0.65}}]}}
where score is a float from -1.0 (very bearish) to +1.0 (very bullish).

Articles:
{chr(10).join(batch_lines)}
""",
            system_instruction="You are a quantitative financial sentiment classifier.",
        )
        if isinstance(gemini_batch, dict) and isinstance(gemini_batch.get("items"), list):
            for entry in gemini_batch["items"]:
                if isinstance(entry, dict) and "index" in entry:
                    try:
                        idx = int(entry["index"])
                        lbl = str(entry.get("sentiment", "Neutral")).capitalize()
                        if lbl not in ("Positive", "Negative", "Neutral"):
                            lbl = "Neutral"
                        sc = round(max(-1.0, min(1.0, float(entry.get("score", 0.0)))), 2)
                        ai_scores_by_idx[idx] = (lbl, sc)
                    except (ValueError, TypeError):
                        continue

    parsed_articles: List[NewsArticle] = []
    total_score = 0.0
    pos_count = 0
    neg_count = 0
    neu_count = 0

    headlines_for_ai: List[str] = []

    for idx, art in enumerate(raw_articles):
        headline = art.get("headline", "").strip()
        desc = art.get("description", "").strip()
        full_text = f"{headline}. {desc}"

        if idx in ai_scores_by_idx:
            label, score = ai_scores_by_idx[idx]
        else:
            label, score = _classify_sentiment_heuristic(full_text)
        
        if label == "Positive":
            pos_count += 1
        elif label == "Negative":
            neg_count += 1
        else:
            neu_count += 1
            
        total_score += score
        headlines_for_ai.append(f"[{art.get('published_at')}] ({art.get('source')}) {headline}")

        parsed_articles.append(
            NewsArticle(
                headline=headline,
                description=desc if desc else None,
                source=art.get("source", "Market News"),
                published_at=art.get("published_at", "Recent"),
                url=art.get("url", f"https://finance.yahoo.com/quote/{symbol}"),
                sentiment=label,
                sentiment_score=score,
                summary=desc[:160] + "..." if len(desc) > 160 else (desc if desc else None),
            )
        )

    # Compute overall metrics
    n = len(parsed_articles)
    if n > 0:
        overall_score = round(total_score / float(n), 2)
    else:
        overall_score = 0.0

    if overall_score >= 0.15:
        overall_sentiment = "Positive"
    elif overall_score <= -0.15:
        overall_sentiment = "Negative"
    else:
        overall_sentiment = "Neutral"

    # AI Executive Summary via Gemini
    if headlines_for_ai:
        prompt = f"""
You are an expert market news and sentiment analyst. Synthesize the following news headlines for {symbol}:

{chr(10).join(headlines_for_ai[:10])}

Aggregate Metrics:
- Positive Articles: {pos_count}
- Negative Articles: {neg_count}
- Neutral Articles: {neu_count}
- Overall Sentiment Score: {overall_score} ({overall_sentiment})

Provide a concise, 3-4 sentence executive synthesis covering:
1. Prevailing media narratives and catalyst events
2. Market reception / investor sentiment tone
3. Near-term risks or opportunities highlighted in the press
"""
        system_instruction = "You are a quantitative financial sentiment analyst specializing in news catalyst analysis."
        ai_summary = generate_gemini_content(prompt=prompt, system_instruction=system_instruction)
    else:
        ai_summary = None

    if not ai_summary:
        if n > 0:
            ai_summary = (
                f"Recent media coverage for {symbol} is predominantly {overall_sentiment.lower()} "
                f"with a composite sentiment score of {overall_score:+.2f} based on {n} curated articles "
                f"({pos_count} positive, {neg_count} negative, {neu_count} neutral). "
                f"Market narrative is tracking underlying corporate execution and sector dynamics."
            )
        else:
            ai_summary = f"No recent headlines detected for {symbol}. Market sentiment remains neutral."

    return NewsSentimentResponse(
        symbol=symbol,
        articles=parsed_articles,
        overall_sentiment=overall_sentiment,
        overall_score=overall_score,
        positive_count=pos_count,
        negative_count=neg_count,
        neutral_count=neu_count,
        executive_summary=ai_summary,
    )
