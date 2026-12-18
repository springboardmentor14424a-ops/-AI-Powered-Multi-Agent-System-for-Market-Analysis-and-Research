"""
Module 6 Router: Risk Analysis Agent
Evaluates historical volatility, maximum drawdown, financial & sector risks,
cross-agent conflicts (Fundamental vs Technical vs News & Sentiment),
missing/outdated data reliability, and alternative scenarios opposite to the ML forecast.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from database.connection import get_db
from services.risk_analysis import run_risk_analysis_agent
from services.technical_analysis import PERIOD_BAR_COUNTS

router = APIRouter(prefix="/api/agent/risk", tags=["risk-analysis-agent"])


@router.get("/{ticker}")
async def analyze_stock_risks(
    ticker: str,
    market: Optional[str] = Query(None, description="Stock exchange: NSE, BSE, NASDAQ, NYSE"),
    period: str = Query("2y", description="Risk analysis lookback window: 6mo, 1y, 2y, 5y, max"),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """
    Execute comprehensive Risk Analysis Agent synthesizing Technical, Fundamental,
    and News & Sentiment findings for `ticker`.
    """
    clean_ticker = (ticker or "").strip().upper()
    if not clean_ticker:
        raise HTTPException(status_code=400, detail="Ticker symbol is required.")

    raw_market = market.strip().upper() if isinstance(market, str) and market.strip() else None
    raw_period = period.strip().lower() if isinstance(period, str) and period.strip() else "2y"
    if raw_period not in PERIOD_BAR_COUNTS:
        raw_period = "2y"

    try:
        return await run_risk_analysis_agent(
            clean_ticker,
            market=raw_market,
            period=raw_period,
            db=db,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Risk analysis failed: {exc}")
