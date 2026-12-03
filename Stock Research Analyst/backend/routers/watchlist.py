import math
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from auth.dependencies import get_current_user
from database.connection import engine, get_db
from models.user import SavedStock, User, Watchlist
from schemas.auth import (
    SavedStockCreate,
    SavedStockResponse,
    WatchlistCreate,
    WatchlistResponse,
    WatchlistUpdate,
)
from services.ohlcv_loader import fetch_and_preprocess_ohlcv
from services.technical_analysis import (
    DISCLAIMER_TEXT,
    compute_technical_indicators,
    predict_future_stock_prices,
)

router = APIRouter(prefix="/api/watchlist", tags=["watchlist"])

_schema_migrated = False

COMPARE_PERIOD_BARS: Dict[str, int] = {
    "1mo": 21,
    "3mo": 63,
    "6mo": 126,
    "1y": 252,
    "2y": 504,
}


async def ensure_watchlist_schema() -> None:
    """Idempotently migrate existing single-watchlist PostgreSQL schema to multi-watchlist."""
    global _schema_migrated
    if _schema_migrated:
        return
    ddl_statements = [
        """
        CREATE TABLE IF NOT EXISTS watchlists (
            id          SERIAL PRIMARY KEY,
            user_id     INT REFERENCES users(id) ON DELETE CASCADE,
            name        VARCHAR(120) NOT NULL,
            description VARCHAR(255),
            created_at  TIMESTAMPTZ DEFAULT NOW(),
            UNIQUE (user_id, name)
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_watchlists_user_id ON watchlists (user_id)",
        "ALTER TABLE saved_stocks ADD COLUMN IF NOT EXISTS watchlist_id INT REFERENCES watchlists(id) ON DELETE CASCADE",
        "CREATE INDEX IF NOT EXISTS idx_saved_stocks_watchlist_id ON saved_stocks (watchlist_id)",
        "ALTER TABLE saved_stocks DROP CONSTRAINT IF EXISTS uq_saved_stocks_user_ticker",
        "ALTER TABLE saved_stocks DROP CONSTRAINT IF EXISTS saved_stocks_user_id_ticker_key",
        """
        DO $$
        DECLARE
            c_name TEXT;
        BEGIN
            FOR c_name IN
                SELECT conname FROM pg_constraint
                WHERE conrelid = 'saved_stocks'::regclass
                  AND contype = 'u'
                  AND conname <> 'uq_saved_stocks_watchlist_ticker'
            LOOP
                EXECUTE format('ALTER TABLE saved_stocks DROP CONSTRAINT IF EXISTS %I', c_name);
            END LOOP;

            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'uq_saved_stocks_watchlist_ticker'
            ) THEN
                ALTER TABLE saved_stocks
                ADD CONSTRAINT uq_saved_stocks_watchlist_ticker UNIQUE (watchlist_id, ticker);
            END IF;
        END $$;
        """,
    ]
    async with engine.begin() as conn:
        for stmt in ddl_statements:
            await conn.execute(text(stmt))
    _schema_migrated = True


async def _ensure_user_watchlists(user_id: int, db: AsyncSession) -> List[Watchlist]:
    """Ensure user has at least one watchlist and migrate any legacy unlinked saved stocks."""
    await ensure_watchlist_schema()

    result = await db.execute(
        select(Watchlist)
        .where(Watchlist.user_id == user_id)
        .options(selectinload(Watchlist.stocks))
        .order_by(Watchlist.created_at.asc(), Watchlist.id.asc())
    )
    watchlists = list(result.scalars().all())

    orphan_res = await db.execute(
        select(SavedStock).where(
            SavedStock.user_id == user_id,
            SavedStock.watchlist_id.is_(None),
        )
    )
    orphans = list(orphan_res.scalars().all())

    if not watchlists:
        default_wl = Watchlist(
            user_id=user_id,
            name="Default Watchlist",
            description="Primary saved companies watchlist",
        )
        db.add(default_wl)
        await db.flush()
        for st in orphans:
            st.watchlist_id = default_wl.id
        await db.flush()
        result = await db.execute(
            select(Watchlist)
            .where(Watchlist.user_id == user_id)
            .options(selectinload(Watchlist.stocks))
            .order_by(Watchlist.created_at.asc(), Watchlist.id.asc())
        )
        watchlists = list(result.scalars().all())
    elif orphans:
        primary = watchlists[0]
        existing_tickers = {s.ticker for s in primary.stocks}
        for st in orphans:
            if st.ticker not in existing_tickers:
                st.watchlist_id = primary.id
                existing_tickers.add(st.ticker)
            else:
                await db.delete(st)
        await db.flush()
        result = await db.execute(
            select(Watchlist)
            .where(Watchlist.user_id == user_id)
            .options(selectinload(Watchlist.stocks))
            .order_by(Watchlist.created_at.asc(), Watchlist.id.asc())
        )
        watchlists = list(result.scalars().all())

    return watchlists


def _to_watchlist_response(wl: Watchlist) -> WatchlistResponse:
    sorted_stocks = sorted(wl.stocks, key=lambda s: s.added_at, reverse=True)
    return WatchlistResponse(
        id=wl.id,
        user_id=wl.user_id,
        name=wl.name,
        description=wl.description,
        created_at=wl.created_at,
        stocks=[SavedStockResponse.model_validate(s) for s in sorted_stocks],
    )


async def _get_owned_watchlist(watchlist_id: int, user_id: int, db: AsyncSession) -> Watchlist:
    await ensure_watchlist_schema()
    result = await db.execute(
        select(Watchlist)
        .where(Watchlist.id == watchlist_id)
        .options(selectinload(Watchlist.stocks))
    )
    wl = result.scalar_one_or_none()
    if wl is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Watchlist not found.")
    if wl.user_id != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this watchlist.")
    return wl


# ─── Multi-Watchlist CRUD Endpoints ──────────────────────────────────────────

@router.get("/lists", response_model=List[WatchlistResponse])
async def list_watchlists(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[WatchlistResponse]:
    """Return all watchlists owned by the current user, with nested saved stocks."""
    watchlists = await _ensure_user_watchlists(current_user.id, db)
    return [_to_watchlist_response(wl) for wl in watchlists]


@router.post("/lists", response_model=WatchlistResponse, status_code=status.HTTP_201_CREATED)
async def create_watchlist(
    payload: WatchlistCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WatchlistResponse:
    """Create a new named watchlist for the current user."""
    await ensure_watchlist_schema()
    dup = await db.execute(
        select(Watchlist).where(
            Watchlist.user_id == current_user.id,
            Watchlist.name == payload.name,
        )
    )
    if dup.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A watchlist named '{payload.name}' already exists.",
        )

    wl = Watchlist(
        user_id=current_user.id,
        name=payload.name,
        description=payload.description.strip() if payload.description else None,
    )
    db.add(wl)
    await db.flush()
    await db.refresh(wl)
    return WatchlistResponse(
        id=wl.id,
        user_id=wl.user_id,
        name=wl.name,
        description=wl.description,
        created_at=wl.created_at,
        stocks=[],
    )


@router.patch("/lists/{watchlist_id}", response_model=WatchlistResponse)
async def update_watchlist(
    watchlist_id: int,
    payload: WatchlistUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WatchlistResponse:
    """Rename or update description of a watchlist."""
    wl = await _get_owned_watchlist(watchlist_id, current_user.id, db)
    if payload.name and payload.name != wl.name:
        dup = await db.execute(
            select(Watchlist).where(
                Watchlist.user_id == current_user.id,
                Watchlist.name == payload.name,
                Watchlist.id != watchlist_id,
            )
        )
        if dup.scalar_one_or_none() is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"A watchlist named '{payload.name}' already exists.",
            )
        wl.name = payload.name
    if payload.description is not None:
        wl.description = payload.description.strip() or None
    await db.flush()
    await db.refresh(wl)
    return _to_watchlist_response(wl)


@router.delete("/lists/{watchlist_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_watchlist(
    watchlist_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a watchlist and all companies saved inside it."""
    wl = await _get_owned_watchlist(watchlist_id, current_user.id, db)
    await db.delete(wl)


