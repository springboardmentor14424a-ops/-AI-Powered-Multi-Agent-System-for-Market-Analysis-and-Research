from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import get_current_user
from app.models import Watchlist
from app.forecast_service import forecast_ticker   # NEW

router = APIRouter(
    prefix="/watchlist",
    tags=["Watchlist"]
)


class WatchlistRequest(BaseModel):
    ticker: str


# 1. Add a stock
@router.post("/add")
def add_stock(
    request: WatchlistRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    ticker = request.ticker.strip().upper()

    if not ticker:
        raise HTTPException(
            status_code=400,
            detail="Ticker cannot be empty"
        )

    existing = db.query(Watchlist).filter(
        Watchlist.user_id == current_user.user_id,
        Watchlist.ticker == ticker
    ).first()

    if existing:
        raise HTTPException(
            status_code=409,
            detail="Stock already exists in your watchlist"
        )

    new_stock = Watchlist(
        user_id=current_user.user_id,
        ticker=ticker
    )

    db.add(new_stock)
    db.commit()
    db.refresh(new_stock)

    return {
        "message": "Stock added successfully",
        "id": new_stock.id,
        "ticker": new_stock.ticker
    }


# 2. Get the logged-in user's watchlist
@router.get("/")
def get_watchlist(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    stocks = db.query(Watchlist).filter(
        Watchlist.user_id == current_user.user_id
    ).order_by(Watchlist.created_at.desc()).all()

    return [
        {
            "id": stock.id,
            "ticker": stock.ticker,
            "created_at": stock.created_at
        }
        for stock in stocks
    ]


# 3. NEW: history + 7-day forecast for chart
#    GET /watchlist/forecast                    -> whole watchlist
#    GET /watchlist/forecast?tickers=TCS,INFY   -> only the selected ones
@router.get("/forecast")
def get_watchlist_forecast(
    tickers: Optional[str] = Query(None, description="Comma-separated, e.g. TCS,INFY"),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    saved = [
        s.ticker for s in db.query(Watchlist).filter(
            Watchlist.user_id == current_user.user_id
        ).all()
    ]

    if tickers:
        wanted = [t.strip().upper() for t in tickers.split(",") if t.strip()]
        selected = [t for t in wanted if t in saved]   # only stocks in THEIR watchlist
    else:
        selected = saved

    if not selected:
        raise HTTPException(
            status_code=404,
            detail="No matching stocks in your watchlist"
        )

    results = {}
    for t in selected:
        try:
            results[t] = forecast_ticker(t)
        except Exception as e:           # one bad ticker shouldn't break the whole chart
            results[t] = {"error": str(e)}
    return results


# 4. Remove a stock
@router.delete("/{stock_id}")
def remove_stock(
    stock_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    stock = db.query(Watchlist).filter(
        Watchlist.id == stock_id,
        Watchlist.user_id == current_user.user_id
    ).first()

    if not stock:
        raise HTTPException(
            status_code=404,
            detail="Stock not found in your watchlist"
        )

    db.delete(stock)
    db.commit()

    return {
        "message": "Stock removed successfully"
    }