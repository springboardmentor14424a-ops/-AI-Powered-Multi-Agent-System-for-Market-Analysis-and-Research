import math
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..analysis.forecast import ForecastSummary, forecast_all
from ..analysis.momentum import MomentumAnalysis, analyze_momentum
from ..analysis.signals import SignalReport, analyze_signals
from ..analysis.trend import TrendAnalysis, analyze_trend
from ..database import get_db
from ..deps import get_current_user
from ..models import User, UserPreference
from ..schemas import Market, Period
from ..services import market_data
from ..services.market_data import NoDataError, ProviderError

router = APIRouter(prefix="/stocks", tags=["technical analysis"])

TICKER_RE = re.compile(r"[A-Za-z0-9.\-&^]{1,20}")
SHOW_DAYS = {"1M": 21, "3M": 63, "6M": 126, "1Y": 252, "5Y": None}


class ChartPoint(BaseModel):
    date: str
    open: float
    high: float
    low: float
    close: float
    volume: int
    sma_20: float | None = None
    sma_50: float | None = None
    sma_200: float | None = None
    ema_12: float | None = None
    ema_20: float | None = None
    ema_26: float | None = None
    ema_50: float | None = None
    rsi_14: float | None = None
    macd: float | None = None
    macd_signal: float | None = None
    macd_hist: float | None = None
    vol_20: float | None = None


class TechnicalOut(BaseModel):
    period: str
    analysis: TrendAnalysis
    momentum: MomentumAnalysis
    signals: SignalReport
    forecast: ForecastSummary
    series: list[ChartPoint]


def _num(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) or math.isinf(x) else round(x, 4)


@router.get("/{ticker}/technical", response_model=TechnicalOut)
def technical(
    ticker: str,
    market: Market | None = None,
    period: Period | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not TICKER_RE.fullmatch(ticker):
        raise HTTPException(status_code=422, detail="Invalid ticker symbol")

    pref = db.get(UserPreference, current_user.user_id)
    market = market or (pref.market if pref else "NSE")
    period = period or (pref.default_period if pref else "1Y")

    # Always fetch 5 years: the 200-day average needs warm-up data before the
    # period the user wants to see. The history call is cached for 5 minutes.
    try:
        history = market_data.fetch_history(ticker, market, "5Y")
    except NoDataError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    try:
        analysis, df = analyze_trend(history, ticker.strip().upper(), history["symbol"], market)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    momentum, df = analyze_momentum(df)
    signals, df = analyze_signals(df)
    try:
        forecast = forecast_all(df)
    except Exception:  # the forecast is an extra: it must never break the technical page
        forecast = ForecastSummary(available=False, note="The forecast could not be calculated for this stock.")

    days = SHOW_DAYS[period]
    view = df.iloc[-days:] if days else df
    columns = ["sma_20", "sma_50", "sma_200", "ema_12", "ema_20", "ema_26", "ema_50",
               "rsi_14", "macd", "macd_signal", "macd_hist", "vol_20"]
    series = [
        ChartPoint(
            date=str(idx)[:10],
            open=float(row["open"]), high=float(row["high"]), low=float(row["low"]),
            close=float(row["close"]), volume=int(row["volume"]),
            **{c: _num(row[c]) for c in columns},
        )
        for idx, row in view.iterrows()
    ]
    return TechnicalOut(period=period, analysis=analysis, momentum=momentum, signals=signals, forecast=forecast, series=series)
