"""Supported stock markets and the ticker format Yahoo Finance (yfinance) expects for each.

Verified against Yahoo Finance's "Exchanges and data providers" page: NSE uses the .NS suffix,
BSE uses .BO, and US listings (NASDAQ, NYSE) have no suffix.
"""
import re

MARKETS: dict[str, dict] = {
    "NSE": {
        "name": "National Stock Exchange of India", "country": "India", "currency": "INR",
        "suffix": ".NS", "example_ticker": "TCS", "data_delay": "real-time", "delayed": False,
    },
    "BSE": {
        "name": "BSE Ltd. (Bombay Stock Exchange)", "country": "India", "currency": "INR",
        "suffix": ".BO", "example_ticker": "RELIANCE", "data_delay": "about 15 minutes", "delayed": True,
    },
    "NASDAQ": {
        "name": "NASDAQ", "country": "United States", "currency": "USD",
        "suffix": "", "example_ticker": "AAPL", "data_delay": "real-time when available, otherwise delayed", "delayed": False,
    },
    "NYSE": {
        "name": "New York Stock Exchange", "country": "United States", "currency": "USD",
        "suffix": "", "example_ticker": "KO", "data_delay": "real-time when available, otherwise delayed", "delayed": False,
    },
}

_TICKER_RE = re.compile(r"^[A-Z0-9][A-Z0-9&\-]{0,19}$")  # e.g. TCS, M&M, BAJAJ-AUTO, BRK-B, 500325


def market_list() -> list[dict]:
    return [
        {"market": code, **info, "example_symbol": f"{info['example_ticker']}{info['suffix']}"}
        for code, info in MARKETS.items()
    ]


def normalize_ticker(ticker: str, market: str) -> str:
    """Upper-case, trim, and drop the market's own suffix if the user typed it (TCS.NS -> TCS)."""
    t = ticker.strip().upper()
    suffix = MARKETS.get(market, {}).get("suffix", "")
    if suffix and t.endswith(suffix):
        t = t[: -len(suffix)]
    return t


def is_valid_ticker_format(ticker: str) -> bool:
    return bool(_TICKER_RE.match(ticker))
