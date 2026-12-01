from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from ..database import get_db
from ..deps import get_current_user
from ..models import User, UserPreference
from ..schemas import Market
from ..services.fundamental_agent import analyze_fundamentals
from ..services.market_data import NoDataError, ProviderError

router = APIRouter(prefix="/fundamental", tags=["fundamental-agent"])


@router.get("/{ticker}")
def get_fundamental_analysis(
    ticker: str,
    market: Market | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    pref = db.get(UserPreference, current_user.user_id)
    market = market or (pref.market if pref else "NSE")
    try:
        return analyze_fundamentals(ticker, market)
    except NoDataError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc))