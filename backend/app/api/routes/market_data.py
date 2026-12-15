import logging
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from yfinance.exceptions import YFRateLimitError, YFTickerMissingError

from app.core.security import search_owner
from app.db.models import Market, SearchEntry
from app.market_data.company import CompanyProfile, FinancialStatement, Frequency, SearchResults, StatementType
from app.market_data.history import (
    History, HistoryProvider, HistoryUnavailable, InvalidTicker, Period, ProviderError,
)
from app.market_data.yahoo import YahooHistoryProvider
from app.market_data.yahoo_company import ListingUnavailable, YahooCompanyProvider

router = APIRouter(prefix="/market-data", tags=["Market data"])
Ticker = Annotated[str, Query(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9][A-Za-z0-9.&-]*$")]
CompanyProvider = Annotated[YahooCompanyProvider, Depends(YahooCompanyProvider)]


@contextmanager
def company_request():
    try:
        yield
    except InvalidTicker as exc:
        raise HTTPException(422, str(exc)) from exc
    except (ListingUnavailable, YFTickerMissingError) as exc:
        raise HTTPException(404, "Company listing unavailable") from exc
    except Exception as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        if isinstance(exc, YFRateLimitError) or status == 429:
            raise HTTPException(429, "Yahoo Finance rate limit reached. Try again later.") from exc
        if status == 404:
            raise HTTPException(404, "Requested data unavailable") from exc
        logging.getLogger(__name__).warning("Yahoo Finance request failed (%s)", type(exc).__name__)
        raise HTTPException(502, "Yahoo Finance request failed or returned invalid data") from exc


@router.get("/search")
def search_companies(q: Annotated[str, Query(min_length=1, max_length=100)], provider: CompanyProvider,
                     response: Response, owner=Depends(search_owner),
                     market: Market | None = None, limit: Annotated[int, Query(ge=1, le=50)] = 10) -> SearchResults:
    """Search company names and symbols within Yahoo's supported exchange matches."""
    with company_request():
        result = provider.search(q, market, limit)
    response.headers["Vary"] = "Authorization"
    if owner:
        user, db = owner
        db.add(SearchEntry(user_id=user.user_id, query=q.strip(), market=market))
        db.commit()
        response.headers["Cache-Control"] = "private, no-store"
    return result


@router.get("/profile")
def company_profile(market: Market, ticker: Ticker, provider: CompanyProvider) -> CompanyProfile:
    with company_request():
        return provider.profile(market, ticker)


@router.get("/statements")
def financial_statements(market: Market, ticker: Ticker, statement: StatementType,
                         provider: CompanyProvider, frequency: Frequency = "annual") -> FinancialStatement:
    """Return one statement and frequency. Empty periods indicate unavailable data."""
    with company_request():
        return provider.statement(market, ticker, statement, frequency)


@router.get("/history")
def historical_prices(
    market: Market,
    ticker: Ticker,
    provider: Annotated[HistoryProvider, Depends(YahooHistoryProvider)],
    period: Period = "1mo",
) -> History:
    """Retrieve daily OHLCV in exchange-local trading dates and the quoted currency."""
    try:
        return provider.history(market, ticker, period)
    except InvalidTicker as exc:
        raise HTTPException(422, str(exc)) from exc
    except HistoryUnavailable as exc:
        raise HTTPException(404, str(exc)) from exc
    except ProviderError as exc:
        raise HTTPException(502, str(exc)) from exc
