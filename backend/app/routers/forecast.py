import re
from typing import Literal

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..analysis.forecast import ForecastResult, forecast_price
from ..database import get_db
from ..deps import get_current_user
from ..models import User, UserPreference
from ..schemas import Market
from ..services import market_data
from ..services.market_data import NoDataError, ProviderError

router = APIRouter(prefix="/stocks", tags=["price forecast"])

TICKER_RE = re.compile(r"[A-Za-z0-9.\-&^]{1,20}")
HISTORY_DAYS = 130  # about 6 months of past prices drawn next to the forecast


class HistoryPoint(BaseModel):
    date: str
    close: float


class ForecastOut(BaseModel):
    symbol: str
    market: str
    source: str
    forecast: ForecastResult
    history: list[HistoryPoint]


@router.get("/{ticker}/forecast", response_model=ForecastOut)
def forecast(
    ticker: str,
    market: Market | None = None,
    horizon: Literal["1W", "2W", "3W", "1M"] = "1W",
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not TICKER_RE.fullmatch(ticker):
        raise HTTPException(status_code=422, detail="Invalid ticker symbol")

    pref = db.get(UserPreference, current_user.user_id)
    market = market or (pref.market if pref else "NSE")

    try:
        history = market_data.fetch_history(ticker, market, "5Y")
    except NoDataError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    df = pd.DataFrame(history["prices"])
    if df.empty:
        raise HTTPException(status_code=404, detail="No price data available for this stock")
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").set_index("date")

    try:
        result = forecast_price(df, horizon)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    recent = df.iloc[-HISTORY_DAYS:]
    return ForecastOut(
        symbol=history["symbol"], market=market,
        source=history.get("source", "Yahoo Finance (via yfinance)"),
        forecast=result,
        history=[HistoryPoint(date=str(i)[:10], close=round(float(c), 2)) for i, c in recent["close"].items()],
    )
