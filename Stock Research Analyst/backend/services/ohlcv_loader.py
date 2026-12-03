from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

import pandas as pd
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from routers.stocks import get_company_profile, get_stock_ohlcv
from services.technical_analysis import (
    load_preprocessed_archive_stock,
    preprocess_ohlcv_dataframe,
)


def resolve_fetch_period(requested_period: str) -> str:
    """Request deeper lookback on shorter windows so SMA-200/EMA-50/Vol-60D warm up cleanly."""
    if requested_period in ("1mo", "3mo", "6mo", "1y"):
        return "2y"
    if requested_period in ("2y", "5y", "max"):
        return requested_period
    return "2y"


async def fetch_and_preprocess_ohlcv(
    ticker: str,
    *,
    requested_period: str = "1y",
    market: Optional[str] = None,
    source_mode: str = "auto",
    db: Optional[AsyncSession] = None,
    enrich_company_name: bool = True,
) -> Tuple[pd.DataFrame, Dict[str, Any], Dict[str, Any]]:
    """
    Shared OHLCV loader + preprocessing pipeline used across Technical Agent
    and Multi-Watchlist comparison endpoints.
    Returns (clean_df, preprocessing_report, metadata_dict).
    """
    cleaned_ticker = ticker.strip().upper()
    inferred_inr = (
        cleaned_ticker.endswith(".NS")
        or cleaned_ticker.endswith(".BO")
        or (market or "").upper() in ("NSE", "BSE")
    )
    currency = "INR" if inferred_inr else "USD"
    resolved_market = (market or ("NSE" if inferred_inr else "NASDAQ")).upper()
    resolved_ticker = cleaned_ticker
    company_name = cleaned_ticker
    data_source_label = ""
    df_clean: Optional[pd.DataFrame] = None
    prep_report: Optional[Dict[str, Any]] = None

    if source_mode == "dataset":
        df_clean, prep_report, clean_sym = load_preprocessed_archive_stock(cleaned_ticker)
        if df_clean is None or df_clean.empty:
            raise HTTPException(
                status_code=404,
                detail=f"Ticker '{cleaned_ticker}' was not found in the preprocessed archive_data/ dataset.",
            )
        resolved_ticker = f"{clean_sym}.NS"
        company_name = clean_sym
        currency = "INR"
        resolved_market = "NSE"
        data_source_label = "Preprocessed Archive Dataset (NIFTY Historical OHLCV)"
    else:
        fetch_period = resolve_fetch_period(requested_period)
        try:
            ohlcv_res = await get_stock_ohlcv(
                cleaned_ticker,
                period=fetch_period,
                interval="1d",
                market=market,
                db=db,
            )
            bars = [b.model_dump() if hasattr(b, "model_dump") else dict(b) for b in ohlcv_res.data]
            if bars:
                df_clean, prep_report = preprocess_ohlcv_dataframe(pd.DataFrame(bars))
                resolved_ticker = ohlcv_res.ticker
                company_name = ohlcv_res.company_name or resolved_ticker
                currency = ohlcv_res.currency or currency
                resolved_market = ohlcv_res.market or resolved_market
                data_source_label = ohlcv_res.data_source or "Yahoo Finance (OHLCV Chart Engine)"
        except Exception:
            df_clean = None

        if (df_clean is None or df_clean.empty) and source_mode == "auto":
            df_clean, prep_report, clean_sym = load_preprocessed_archive_stock(cleaned_ticker)
            if df_clean is not None and not df_clean.empty:
                resolved_ticker = f"{clean_sym}.NS"
                company_name = clean_sym
                currency = "INR"
                resolved_market = "NSE"
                data_source_label = "Preprocessed Archive Dataset (Fallback)"

    if df_clean is None or df_clean.empty or len(df_clean) < 10:
        raise HTTPException(
            status_code=404,
            detail=f"Insufficient historical OHLCV data for '{ticker}'.",
        )

    if enrich_company_name and (company_name == resolved_ticker or company_name == cleaned_ticker):
        try:
            prof_res = await get_company_profile(resolved_ticker, market=resolved_market, db=db)
            if prof_res and getattr(prof_res, "company_name", None):
                company_name = prof_res.company_name
        except Exception:
            pass

    meta = {
        "ticker": resolved_ticker,
        "company_name": company_name,
        "market": resolved_market,
        "currency": currency,
        "currency_symbol": "₹" if currency == "INR" else "$",
        "data_source": data_source_label,
    }
    return df_clean, prep_report or {}, meta
