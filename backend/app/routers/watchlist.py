from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import SavedStock, User, UserPreference, Watchlist
from ..schemas import (
    SavedStockCreate,
    SavedStockMove,
    SavedStockOut,
    WatchlistCreate,
    WatchlistOut,
    WatchlistRename,
)
from ..services import market_data
from ..services.market_data import NoDataError, ProviderError

router = APIRouter(prefix="/watchlist", tags=["watchlist"])

MAX_LISTS = 10
MAX_STOCKS_PER_LIST = 50
DEFAULT_LIST_NAME = "My Watchlist"


def verify_ticker(ticker: str, preferred_market: str) -> None:
    markets = [preferred_market]
    if preferred_market not in ("NASDAQ", "NYSE"):
        markets.append("NASDAQ")
    for market in markets:
        try:
            market_data.fetch_history(ticker, market, "1M")
            return
        except NoDataError:
            continue
        except ProviderError:
            raise HTTPException(
                status_code=502,
                detail="Could not verify the ticker with Yahoo Finance right now. Please try again.",
            )
    raise HTTPException(
        status_code=404,
        detail=f"Ticker {ticker} was not found. Check the symbol, or change your market in Preferences.",
    )


def _first_list(db: Session, user_id: int) -> Watchlist:
    wl = (
        db.query(Watchlist)
        .filter(Watchlist.user_id == user_id)
        .order_by(Watchlist.watchlist_id.asc())
        .first()
    )
    if wl is not None:
        return wl
    wl = Watchlist(user_id=user_id, name=DEFAULT_LIST_NAME)
    db.add(wl)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return (
            db.query(Watchlist)
            .filter(Watchlist.user_id == user_id)
            .order_by(Watchlist.watchlist_id.asc())
            .first()
        )
    db.refresh(wl)
    return wl


def _own_list(db: Session, user_id: int, watchlist_id: int) -> Watchlist:
    wl = (
        db.query(Watchlist)
        .filter(Watchlist.watchlist_id == watchlist_id, Watchlist.user_id == user_id)
        .first()
    )
    if wl is None:
        raise HTTPException(status_code=404, detail="Watchlist not found")
    return wl


def _check_duplicate_list_name(
    db: Session, user_id: int, name: str, exclude_id: int | None = None
) -> None:
    q = db.query(Watchlist).filter(
        Watchlist.user_id == user_id,
        func.lower(Watchlist.name) == name.lower(),
    )
    if exclude_id is not None:
        q = q.filter(Watchlist.watchlist_id != exclude_id)
    if q.first() is not None:
        raise HTTPException(status_code=400, detail="A watchlist with that name already exists")


def _list_item_count(db: Session, watchlist_id: int) -> int:
    return (
        db.query(func.count(SavedStock.saved_stock_id))
        .filter(SavedStock.watchlist_id == watchlist_id)
        .scalar()
        or 0
    )