# ─── Multi-Company Line Chart Comparison ─────────────────────────────────────

async def _build_comparison_payload(
    items: List[Dict[str, Optional[str]]],
    period: str,
    db: AsyncSession,
    watchlist_id: Optional[int] = None,
    watchlist_name: Optional[str] = None,
) -> Dict[str, Any]:
    period_key = period.strip().lower() if period.strip().lower() in COMPARE_PERIOD_BARS else "6mo"
    bar_limit = COMPARE_PERIOD_BARS[period_key]

    if not items:
        return {
            "watchlist_id": watchlist_id,
            "watchlist_name": watchlist_name,
            "period": period_key,
            "dates": [],
            "forecast_dates": [],
            "series": [],
            "errors": [],
            "warning": DISCLAIMER_TEXT,
        }

    raw_frames: List[Dict[str, Any]] = []
    errors: List[Dict[str, str]] = []

    for item in items:
        tkr = (item.get("ticker") or "").strip().upper()
        mkt = item.get("market")
        cname = item.get("company_name") or tkr
        if not tkr:
            continue
        try:
            df_clean, _, meta = await fetch_and_preprocess_ohlcv(
                tkr,
                requested_period=period_key,
                market=mkt,
                source_mode="live",
                db=db,
                enrich_company_name=False,
            )
            df_ind = compute_technical_indicators(df_clean)
            df_win = df_ind.tail(bar_limit).reset_index(drop=True)
            if len(df_win) < 2:
                errors.append({"ticker": tkr, "error": "Insufficient trading sessions."})
                continue
            forecast_info = predict_future_stock_prices(df_clean, df_win)
            raw_frames.append({
                "ticker": meta["ticker"],
                "saved_ticker": tkr,
                "company_name": cname if cname != tkr else meta["company_name"],
                "market": meta["market"],
                "currency": meta["currency"],
                "currency_symbol": meta["currency_symbol"],
                "df": df_win,
                "forecast": forecast_info,
            })
        except Exception as exc:
            errors.append({"ticker": tkr, "error": str(getattr(exc, "detail", exc))})

    if not raw_frames:
        return {
            "watchlist_id": watchlist_id,
            "watchlist_name": watchlist_name,
            "period": period_key,
            "dates": [],
            "forecast_dates": [],
            "series": [],
            "errors": errors,
            "warning": DISCLAIMER_TEXT,
        }

    # Build aligned date axis across all companies in the watchlist
    all_dates = sorted({d for rf in raw_frames for d in rf["df"]["DateStr"].tolist()})
    date_index = pd.Index(all_dates, name="DateStr")

    series_out: List[Dict[str, Any]] = []
    for rf in raw_frames:
        sub = rf["df"].set_index("DateStr")["Close"].reindex(date_index).ffill().bfill()
        closes = sub.astype(float)
        start_c = float(closes.iloc[0])
        end_c = float(closes.iloc[-1])
        ret_pct = round(((end_c - start_c) / start_c) * 100.0, 2) if start_c > 0 else 0.0

        log_ret = np.log(closes / closes.shift(1)).dropna()
        ann_vol = round(float(log_ret.std() * math.sqrt(252) * 100.0), 2) if len(log_ret) >= 5 else 0.0
        roll_max = closes.cummax()
        max_dd = round(float(((closes - roll_max) / roll_max * 100.0).min()), 2)

        fc = rf.get("forecast") or {}
        st = fc.get("stability") or {}
        is_stable = bool(st.get("is_stable", ann_vol <= 28.0))
        recommended_horizon = f"{fc.get('horizon_short', '1 Month' if is_stable else '1 Week')} ({fc.get('horizon_days', 21 if is_stable else 5)}D)"

        points = []
        for dt_str, close_val in closes.items():
            c_float = round(float(close_val), 2)
            norm = round((float(close_val) / start_c) * 100.0, 2) if start_c > 0 else 100.0
            pct_chg = round(norm - 100.0, 2)
            points.append({
                "date": str(dt_str),
                "close": c_float,
                "normalized": norm,
                "pct_change": pct_chg,
            })

        forecast_points = []
        for fp in (fc.get("points") or []):
            pred_c = float(fp["predicted_close"])
            fc_norm = round((pred_c / start_c) * 100.0, 2) if start_c > 0 else 100.0
            fc_pct_from_start = round(fc_norm - 100.0, 2)
            forecast_points.append({
                "step": fp["step"],
                "date": fp["date"],
                "close": round(pred_c, 2),
                "normalized": fc_norm,
                "pct_change": fc_pct_from_start,
                "forecast_move_pct": fp["expected_change_pct"],
            })

        series_out.append({
            "ticker": rf["saved_ticker"],
            "resolved_ticker": rf["ticker"],
            "company_name": rf["company_name"],
            "market": rf["market"],
            "currency": rf["currency"],
            "currency_symbol": rf["currency_symbol"],
            "start_close": round(start_c, 2),
            "latest_close": round(end_c, 2),
            "period_return_pct": ret_pct,
            "annualized_vol_pct": st.get("vol_20d_ann_pct", ann_vol),
            "max_drawdown_pct": max_dd,
            "stability_status": "Stable" if is_stable else "Volatile",
            "recommended_horizon": recommended_horizon,
            "forecast_target_close": fc.get("predicted_target_close"),
            "forecast_change_pct": fc.get("predicted_change_pct"),
            "forecast_target_date": fc.get("target_date"),
            "points": points,
            "forecast_points": forecast_points,
        })

    all_forecast_dates = sorted({fp["date"] for s in series_out for fp in s.get("forecast_points", [])})

    return {
        "watchlist_id": watchlist_id,
        "watchlist_name": watchlist_name,
        "period": period_key,
        "dates": all_dates,
        "forecast_dates": all_forecast_dates,
        "series": series_out,
        "errors": errors,
        "warning": DISCLAIMER_TEXT,
    }


