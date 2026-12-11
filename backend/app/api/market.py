from fastapi import APIRouter, HTTPException, Query
from app.services.market_data import search_companies, fetch_market_bundle

router = APIRouter(prefix="/api/market", tags=["Market Data"])


@router.get("/search")
def market_search(
    q: str = Query(..., min_length=1, description="Company name or ticker symbol"),
    market: str | None = Query(default=None, description="NSE, BSE, NASDAQ, or NYSE"),
    limit: int = Query(default=8, ge=1, le=25, description="Maximum number of results"),
):
    try:
        results = search_companies(query=q, market=market, limit=limit)
        return {"results": results}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Market search failed: {exc}",
        ) from exc


@router.get("/quote")
def market_quote(
    symbol: str = Query(..., min_length=1, description="Ticker symbol or company query"),
    market: str = Query(default="NASDAQ", description="NSE, BSE, NASDAQ, or NYSE"),
    period: str = Query(default="1 Year", description="1 Month, 3 Months, 6 Months, 1 Year, or 5 Years"),
):
    try:
        return fetch_market_bundle(symbol=symbol, market=market, period=period)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Market quote lookup failed: {exc}",
        ) from exc