@router.get("/lists", response_model=list[WatchlistOut])
def list_watchlists(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _first_list(db, current_user.user_id)
    lists = (
        db.query(Watchlist)
        .filter(Watchlist.user_id == current_user.user_id)
        .order_by(Watchlist.watchlist_id.asc())
        .all()
    )
    counts = dict(
        db.query(SavedStock.watchlist_id, func.count(SavedStock.saved_stock_id))
        .filter(SavedStock.user_id == current_user.user_id)
        .group_by(SavedStock.watchlist_id)
        .all()
    )
    return [
        WatchlistOut(
            watchlist_id=wl.watchlist_id,
            name=wl.name,
            created_at=wl.created_at,
            item_count=counts.get(wl.watchlist_id, 0),
        )
        for wl in lists
    ]


@router.post("/lists", response_model=WatchlistOut, status_code=status.HTTP_201_CREATED)
def create_watchlist(
    data: WatchlistCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    count = (
        db.query(func.count(Watchlist.watchlist_id))
        .filter(Watchlist.user_id == current_user.user_id)
        .scalar()
        or 0
    )
    if count >= MAX_LISTS:
        raise HTTPException(
            status_code=400,
            detail=f"You can have at most {MAX_LISTS} watchlists.",
        )
    _check_duplicate_list_name(db, current_user.user_id, data.name)

    wl = Watchlist(user_id=current_user.user_id, name=data.name)
    db.add(wl)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="A watchlist with that name already exists")
    db.refresh(wl)
    return WatchlistOut(
        watchlist_id=wl.watchlist_id,
        name=wl.name,
        created_at=wl.created_at,
        item_count=0,
    )


@router.patch("/lists/{watchlist_id}", response_model=WatchlistOut)
def rename_watchlist(
    watchlist_id: int,
    data: WatchlistRename,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    wl = _own_list(db, current_user.user_id, watchlist_id)
    _check_duplicate_list_name(db, current_user.user_id, data.name, exclude_id=watchlist_id)
    wl.name = data.name
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="A watchlist with that name already exists")
    db.refresh(wl)
    return WatchlistOut(
        watchlist_id=wl.watchlist_id,
        name=wl.name,
        created_at=wl.created_at,
        item_count=_list_item_count(db, wl.watchlist_id),
    )


@router.delete("/lists/{watchlist_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_watchlist(
    watchlist_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    wl = _own_list(db, current_user.user_id, watchlist_id)
    total = (
        db.query(func.count(Watchlist.watchlist_id))
        .filter(Watchlist.user_id == current_user.user_id)
        .scalar()
        or 0
    )
    if total <= 1:
        raise HTTPException(status_code=400, detail="Cannot delete your only watchlist")

    db.query(SavedStock).filter(SavedStock.watchlist_id == wl.watchlist_id).delete()
    db.delete(wl)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("", response_model=list[SavedStockOut])
def list_saved(
    watchlist_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    wl = (
        _own_list(db, current_user.user_id, watchlist_id)
        if watchlist_id is not None
        else _first_list(db, current_user.user_id)
    )
    return (
        db.query(SavedStock)
        .filter(SavedStock.watchlist_id == wl.watchlist_id)
        .order_by(SavedStock.created_at.desc())
        .all()
    )


@router.post("", response_model=SavedStockOut, status_code=status.HTTP_201_CREATED)
def add_saved(
    data: SavedStockCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    wl = (
        _own_list(db, current_user.user_id, data.watchlist_id)
        if data.watchlist_id is not None
        else _first_list(db, current_user.user_id)
    )
    exists = (
        db.query(SavedStock)
        .filter(SavedStock.watchlist_id == wl.watchlist_id, SavedStock.ticker == data.ticker)
        .first()
    )
    if exists:
        raise HTTPException(status_code=400, detail=f'Already in your watchlist "{wl.name}"')

    if _list_item_count(db, wl.watchlist_id) >= MAX_STOCKS_PER_LIST:
        raise HTTPException(
            status_code=400,
            detail=f'Watchlist "{wl.name}" can have at most {MAX_STOCKS_PER_LIST} stocks.',
        )

    pref = db.get(UserPreference, current_user.user_id)
    verify_ticker(data.ticker, pref.market if pref else "NSE")

    item = SavedStock(
        user_id=current_user.user_id,
        watchlist_id=wl.watchlist_id,
        ticker=data.ticker,
    )
    db.add(item)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail=f'Already in your watchlist "{wl.name}"')
    db.refresh(item)
    return item


@router.patch("/{saved_stock_id}", response_model=SavedStockOut)
def move_saved(
    saved_stock_id: int,
    data: SavedStockMove,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    item = (
        db.query(SavedStock)
        .filter(
            SavedStock.saved_stock_id == saved_stock_id,
            SavedStock.user_id == current_user.user_id,
        )
        .first()
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Saved stock not found")

    target = _own_list(db, current_user.user_id, data.watchlist_id)
    if item.watchlist_id == target.watchlist_id:
        return item

    dup = (
        db.query(SavedStock)
        .filter(SavedStock.watchlist_id == target.watchlist_id, SavedStock.ticker == item.ticker)
        .first()
    )
    if dup:
        raise HTTPException(status_code=400, detail=f'Already in your watchlist "{target.name}"')

    if _list_item_count(db, target.watchlist_id) >= MAX_STOCKS_PER_LIST:
        raise HTTPException(
            status_code=400,
            detail=f'Watchlist "{target.name}" can have at most {MAX_STOCKS_PER_LIST} stocks.',
        )

    item.watchlist_id = target.watchlist_id
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail=f'Already in your watchlist "{target.name}"')
    db.refresh(item)
    return item


@router.delete("/{saved_stock_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_saved(
    saved_stock_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    item = (
        db.query(SavedStock)
        .filter(
            SavedStock.saved_stock_id == saved_stock_id,
            SavedStock.user_id == current_user.user_id,
        )
        .first()
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Saved stock not found")
    db.delete(item)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