@router.get("/lists/{watchlist_id}/compare")
async def compare_watchlist_companies(
    watchlist_id: int,
    period: str = Query("6mo", description="Comparison window: 1mo, 3mo, 6mo, 1y, 2y"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Compare historical performance of all companies in a specific watchlist as aligned line chart series."""
    wl = await _get_owned_watchlist(watchlist_id, current_user.id, db)
    items = [
        {"ticker": s.ticker, "company_name": s.company_name, "market": s.market}
        for s in sorted(wl.stocks, key=lambda x: x.added_at)
    ]
    return await _build_comparison_payload(
        items,
        period=period,
        db=db,
        watchlist_id=wl.id,
        watchlist_name=wl.name,
    )


@router.get("/compare")
async def compare_tickers_directly(
    tickers: str = Query(..., description="Comma-separated tickers, e.g. AAPL,MSFT,RELIANCE.NS"),
    period: str = Query("6mo", description="Comparison window: 1mo, 3mo, 6mo, 1y, 2y"),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Compare an arbitrary list of tickers as aligned multi-company line chart series."""
    items = [{"ticker": t.strip().upper()} for t in tickers.split(",") if t.strip()]
    return await _build_comparison_payload(items, period=period, db=db)


# ─── Backwards-Compatible Flat Saved-Stock Endpoints ─────────────────────────

@router.get("", response_model=List[SavedStockResponse])
@router.get("/", response_model=List[SavedStockResponse], include_in_schema=False)
async def list_watchlist(
    watchlist_id: Optional[int] = Query(None, description="Optional watchlist ID filter"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[SavedStockResponse]:
    """Return saved stocks for the current user (optionally filtered by watchlist_id)."""
    await _ensure_user_watchlists(current_user.id, db)
    stmt = select(SavedStock).where(SavedStock.user_id == current_user.id)
    if watchlist_id is not None:
        stmt = stmt.where(SavedStock.watchlist_id == watchlist_id)
    result = await db.execute(stmt.order_by(SavedStock.added_at.desc()))
    stocks = result.scalars().all()
    return [SavedStockResponse.model_validate(s) for s in stocks]


@router.post("", response_model=SavedStockResponse, status_code=status.HTTP_201_CREATED)
@router.post("/", response_model=SavedStockResponse, status_code=status.HTTP_201_CREATED, include_in_schema=False)
async def add_to_watchlist(
    payload: SavedStockCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SavedStockResponse:
    """Add a stock to the specified watchlist (or the user's primary watchlist)."""
    watchlists = await _ensure_user_watchlists(current_user.id, db)

    if payload.watchlist_id is not None:
        target_wl = await _get_owned_watchlist(payload.watchlist_id, current_user.id, db)
    else:
        target_wl = watchlists[0]

    clean_ticker = payload.ticker.strip().upper()
    dup = await db.execute(
        select(SavedStock).where(
            SavedStock.watchlist_id == target_wl.id,
            SavedStock.ticker == clean_ticker,
        )
    )
    if dup.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"{clean_ticker} is already in '{target_wl.name}'.",
        )

    saved_stock = SavedStock(
        user_id=current_user.id,
        watchlist_id=target_wl.id,
        ticker=clean_ticker,
        company_name=payload.company_name,
        market=payload.market,
    )
    db.add(saved_stock)
    await db.flush()
    await db.refresh(saved_stock)
    return SavedStockResponse.model_validate(saved_stock)


@router.delete("/{saved_stock_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_from_watchlist(
    saved_stock_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Remove a saved stock from its watchlist."""
    await ensure_watchlist_schema()
    result = await db.execute(select(SavedStock).where(SavedStock.id == saved_stock_id))
    saved_stock: Optional[SavedStock] = result.scalar_one_or_none()

    if saved_stock is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saved stock not found.")
    if saved_stock.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to remove this stock.",
        )

    await db.delete(saved_stock)
