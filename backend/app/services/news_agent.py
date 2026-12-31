from datetime import datetime, timezone
from sqlalchemy.orm import Session

from ..analysis.news import NewsSentimentAnalysis, analyze_news
from . import market_data
from .sources import record_source


def analyze_company_news(
    ticker: str,
    market: str,
    db: Session | None = None,
    user_id: int | None = None,
    limit: int = 15,
) -> NewsSentimentAnalysis:
    raw = market_data.fetch_news(ticker, market, limit=limit)
    result = analyze_news(raw, ticker, market)

    if db is not None and user_id is not None and result.articles:
        for art in result.articles[:5]:
            if art.url:
                record_source(
                    db=db,
                    user_id=user_id,
                    source_type="news_article",
                    title=art.title[:300],
                    url=art.url[:500],
                    payload={"title": art.title, "published_at": art.published_at},
                    retrieved_at=result.retrieved_at
                    if isinstance(result.retrieved_at, datetime)
                    else datetime.now(timezone.utc),
                )

    return result
