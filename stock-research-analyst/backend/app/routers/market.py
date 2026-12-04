from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from .. import fundamentals as fundamentals_service
from .. import market_data
from ..database import get_db
from ..deps import get_current_user
from ..market_support import market_list
from ..models import User
from ..schemas import AnalysisPeriod, FundamentalsOut, HistoryOut, Market, MarketInfoOut
from ..sources import SOURCE_NAME, date_to_datetime, record_fundamentals_sources, record_source_safe
from ..stock_service import resolve

router = APIRouter(prefix="/market", tags=["market data"])


def _resolve_or_404(ticker: str, market: str) -> dict:
    stock = resolve(ticker, market)
    if stock is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Unknown ticker for the selected market.")
    return stock


@router.get("/supported", response_model=list[MarketInfoOut])
def supported_markets(_user: User = Depends(get_current_user)):
    """Markets the app supports and the ticker format Yahoo Finance needs for each."""
    return market_list()


@router.get("/history", response_model=HistoryOut)
def price_history(
    ticker: str = Query(min_length=1, max_length=20),
    market: Market = Query(),
    period: AnalysisPeriod = Query(default="6M"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Daily OHLCV (Open, High, Low, Close, Volume) history for a stock, oldest first."""
    stock = _resolve_or_404(ticker, market)
    try:
        rows, retrieved_at, fresh = market_data.get_history_with_meta(stock["provider_symbol"], period)
    except market_data.NoDataError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No price data found for this stock and period.")
    except market_data.MarketDataError:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            detail="Could not fetch prices from Yahoo Finance right now. Please try again in a minute.",
        )

    info = record_source_safe(
        db, user_id=user.user_id, ticker=stock["ticker"], market=market, data_type="price_history",
        retrieved_at=retrieved_at, publication_time=date_to_datetime(rows[-1]["date"]),
        record_count=len(rows), period=period,
    )
    return {
        "ticker": stock["ticker"],
        "company_name": stock["name"],
        "market": market,
        "provider_symbol": stock["provider_symbol"],
        "period": period,
        "interval": "1d",
        "count": len(rows),
        "data": rows,
        "source": {"section": "price_history", "name": SOURCE_NAME, "url": info["url"],
                   "retrieved_at": info["retrieved_at"], "from_cache": not fresh},
    }


@router.get("/fundamentals", response_model=FundamentalsOut)
def company_fundamentals(
    ticker: str = Query(min_length=1, max_length=20),
    market: Market = Query(),
    frequency: Literal["annual", "quarterly"] = Query(default="annual"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Company profile plus income statement, balance sheet and cash flow (whatever Yahoo has)."""
    stock = _resolve_or_404(ticker, market)
    try:
        result, retrieved_at, fresh = fundamentals_service.get_fundamentals(stock["provider_symbol"], frequency)
    except market_data.NoDataError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Yahoo Finance has no company data for this stock.")
    except market_data.MarketDataError:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            detail="Could not fetch company data from Yahoo Finance right now. Please try again in a minute.",
        )

    infos = record_fundamentals_sources(
        db, user_id=user.user_id, ticker=stock["ticker"], market=market, result=result, retrieved_at=retrieved_at
    )
    sources = [
        {"section": i["data_type"], "name": SOURCE_NAME, "url": i["url"], "retrieved_at": i["retrieved_at"], "from_cache": not fresh}
        for i in infos
    ]

    return {
        "ticker": stock["ticker"],
        "company_name": stock["name"],
        "market": market,
        "provider_symbol": stock["provider_symbol"],
        "frequency": frequency,
        "profile": result["profile"],
        "income_statement": result["statements"]["income_statement"],
        "balance_sheet": result["statements"]["balance_sheet"],
        "cash_flow": result["statements"]["cash_flow"],
        "unavailable": result["unavailable"],
        "sources": sources,
    }
