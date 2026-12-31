from pathlib import Path

path = Path("backend/app/api/v1/router.py")
source = path.read_text(encoding="utf-8")

old_import = "from ...providers.market_provider import normalize_ticker_for_exchange, search_instruments"
new_import = (
    "from ...providers.market_provider import (\n"
    "    fetch_financial_statements,\n"
    "    fetch_market_history,\n"
    "    normalize_ticker_for_exchange,\n"
    "    search_instruments,\n"
    ")"
)

if old_import not in source:
    raise SystemExit("STOP: Expected provider import line not found.")

anchor = '@router.post("/watchlist")'
if source.count(anchor) != 1:
    raise SystemExit("STOP: Expected exactly one watchlist POST endpoint.")

endpoints = '''

@router.get("/watchlist/{saved_stock_id}/market-history")
async def get_watchlist_market_history(
    saved_stock_id: str,
    request: Request,
    period: str = Query("1Y"),
    auth: tuple[User, str] = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user, _ = auth
    _enforce_rate_limit(request, max_hits=20)

    period = period.strip().upper()
    if period not in {"1M", "3M", "6M", "1Y", "5Y"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported period. Use 1M, 3M, 6M, 1Y or 5Y.",
        )

    row = db.execute(
        select(SavedStock, InstrumentRecord)
        .join(InstrumentRecord, SavedStock.instrument_id == InstrumentRecord.instrument_id)
        .where(
            SavedStock.saved_stock_id == saved_stock_id,
            SavedStock.user_id == user.user_id,
        )
    ).first()

    if row is None:
        raise HTTPException(status_code=404, detail="Watchlist item not found.")

    _, inst = row
    instrument = {
        "ticker": inst.ticker,
        "companyName": inst.canonical_name,
        "exchange": inst.exchange_code,
        "providerSymbol": inst.provider_symbol,
        "currency": inst.currency,
        "sector": inst.sector,
        "industry": inst.industry,
    }

    try:
        data = await fetch_market_history(instrument, period, "live")
        return {
            **data,
            "symbol": inst.provider_symbol,
            "period": period,
        }
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Market history could not be retrieved from the data provider.",
        ) from None


@router.get("/watchlist/{saved_stock_id}/financial-statements")
async def get_watchlist_financial_statements(
    saved_stock_id: str,
    request: Request,
    period: str = Query("annual"),
    auth: tuple[User, str] = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user, _ = auth
    _enforce_rate_limit(request, max_hits=20)

    period = period.strip().lower()
    if period not in {"annual", "quarterly"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported period. Use annual or quarterly.",
        )

    row = db.execute(
        select(SavedStock, InstrumentRecord)
        .join(InstrumentRecord, SavedStock.instrument_id == InstrumentRecord.instrument_id)
        .where(
            SavedStock.saved_stock_id == saved_stock_id,
            SavedStock.user_id == user.user_id,
        )
    ).first()

    if row is None:
        raise HTTPException(status_code=404, detail="Watchlist item not found.")

    _, inst = row
    instrument = {
        "ticker": inst.ticker,
        "companyName": inst.canonical_name,
        "exchange": inst.exchange_code,
        "providerSymbol": inst.provider_symbol,
        "currency": inst.currency,
        "sector": inst.sector,
        "industry": inst.industry,
    }

    try:
        return await fetch_financial_statements(instrument, period)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Financial statements could not be retrieved from the data provider.",
        ) from None

'''

source = source.replace(old_import, new_import, 1)
source = source.replace(anchor, endpoints + "\n" + anchor, 1)
path.write_text(source, encoding="utf-8")
print("Added market-history and financial-statements endpoints.")
