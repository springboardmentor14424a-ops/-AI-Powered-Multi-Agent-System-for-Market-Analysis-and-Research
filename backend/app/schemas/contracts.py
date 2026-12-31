from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

MarketCode = Literal["NSE", "BSE", "NASDAQ", "NYSE"]
AnalysisPeriod = Literal["1M", "3M", "6M", "1Y", "5Y"]
DataSourceMode = Literal["live", "demo", "csv_import"]
ThemeMode = Literal["light", "dark"]


class RegisterRequest(BaseModel):
    fullName: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    confirmPassword: str = Field(min_length=8, max_length=128)

    @field_validator("fullName")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Full name must contain at least 2 non-space characters.")
        return value

    @model_validator(mode="after")
    def validate_password_match(self) -> RegisterRequest:
        if self.password != self.confirmPassword:
            raise ValueError("Passwords do not match.")
        return self


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    uid: str
    fullName: str
    email: str
    preferredMarket: MarketCode
    defaultPeriod: AnalysisPeriod
    theme: ThemeMode
    createdAt: str | None = None
    updatedAt: str | None = None


class PreferencesUpdateRequest(BaseModel):
    fullName: str | None = Field(default=None, min_length=2, max_length=120)
    preferredMarket: MarketCode
    defaultPeriod: AnalysisPeriod
    theme: ThemeMode | None = None

    @field_validator("fullName")
    @classmethod
    def validate_full_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Full name must contain at least 2 non-space characters.")
        return value


class WatchlistAddRequest(BaseModel):
    ticker: str = Field(min_length=1, max_length=24)
    companyName: str = Field(min_length=1, max_length=160)
    exchange: MarketCode
    providerSymbol: str | None = Field(default=None, max_length=32)
    currency: str | None = Field(default=None, max_length=12)
    sector: str | None = Field(default=None, max_length=120)
    industry: str | None = Field(default=None, max_length=120)
    provider: str | None = Field(default="stockpilot-catalog", max_length=80)


class OhlcvBarIn(BaseModel):
    date: str = Field(min_length=4, max_length=32)
    open: float = Field(gt=0)
    high: float = Field(gt=0)
    low: float = Field(gt=0)
    close: float = Field(gt=0)
    adjClose: float | None = Field(default=None, gt=0)
    volume: float = Field(ge=0)


class SaveDatasetRequest(BaseModel):
    fileName: str = Field(min_length=1, max_length=180)
    ticker: str = Field(min_length=1, max_length=24)
    companyName: str = Field(min_length=1, max_length=160)
    exchange: MarketCode
    currency: str = Field(min_length=1, max_length=12)
    dateFrom: str = Field(min_length=4, max_length=32)
    dateTo: str = Field(min_length=4, max_length=32)
    validationSummary: dict[str, Any]
    rows: list[OhlcvBarIn] = Field(min_length=2, max_length=2500)


class CreateResearchTaskRequest(BaseModel):
    ticker: str = Field(min_length=1, max_length=24)
    companyName: str = Field(min_length=1, max_length=160)
    exchange: MarketCode
    providerSymbol: str | None = Field(default=None, max_length=32)
    currency: str | None = Field(default=None, max_length=12)
    sector: str | None = Field(default=None, max_length=120)
    industry: str | None = Field(default=None, max_length=120)
    period: AnalysisPeriod
    dataSourceMode: DataSourceMode = "live"
    idempotencyKey: str | None = Field(default=None, min_length=1, max_length=128)
    forceRefresh: bool = False
    customBars: list[OhlcvBarIn] | None = Field(default=None, max_length=2500)

    @model_validator(mode="after")
    def validate_csv_bars(self) -> CreateResearchTaskRequest:
        if self.dataSourceMode == "csv_import" and (not self.customBars or len(self.customBars) < 2):
            raise ValueError("CSV import mode requires at least 2 validated OHLCV bars.")
        return self
