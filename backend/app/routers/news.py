import re

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..analysis.news import NewsSentimentAnalysis
from ..database import get_db
from ..deps import get_current_user
from ..models import User, UserPreference
from ..schemas import Market
from ..services.market_data import ProviderError
from ..services.news_agent import analyze_company_news

router = APIRouter(prefix="/news", tags=["news-agent"])

TICKER_RE = re.compile(r"[A-Za-z0-9.\-&^]{1,20}")


@router.get("/{ticker}", response_model=NewsSentimentAnalysis)
def get_news_analysis(
    ticker: str,
    market: Market | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not TICKER_RE.fullmatch(ticker):
        raise HTTPException(status_code=422, detail="Invalid ticker symbol")
    pref = db.get(UserPreference, current_user.user_id)
    market = market or (pref.market if pref else "NSE")
    try:
        return analyze_company_news(ticker, market, db=db, user_id=current_user.user_id)
    except ProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
