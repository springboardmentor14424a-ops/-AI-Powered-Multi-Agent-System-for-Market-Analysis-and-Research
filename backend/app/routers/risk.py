import re

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..analysis.risk import RiskAnalysis
from ..database import get_db
from ..deps import get_current_user
from ..models import User, UserPreference
from ..schemas import Market
from ..services.market_data import NoDataError, ProviderError
from ..services.risk_agent import analyze_company_risk

router = APIRouter(prefix="/risk", tags=["risk-agent"])

TICKER_RE = re.compile(r"[A-Za-z0-9.\-&^]{1,20}")


@router.get("/{ticker}", response_model=RiskAnalysis)
def get_risk_analysis(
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
        return analyze_company_risk(ticker, market)
    except NoDataError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
