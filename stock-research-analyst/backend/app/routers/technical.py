from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from .. import market_data, technical
from ..database import get_db
from ..deps import get_current_user
from ..models import User
from ..schemas import AnalysisPeriod, Market
from ..sources import SOURCE_NAME, date_to_datetime, record_source_safe
from ..stock_service import resolve

router = APIRouter(prefix="/technical", tags=["technical analysis"])


@router.get("/analysis", response_model=dict[str, Any])
def technical_analysis(
    ticker: str = Query(min_length=1, max_length=20),
    market: Market = Query(),
    period: AnalysisPeriod = Query(default="1Y"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """SMA, EMA, RSI, MACD, volatility, price trend and predefined technical conditions."""
    stock = resolve(ticker, market)
    if stock is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Unknown ticker for the selected market.")
    fetch = technical.fetch_period_for(period)  # extra history so long averages are warmed up
    try:
        rows, retrieved_at, fresh = market_data.get_history_with_meta(stock["provider_symbol"], fetch)
    except market_data.NoDataError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No price data found for this stock.")
    except market_data.MarketDataError:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            detail="Could not fetch prices from Yahoo Finance right now. Please try again in a minute.",
        )
    info = record_source_safe(
        db, user_id=user.user_id, ticker=stock["ticker"], market=market, data_type="price_history",
        retrieved_at=retrieved_at, publication_time=date_to_datetime(rows[-1]["date"]), record_count=len(rows), period=fetch,
    )
    return {
        "ticker": stock["ticker"], "company_name": stock["name"], "market": market,
        "provider_symbol": stock["provider_symbol"],
        **technical.analyze(rows, period),
        "source": {"section": "price_history", "name": SOURCE_NAME, "url": info["url"],
                   "retrieved_at": info["retrieved_at"], "from_cache": not fresh},
    }
