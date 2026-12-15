from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, FiniteFloat

from app.db.models import Market


StatementType = Literal["income", "balance-sheet", "cash-flow"]
Frequency = Literal["annual", "quarterly"]


class Listing(BaseModel):
    ticker: str
    provider_symbol: str
    exchange: Market
    company_name: str | None


class Attribution(BaseModel):
    source: Literal["Yahoo Finance"] = "Yahoo Finance"
    source_url: str
    retrieved_at: datetime


class SearchResults(Attribution):
    results: list[Listing]


class CompanyProfile(Listing, Attribution):
    currency: str | None
    sector: str | None
    industry: str | None
    business_description: str | None
    market_cap: int | None
    website: str | None
    country: str | None
    city: str | None
    employees: int | None


class ReportingPeriod(BaseModel):
    period_end: date
    values: dict[str, int | FiniteFloat | None]


class FinancialStatement(Listing, Attribution):
    statement: StatementType
    frequency: Frequency
    currency: str | None
    periods: list[ReportingPeriod]
