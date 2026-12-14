from typing import Any, Dict
from fastapi import APIRouter, Depends, HTTPException
from app.risk_analysis_agent import run_risk_analysis

# Adjust these imports to match the existing authentication definitions in main.py.
from app.security import get_authenticated_user
from app.models import User

router = APIRouter(tags=["Module 6 - Risk Analysis"])

@router.post("/stocks/{ticker}/risk-analysis")
def risk_analysis_endpoint(
    ticker: str,
    payload: Dict[str, Any],
    current_user: User = Depends(get_authenticated_user)
):
    """
    POST body fields:
      historical_data: {"historical_data": [{"date": "...", "close": 123}, ...]}
      fundamental_analysis: result object from Fundamental Analysis Agent
      technical_analysis: result object from Technical Analysis Agent
      news_analysis: result object from News and Sentiment Agent
      sector_risks: optional list of sector risk notes
    """
    try:
        return run_risk_analysis(
            ticker=ticker,
            historical_data=payload.get("historical_data"),
            fundamental_analysis=payload.get("fundamental_analysis"),
            technical_analysis=payload.get("technical_analysis"),
            news_analysis=payload.get("news_analysis"),
            sector_risks=payload.get("sector_risks", [])
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Risk analysis failed: {exc}")
