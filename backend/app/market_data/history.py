from datetime import date, datetime
from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, Field, model_validator

from app.db.models import Market


Period = Literal["5d", "1mo", "3mo", "6mo", "1y", "2y", "5y"]
Price = Annotated[float, Field(gt=0, allow_inf_nan=False)]


class DailyBar(BaseModel):
    date: date
    open: Price
    high: Price
    low: Price
    close: Price
    volume: int = Field(ge=0)

    @model_validator(mode="after")
    def validate_price_range(self):
        if not (self.low <= self.open <= self.high and self.low <= self.close <= self.high):
            raise ValueError("Open and close must be within the daily price range")
        return self


class History(BaseModel):
    market: Market
    symbol: str
    period: Period
    interval: Literal["1d"] = "1d"
    currency: str
    source: str
    source_url: str
    retrieved_at: datetime
    bars: list[DailyBar]


class HistoryProvider(Protocol):
    def history(self, market: Market, ticker: str, period: Period) -> History: ...


class InvalidTicker(ValueError):
    pass


class HistoryUnavailable(Exception):
    pass


class ProviderError(Exception):
    pass
