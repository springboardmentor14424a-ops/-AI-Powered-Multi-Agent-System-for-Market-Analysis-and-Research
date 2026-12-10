"""
Module 5 Router: News and Sentiment Analysis Agent
Exposes live financial news, official corporate announcements (SEC EDGAR / exchange news),
ML-predicted sentiment (trained on FinancialPhraseBank), event summaries, and conflict/uncertainty alerts.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from database.connection import get_db
from routers.stocks import get_company_profile
from services.news_sentiment import (
    analyze_company_news_and_sentiment,
    get_sentiment_model_metadata,
)

router = APIRouter(prefix="/api/agent/news", tags=["news-agent"])


def _clean_opt_str(val: Any) -> Optional[str]:
    """Unwrap Query(...) default objects when endpoint functions are invoked directly."""
    if isinstance(val, str):
        stripped = val.strip()
        return stripped or None
    return None


@router.get("/model/info")
async def get_news_sentiment_model_info() -> Dict[str, Any]:
    """Return metadata and benchmark results for the trained FinancialPhraseBank sentiment model."""
    try:
        return get_sentiment_model_metadata()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@router.get("/{ticker}")
async def run_news_and_sentiment_agent(
    ticker: str,
    market: Optional[str] = Query(None, description="Optional market hint (NSE, BSE, NASDAQ, NYSE)"),
    company_name: Optional[str] = Query(None, description="Optional company name override"),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """
    Analyze live financial news and official corporate announcements for `ticker`
    using the highest-accuracy ML classifier trained on yiogrdg/FinancialPhraseBank.
    """
    clean_ticker = (ticker or "").strip().upper()
    if not clean_ticker:
        raise HTTPException(status_code=400, detail="Ticker symbol is required.")

    mkt = _clean_opt_str(market)
    cname = _clean_opt_str(company_name)
    sector: Optional[str] = None

    # Resolve company profile metadata to enrich RSS / EDGAR search accuracy
    try:
        profile = await get_company_profile(clean_ticker, market=mkt, db=db)
        if isinstance(profile, dict):
            cname = cname or profile.get("company_name")
            mkt = mkt or profile.get("market") or profile.get("exchange")
            sector = profile.get("sector")
        else:
            cname = cname or getattr(profile, "company_name", None)
            mkt = mkt or getattr(profile, "market", None) or getattr(profile, "exchange", None)
            sector = getattr(profile, "sector", None)
    except Exception:
        # Proceed gracefully even if profile API is rate-limited
        pass

    try:
        return await analyze_company_news_and_sentiment(
            ticker=clean_ticker,
            company_name=cname,
            market=mkt,
            sector=sector,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"News & sentiment analysis failed: {exc}")
