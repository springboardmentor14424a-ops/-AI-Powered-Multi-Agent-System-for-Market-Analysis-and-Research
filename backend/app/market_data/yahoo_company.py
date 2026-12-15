from datetime import UTC, datetime
from urllib.parse import quote, urlencode

import pandas as pd
import yfinance as yf
from yfinance.exceptions import YFException

from app.db.models import Market
from app.market_data.company import (
    CompanyProfile, FinancialStatement, Frequency, Listing, ReportingPeriod,
    SearchResults, StatementType,
)
from app.market_data.history import InvalidTicker, ProviderError
from app.market_data.yahoo import EXCHANGES, SUFFIX, yahoo_symbol

# Propagate transport errors so callers can distinguish outages from missing data.
yf.config.debug.hide_exceptions = False


class ListingUnavailable(Exception):
    pass


def quote_url(symbol: str, page: str) -> str:
    return f"https://finance.yahoo.com/quote/{quote(symbol, safe='')}/{page}/"


def listing_from_metadata(symbol, exchange, kind, name) -> Listing | None:
    if not isinstance(symbol, str) or not symbol or kind != "EQUITY":
        return None
    symbol = symbol.upper()
    for market, codes in EXCHANGES.items():
        if exchange in codes and yahoo_symbol_matches(market, symbol):
            return Listing(ticker=symbol.removesuffix(SUFFIX[market]), provider_symbol=symbol,
                           exchange=market, company_name=name)
    return None


def yahoo_symbol_matches(market: Market, symbol: str) -> bool:
    if market == Market.NASDAQ:
        return not symbol.endswith((".NS", ".BO"))
    return symbol.endswith(SUFFIX[market]) and len(symbol) > len(SUFFIX[market])


def search_listings(query: str, needle: str):
    search = yf.Search(query, max_results=50, news_count=0, lists_count=0,
                       recommended=0, include_cb=False, timeout=10)
    if not isinstance(search.response.get("quotes"), list):
        raise ProviderError("Invalid Yahoo Finance search response")
    for row in search.quotes:
        names = [row.get("longname"), row.get("shortname")]
        listing = listing_from_metadata(row.get("symbol"), row.get("exchange"),
                                        row.get("quoteType"), next(filter(None, names), None))
        if listing and listing.company_name:
            if any(needle in value.casefold() for value in [listing.provider_symbol, *names] if value):
                yield listing


class YahooCompanyProvider:
    def search(self, query: str, market: Market | None, limit: int) -> SearchResults:
        query = query.strip()
        if not query:
            raise InvalidTicker("Enter a company name or ticker")
        needle = query.casefold()
        found = {item.provider_symbol: item for item in search_listings(query, needle)}
        if market != Market.NASDAQ and not query.upper().endswith((".NS", ".BO")):
            probes = []
            for item in found.values():
                if item.exchange == Market.NASDAQ:
                    continue
                other = Market.BSE if item.exchange == Market.NSE else Market.NSE
                candidate = yahoo_symbol(other, item.ticker)
                if (market is None or market == other) and candidate not in found:
                    probes.append(candidate)
            # Broad Yahoo results often omit the second Indian listing.
            for candidate in probes[:3]:
                for item in search_listings(candidate, needle):
                    if item.provider_symbol == candidate:
                        found[candidate] = item
        matches = (item for item in found.values() if market is None or item.exchange == market)
        results = sorted(matches, key=lambda item: needle not in
                         (item.ticker.casefold(), item.provider_symbol.casefold()))
        return SearchResults(results=results[:limit], retrieved_at=datetime.now(UTC),
                             source_url="https://finance.yahoo.com/lookup/?" + urlencode({"s": query}))

    def _instrument(self, market: Market, ticker: str):
        symbol = yahoo_symbol(market, ticker)
        instrument = yf.Ticker(symbol)
        info = instrument.get_info() or {}
        listing = listing_from_metadata(info.get("symbol"), info.get("exchange"), info.get("quoteType"),
                                        info.get("longName") or info.get("shortName"))
        if not listing or listing.provider_symbol != symbol or listing.exchange != market:
            raise ListingUnavailable("No confirmed equity listing on the requested exchange")
        return instrument, listing, info

    def profile(self, market: Market, ticker: str) -> CompanyProfile:
        _, listing, info = self._instrument(market, ticker)
        return CompanyProfile(
            **listing.model_dump(), source_url=quote_url(listing.provider_symbol, "profile"),
            retrieved_at=datetime.now(UTC), currency=info.get("currency"),
            sector=info.get("sector"), industry=info.get("industry"),
            business_description=info.get("longBusinessSummary"), market_cap=info.get("marketCap"),
            website=info.get("website"), country=info.get("country"), city=info.get("city"),
            employees=info.get("fullTimeEmployees"),
        )

    def statement(self, market: Market, ticker: str, statement: StatementType,
                  frequency: Frequency) -> FinancialStatement:
        instrument, listing, info = self._instrument(market, ticker)
        methods = {"income": instrument.get_income_stmt, "balance-sheet": instrument.get_balance_sheet,
                   "cash-flow": instrument.get_cash_flow}
        try:
            frame = methods[statement](freq="yearly" if frequency == "annual" else "quarterly")
        except YFException as exc:
            if str(exc) != "Empty fundamentals-timeseries result":
                raise
            frame = pd.DataFrame()
        periods = []
        if not frame.empty:
            if (not isinstance(frame.columns, pd.DatetimeIndex) or frame.columns.hasnans
                    or frame.columns.normalize().has_duplicates or not frame.index.is_unique):
                raise ProviderError("Invalid financial statement periods or line items")
            for stamp, column in frame.sort_index(axis=1, ascending=False).items():
                values = {key: None if pd.isna(value) else value for key, value in column.items()}
                periods.append(ReportingPeriod(period_end=stamp.date(), values=values))
        page = "financials" if statement == "income" else statement
        return FinancialStatement(
            **listing.model_dump(), statement=statement, frequency=frequency, periods=periods,
            currency=info.get("financialCurrency"), source_url=quote_url(listing.provider_symbol, page),
            retrieved_at=datetime.now(UTC),
        )
