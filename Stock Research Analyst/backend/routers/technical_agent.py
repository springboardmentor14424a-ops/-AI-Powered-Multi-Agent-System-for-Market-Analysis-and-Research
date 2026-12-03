from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from database.connection import get_db
from services.ohlcv_loader import fetch_and_preprocess_ohlcv
from services.technical_analysis import (
    PERIOD_BAR_COUNTS,
    VALID_INDICATORS,
    analyze_historical_trend,
    build_chart_series,
    build_indicator_summaries,
    compute_technical_indicators,
    evaluate_technical_conditions,
    list_archive_symbols,
    predict_future_stock_prices,
)

router = APIRouter(prefix="/api/agent/technical", tags=["technical-analysis-agent"])


def _int_param(val: Any, default: int) -> int:
    if isinstance(val, bool):
        return default
    if isinstance(val, int):
        return val
    return int(getattr(val, "default", default))


def _parse_selected_indicators(raw_indicators: str) -> List[str]:
    tokens = [t.strip().lower() for t in (raw_indicators or "").split(",") if t.strip()]
    selected = [t for t in tokens if t in VALID_INDICATORS]
    return list(dict.fromkeys(selected)) or list(VALID_INDICATORS)


@router.get("/dataset/tickers")
async def get_preprocessed_dataset_tickers() -> Dict[str, Any]:
    """List all 98 equities available in the preprocessed model archive dataset."""
    symbols = list_archive_symbols()
    return {
        "total": len(symbols),
        "dataset_source": "archive_data (98 NIFTY Equities)",
        "tickers": symbols,
    }


@router.get("/{ticker}")
async def analyze_technical_trends(
    ticker: str,
    market: Optional[str] = Query(None, description="Stock exchange: NSE, BSE, NASDAQ, NYSE"),
    period: str = Query("1y", description="Analysis window: 1mo, 3mo, 6mo, 1y, 2y, 5y, max"),
    source: str = Query("live", description="Data source mode: live (Yahoo Finance API), auto, or dataset"),
    indicators: str = Query(
        "sma,ema,rsi,macd,volatility",
        description="Comma-separated technical indicators: sma,ema,rsi,macd,volatility",
    ),
    sma_short: int = Query(20, ge=5, le=100),
    sma_long: int = Query(50, ge=10, le=200),
    sma_trend: int = Query(200, ge=50, le=300),
    ema_short: int = Query(12, ge=3, le=50),
    ema_medium: int = Query(20, ge=5, le=100),
    ema_long: int = Query(26, ge=10, le=150),
    ema_trend: int = Query(50, ge=15, le=250),
    rsi_period: int = Query(14, ge=5, le=50),
    vol_window: int = Query(20, ge=5, le=90),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """
    Module 4 — Technical Analysis Agent:
    Preprocesses historical OHLCV data, computes SMA/EMA/RSI/MACD/Volatility,
    evaluates predefined technical conditions, and forecasts future prices
    (1 Month for stable stocks, 1 Week for volatile stocks) using the trained ML ensemble.
    """
    raw_market = market if isinstance(market, str) else None
    raw_period = period if isinstance(period, str) else "1y"
    raw_source = source if isinstance(source, str) else "auto"
    raw_indicators = indicators if isinstance(indicators, str) else "sma,ema,rsi,macd,volatility"

    period_key = raw_period.strip().lower() if raw_period.strip().lower() in PERIOD_BAR_COUNTS else "1y"
    source_mode = raw_source.strip().lower()
    selected_indicators = _parse_selected_indicators(raw_indicators)

    params = {
        "sma_short": _int_param(sma_short, 20),
        "sma_long": _int_param(sma_long, 50),
        "sma_trend": _int_param(sma_trend, 200),
        "ema_short": _int_param(ema_short, 12),
        "ema_medium": _int_param(ema_medium, 20),
        "ema_long": _int_param(ema_long, 26),
        "ema_trend": _int_param(ema_trend, 50),
        "rsi_period": _int_param(rsi_period, 14),
        "vol_window": _int_param(vol_window, 20),
    }

    df_clean, prep_report, meta = await fetch_and_preprocess_ohlcv(
        ticker,
        requested_period=period_key,
        market=raw_market,
        source_mode=source_mode,
        db=db,
        enrich_company_name=True,
    )

    currency_symbol = meta["currency_symbol"]

    # Compute indicators on full lookback history, then slice requested display window
    df_ind = compute_technical_indicators(df_clean, **params)
    bar_limit = PERIOD_BAR_COUNTS.get(period_key)
    df_window = df_ind.tail(bar_limit).reset_index(drop=True) if bar_limit else df_ind.reset_index(drop=True)

    historical_trend = analyze_historical_trend(df_window)
    indicator_summaries = build_indicator_summaries(df_window, params)
    technical_conditions = evaluate_technical_conditions(
        trend=historical_trend,
        indicators=indicator_summaries,
        selected_indicators=selected_indicators,
        latest_close=float(df_window["Close"].iloc[-1]),
        currency_symbol=currency_symbol,
    )
    price_forecast = predict_future_stock_prices(df_clean, df_window)
    chart_data = build_chart_series(df_window)

    return {
        "ticker": meta["ticker"],
        "company_name": meta["company_name"],
        "market": meta["market"],
        "currency": meta["currency"],
        "currency_symbol": currency_symbol,
        "period": period_key,
        "data_source": meta["data_source"],
        "preprocessing_report": prep_report,
        "indicator_parameters": params,
        "historical_trend": historical_trend,
        "indicators": indicator_summaries,
        "technical_conditions": technical_conditions,
        "price_forecast": price_forecast,
        "chart_data": chart_data,
    }
