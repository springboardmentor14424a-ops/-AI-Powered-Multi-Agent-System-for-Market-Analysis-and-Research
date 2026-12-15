import logging
from datetime import UTC, datetime
from urllib.parse import quote

import pandas as pd
import yfinance as yf
from yfinance.exceptions import YFPricesMissingError

from app.db.models import Market
from app.market_data.history import (
    DailyBar, History, HistoryUnavailable, InvalidTicker, Period, ProviderError,
)

logger = logging.getLogger(__name__)
SUFFIX = {Market.NSE: ".NS", Market.BSE: ".BO", Market.NASDAQ: ""}
EXCHANGES = {Market.NSE: {"NSI"}, Market.BSE: {"BSE"}, Market.NASDAQ: {"NMS", "NGM", "NCM"}}
COLUMNS = ["Open", "High", "Low", "Close", "Volume"]


def yahoo_symbol(market: Market, ticker: str) -> str:
    symbol = ticker.upper()
    suffix = SUFFIX[market]
    if symbol.endswith((".NS", ".BO")):
        if not suffix or not symbol.endswith(suffix):
            raise InvalidTicker("Ticker suffix conflicts with the requested market")
        return symbol
    return symbol + suffix


def daily_bars(frame: pd.DataFrame) -> list[DailyBar]:
    if not isinstance(frame.index, pd.DatetimeIndex) or frame.index.hasnans:
        raise ProviderError("Provider returned invalid trading dates")
    if not set(COLUMNS).issubset(frame.columns) or not frame.columns.is_unique:
        raise ProviderError("Provider returned incomplete OHLCV columns")
    if frame.index.normalize().has_duplicates:
        raise ProviderError("Provider returned duplicate trading dates")
    bars = []
    try:
        for stamp, opening, high, low, close, volume in frame[COLUMNS].sort_index().itertuples(name=None):
            bars.append(DailyBar(date=stamp.date(), open=opening, high=high, low=low, close=close, volume=volume))
    except (TypeError, ValueError) as exc:
        raise ProviderError("Provider returned invalid OHLCV values") from exc
    return bars


class YahooHistoryProvider:
    def history(self, market: Market, ticker: str, period: Period) -> History:
        symbol = yahoo_symbol(market, ticker)
        try:
            instrument = yf.Ticker(symbol)
            frame = instrument.history(
                period=period, interval="1d", auto_adjust=False, actions=False,
                keepna=True, repair=False, timeout=10, raise_errors=True,
            )
            if frame.empty:
                raise HistoryUnavailable("No price history available for this request")
            meta = instrument.history_metadata or {}
        except YFPricesMissingError as exc:
            raise HistoryUnavailable("No price history available for this request") from exc
        except HistoryUnavailable:
            raise
        except Exception as exc:
            logger.warning("Yahoo Finance history request failed (%s)", type(exc).__name__)
            raise ProviderError("Yahoo Finance request failed") from exc

        if not all(meta.get(key) for key in ("exchangeName", "symbol", "currency")):
            raise ProviderError("Provider returned incomplete instrument metadata")
        if meta["symbol"].upper() != symbol or meta["exchangeName"] not in EXCHANGES[market]:
            raise HistoryUnavailable("Provider did not confirm this ticker on the requested exchange")
        return History(
            market=market, symbol=symbol, period=period, currency=meta["currency"],
            source="Yahoo Finance", source_url=f"https://finance.yahoo.com/quote/{quote(symbol, safe='')}/history/",
            retrieved_at=datetime.now(UTC), bars=daily_bars(frame),
        )
