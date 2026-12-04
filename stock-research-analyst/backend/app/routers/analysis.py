from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from .. import analysis, market_data
from ..analysis_service import load_snapshot
from ..database import get_db
from ..deps import get_current_user
from ..models import User
from ..peer_groups import default_peers
from ..schemas import Market
from ..sources import SOURCE_NAME, date_to_datetime, record_fundamentals_sources, record_source_safe
from ..stock_service import resolve

router = APIRouter(prefix="/analysis", tags=["fundamental analysis"])

NOTE = "Calculated from annual statements and prices retrieved from Yahoo Finance. For education only, not investment advice."
MAX_PEERS = 5


def _resolve_or_404(ticker: str, market: str) -> dict:
    stock = resolve(ticker, market)
    if stock is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Unknown ticker for the selected market.")
    return stock


def _snapshot_or_http_error(symbol: str) -> dict:
    try:
        return load_snapshot(symbol)
    except market_data.NoDataError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Yahoo Finance has no company data for this stock.")
    except market_data.MarketDataError:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            detail="Could not fetch company data from Yahoo Finance right now. Please try again in a minute.",
        )


def _record(db: Session, user: User, stock: dict, market: str, snap: dict) -> list[dict]:
    """Record the sources behind a snapshot and describe them for the response."""
    infos = [
        {**i, "from_cache": not snap["fund_fresh"]}
        for i in record_fundamentals_sources(
            db, user_id=user.user_id, ticker=stock["ticker"], market=market,
            result=snap["fund"], retrieved_at=snap["fund_retrieved_at"],
        )
    ]
    if snap["price"] is not None:
        infos.append({
            **record_source_safe(
                db, user_id=user.user_id, ticker=stock["ticker"], market=market, data_type="price_history",
                retrieved_at=snap["price_retrieved_at"], publication_time=date_to_datetime(snap["price_date"]),
                record_count=snap["price_rows"], period="1M",
            ),
            "from_cache": not snap["price_fresh"],
        })
    return [
        {"section": i["data_type"], "name": SOURCE_NAME, "url": i["url"], "retrieved_at": i["retrieved_at"], "from_cache": i["from_cache"]}
        for i in infos
    ]


@router.get("/fundamental", response_model=dict[str, Any])
def fundamental_analysis(
    ticker: str = Query(min_length=1, max_length=20),
    market: Market = Query(),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Ratios (P/E, P/B, ROE), profitability range, debt and financial stability, historical
    performance and data-quality findings for one company."""
    stock = _resolve_or_404(ticker, market)
    snap = _snapshot_or_http_error(stock["provider_symbol"])
    result = analysis.analyze_company(snap["fund"], snap["price"])
    profile = snap["fund"].get("profile") or {}
    return {
        "ticker": stock["ticker"],
        "company_name": stock["name"],
        "market": market,
        "provider_symbol": stock["provider_symbol"],
        "currency": profile.get("financial_currency") or profile.get("currency"),
        "price": {"value": snap["price"], "date": snap["price_date"]} if snap["price"] is not None else None,
        **result,
        "sources": _record(db, user, stock, market, snap),
        "note": NOTE,
    }


@router.get("/peers", response_model=dict[str, Any])
def peer_comparison(
    ticker: str = Query(min_length=1, max_length=20),
    market: Market = Query(),
    peers: str | None = Query(default=None, max_length=200, description="Comma-separated tickers on the same market"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Compare a company with peers on the same market, only where comparable data exists."""
    stock = _resolve_or_404(ticker, market)
    snap = _snapshot_or_http_error(stock["provider_symbol"])
    target_metrics = analysis.company_metrics(snap["fund"], snap["price"])
    sources = _record(db, user, stock, market, snap)

    skipped: list[dict] = []
    selected: list[dict] = []
    group = None
    if peers:
        names = []
        for raw in peers.split(","):
            name = raw.strip()
            if name and name.upper() not in [n.upper() for n in names]:
                names.append(name)
        if len(names) > MAX_PEERS:
            skipped.append({"ticker": ", ".join(names[MAX_PEERS:]), "reason": f"Only the first {MAX_PEERS} peers are compared."})
            names = names[:MAX_PEERS]
    else:
        group, names = default_peers(stock["ticker"], market)

    for name in names:
        p = resolve(name, market)
        if p is None:
            skipped.append({"ticker": name.upper(), "reason": f"Not found on {market}. Peers must trade on the same market."})
        elif p["ticker"] != stock["ticker"] and p["ticker"] not in [s["ticker"] for s in selected]:
            selected.append(p)

    peer_entries = []
    for p in selected:
        entry = {"ticker": p["ticker"], "company_name": p["name"], "market": market,
                 "provider_symbol": p["provider_symbol"], "available": False, "reason": None, "metrics": None}
        try:
            psnap = load_snapshot(p["provider_symbol"])
            entry.update(available=True, metrics=analysis.company_metrics(psnap["fund"], psnap["price"]))
            _record(db, user, p, market, psnap)
        except market_data.NoDataError:
            entry["reason"] = "Yahoo Finance has no company data for this peer."
        except market_data.MarketDataError:
            entry["reason"] = "Could not retrieve this peer's data from Yahoo Finance."
        peer_entries.append(entry)

    comparison = analysis.compare_to_peers(target_metrics, [e["metrics"] for e in peer_entries if e["available"]])
    note = None
    if not peer_entries:
        note = (
            "No peers were selected. Enter peer tickers on the same market, for example "
            "INFY, WIPRO for an NSE IT company." if peers else
            "No default peer group exists for this company. Enter peer tickers on the same market to compare."
        )
    return {
        "ticker": stock["ticker"],
        "company_name": stock["name"],
        "market": market,
        "peer_group": group,
        "target": {"ticker": stock["ticker"], "company_name": stock["name"], "metrics": target_metrics},
        "peers": peer_entries,
        "skipped": skipped,
        "comparisons": comparison["comparisons"],
        "summary": comparison["summary"],
        "sources": sources,
        "note": note,
    }
