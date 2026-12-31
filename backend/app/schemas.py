import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

Market = Literal["NSE", "BSE", "NASDAQ", "NYSE"]
Period = Literal["1M", "3M", "6M", "1Y", "5Y"]


class UserRegister(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    confirm_password: str

    @model_validator(mode="after")
    def passwords_match(self):
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match")
        return self


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    user_id: int
    full_name: str
    email: EmailStr
    created_at: datetime

    model_config = {"from_attributes": True}


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


def _clean_list_name(v: str) -> str:
    v = v.strip()
    if not v:
        raise ValueError("Watchlist name cannot be empty")
    if len(v) > 60:
        raise ValueError("Watchlist name must be 60 characters or fewer")
    return v


class WatchlistCreate(BaseModel):
    name: str

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        return _clean_list_name(v)


class WatchlistRename(BaseModel):
    name: str

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        return _clean_list_name(v)


class WatchlistOut(BaseModel):
    watchlist_id: int
    name: str
    created_at: datetime
    item_count: int = 0

    model_config = {"from_attributes": True}


class SavedStockCreate(BaseModel):
    ticker: str
    watchlist_id: int | None = None

    @field_validator("ticker")
    @classmethod
    def clean_ticker(cls, v: str) -> str:
        v = v.strip().upper()
        if not re.fullmatch(r"[A-Z0-9.\-&^]{1,20}", v):
            raise ValueError("Invalid ticker symbol")
        return v


class SavedStockMove(BaseModel):
    watchlist_id: int


class SavedStockOut(BaseModel):
    saved_stock_id: int
    watchlist_id: int
    ticker: str
    created_at: datetime

    model_config = {"from_attributes": True}


class PreferencesIn(BaseModel):
    market: Market
    default_period: Period


class PreferencesOut(BaseModel):
    market: Market
    default_period: Period

    model_config = {"from_attributes": True}

class ResearchCreate(BaseModel):
    ticker: str
    market: Market | None = None
    requested_period: Period | None = None
    simulate_mode: Literal["none", "transient_news_retry", "missing_news"] = "none"

    @field_validator("ticker")
    @classmethod
    def clean_ticker(cls, v: str) -> str:
        v = v.strip().upper()
        if not re.fullmatch(r"[A-Z0-9.\-&^]{1,20}", v):
            raise ValueError("Invalid ticker symbol")
        return v


class ResearchTaskOut(BaseModel):
    task_id: int
    ticker: str
    market: str
    requested_period: str
    status: str
    created_at: datetime
    completed_at: datetime | None = None

    model_config = {"from_attributes": True}  

class SearchResult(BaseModel):
    symbol: str
    name: str
    exchange: str | None = None


class PricePoint(BaseModel):
    date: str
    open: float
    high: float
    low: float
    close: float
    volume: int


class ValidationReport(BaseModel):
    rows_received: int
    rows_returned: int
    duplicates_removed: int
    missing_removed: int
    inconsistent_removed: int


class HistoryOut(BaseModel):
    ticker: str
    symbol: str
    market: str
    period: str
    source: str
    retrieved_at: datetime
    prices: list[PricePoint]
    validation: ValidationReport

class ProfileOut(BaseModel):
    ticker: str
    symbol: str
    market: str
    source: str
    retrieved_at: datetime
    profile: dict


class FinancialRow(BaseModel):
    item: str
    values: list[float | None]


class FinancialTable(BaseModel):
    periods: list[str]
    rows: list[FinancialRow]


class FinancialsOut(BaseModel):
    ticker: str
    symbol: str
    market: str
    source: str
    retrieved_at: datetime
    currency: str | None = None
    income_statement: FinancialTable
    balance_sheet: FinancialTable
    cash_flow: FinancialTable
    notes: list[str]


class SourceOut(BaseModel):
    source_id: int
    source_type: str
    title: str
    source_url: str | None = None
    retrieved_at: datetime
    content_hash: str

    model_config = {"from_attributes": True}


class AgentOutput(BaseModel):
    agent_name: Literal["fundamental", "technical", "news", "risk"]
    status: Literal["ok", "unavailable", "failed"]
    data: dict | None = None
    sources: list[dict] = []
    limitations: list[str] = []
    error_message: str | None = None
    attempts: int = 1
    duration_ms: int | None = None
    generated_at: datetime


class AgentResultOut(BaseModel):
    result_id: int
    agent_name: str
    status: str
    output_json: dict | None = None
    error_message: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ResearchTaskDetailOut(ResearchTaskOut):
    agent_results: list[AgentResultOut] = []
    sources: list[SourceOut] = []


class ResearchReportOut(BaseModel):
    report_id: int
    task_id: int
    ticker: str
    market: str
    requested_period: str
    status: str
    summary: str | None = None
    limitations: str | None = None
    report_content: str
    created_at: datetime
    agent_results: list[AgentResultOut] = []
    sources: list[SourceOut] = []