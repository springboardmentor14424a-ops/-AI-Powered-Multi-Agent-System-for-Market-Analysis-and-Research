from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.core.security import CurrentUser, Database
from app.db.models import Market, ResearchTask, SavedStock, SearchEntry
from app.market_data.history import Period

router = APIRouter(prefix="/workspace", tags=["Workspace"])
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=2147483647)]
RecordId = Annotated[int, Path(gt=0, le=2**63 - 1)]


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)
    preferred_market: Market | None = None
    preferred_period: Period | None = None


class Stock(BaseModel):
    model_config = ConfigDict(extra="forbid")
    market: Market
    ticker: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9][A-Za-z0-9.&-]*$")

    @model_validator(mode="after")
    def normalize(self):
        self.ticker = self.ticker.upper()
        for suffix, market in ((".NS", Market.NSE), (".BO", Market.BSE)):
            if self.ticker.endswith(suffix):
                if self.market != market:
                    raise ValueError("Ticker suffix conflicts with market")
                self.ticker = self.ticker.removesuffix(suffix)
                break
        return self


class NewTask(Stock):
    requested_period: Period | None = None


class SavedItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    saved_stock_id: int
    ticker: str
    market: Market
    created_at: datetime


class TaskItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    task_id: int
    ticker: str
    market: Market
    requested_period: str
    status: str
    created_at: datetime
    completed_at: datetime | None


class SearchItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    search_id: int
    query: str
    market: Market | None
    created_at: datetime


@router.get("/preferences")
def preferences(user: CurrentUser) -> Preferences:
    return Preferences.model_validate(user)


@router.patch("/preferences")
def update_preferences(body: Preferences, user: CurrentUser, db: Database) -> Preferences:
    for name, value in body.model_dump(exclude_unset=True).items():
        setattr(user, name, value)
    db.commit()
    return Preferences.model_validate(user)


@router.get("/search-history")
def searches(user: CurrentUser, db: Database, limit: Limit = 50, offset: Offset = 0) -> list[SearchItem]:
    return db.scalars(select(SearchEntry).where(SearchEntry.user_id == user.user_id)
                      .order_by(SearchEntry.search_id.desc()).offset(offset).limit(limit)).all()


@router.delete("/search-history/{search_id}", status_code=204)
def delete_search(search_id: RecordId, user: CurrentUser, db: Database) -> Response:
    result = db.execute(delete(SearchEntry).where(SearchEntry.user_id == user.user_id,
                                                  SearchEntry.search_id == search_id))
    if not result.rowcount:
        raise HTTPException(404, "Search entry unavailable")
    db.commit()
    return Response(status_code=204)


@router.delete("/search-history", status_code=204)
def clear_search_history(user: CurrentUser, db: Database) -> Response:
    db.execute(delete(SearchEntry).where(SearchEntry.user_id == user.user_id))
    db.commit()
    return Response(status_code=204)


@router.post("/tasks", status_code=201)
def new_task(body: NewTask, user: CurrentUser, db: Database) -> TaskItem:
    task = ResearchTask(user_id=user.user_id, ticker=body.ticker, market=body.market,
                        requested_period=body.requested_period or user.preferred_period or "1mo")
    db.add(task)
    db.commit()
    return TaskItem.model_validate(task)


@router.get("/tasks")
def tasks(user: CurrentUser, db: Database, limit: Limit = 50, offset: Offset = 0) -> list[TaskItem]:
    return db.scalars(select(ResearchTask).where(ResearchTask.user_id == user.user_id)
                      .order_by(ResearchTask.task_id.desc()).offset(offset).limit(limit)).all()


@router.get("/tasks/{task_id}")
def get_task(task_id: RecordId, user: CurrentUser, db: Database) -> TaskItem:
    task = db.scalar(select(ResearchTask).where(ResearchTask.task_id == task_id, ResearchTask.user_id == user.user_id))
    if task is None:
        raise HTTPException(404, "Task unavailable")
    return TaskItem.model_validate(task)


@router.post("/saved-stocks", status_code=201)
def save_stock(body: Stock, user: CurrentUser, db: Database) -> SavedItem:
    stock = SavedStock(user_id=user.user_id, market=body.market, ticker=body.ticker)
    db.add(stock)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Stock already saved") from None
    return SavedItem.model_validate(stock)


@router.get("/saved-stocks")
def saved_stocks(user: CurrentUser, db: Database, limit: Limit = 50, offset: Offset = 0) -> list[SavedItem]:
    return db.scalars(select(SavedStock).where(SavedStock.user_id == user.user_id)
                      .order_by(SavedStock.saved_stock_id.desc()).offset(offset).limit(limit)).all()


@router.delete("/saved-stocks/{stock_id}", status_code=204)
def remove_stock(stock_id: RecordId, user: CurrentUser, db: Database) -> Response:
    result = db.execute(delete(SavedStock).where(SavedStock.saved_stock_id == stock_id,
                                                 SavedStock.user_id == user.user_id))
    if not result.rowcount:
        raise HTTPException(404, "Saved stock unavailable")
    db.commit()
    return Response(status_code=204)
