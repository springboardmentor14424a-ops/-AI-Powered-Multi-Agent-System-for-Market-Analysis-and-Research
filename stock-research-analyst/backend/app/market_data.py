"""Historical price (OHLCV) retrieval from Yahoo Finance via yfinance.

OHLCV = Open, High, Low, Close, Volume (one row per trading day).
Prices are split/dividend-adjusted (yfinance's default `auto_adjust=True`).
"""
import logging
import math
import time
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

# Our period codes -> yfinance period strings
PERIOD_MAP = {"1M": "1mo", "3M": "3mo", "6M": "6mo", "1Y": "1y", "5Y": "5y"}

_CACHE: dict[tuple, tuple[float, list[dict]]] = {}
_CACHE_TTL_SECONDS = 600
_CACHE_MAX_ENTRIES = 200


class MarketDataError(Exception):
    """Yahoo Finance could not be reached or returned an error."""


class NoDataError(MarketDataError):
    """Yahoo answered, but there are no prices for this symbol/period."""


def clear_cache() -> None:
    _CACHE.clear()


def _download(symbol: str, period: str):
    """Call Yahoo. Isolated in one function so tests can replace it."""
    import yfinance as yf  # lazy import so the app still starts without yfinance

    return yf.Ticker(symbol).history(period=PERIOD_MAP[period], interval="1d", auto_adjust=True)


def dataframe_to_rows(df) -> list[dict]:
    """Convert a yfinance history DataFrame into a list of OHLCV dicts, oldest first."""
    rows: list[dict] = []
    if df is None or getattr(df, "empty", True):
        return rows
    for ts, r in df.iterrows():
        try:
            o, h, l, c = (float(r[k]) for k in ("Open", "High", "Low", "Close"))
        except (KeyError, TypeError, ValueError):
            continue
        if any(math.isnan(x) for x in (o, h, l, c)):
            continue  # skip incomplete rows
        try:
            v = float(r["Volume"])
            volume = 0 if math.isnan(v) else int(v)
        except (KeyError, TypeError, ValueError):
            volume = 0
        date = ts.strftime("%Y-%m-%d") if hasattr(ts, "strftime") else str(ts)[:10]
        rows.append(
            {
                "date": date,
                "open": round(o, 4),
                "high": round(h, 4),
                "low": round(l, 4),
                "close": round(c, 4),
                "volume": volume,
            }
        )
    return rows


def get_history_with_meta(symbol: str, period: str) -> tuple[list[dict], datetime, bool]:
    """Returns (OHLCV rows, retrieved_at, fresh).

    `retrieved_at` is when the data was actually fetched from Yahoo (UTC) - for a cached result
    that is the original fetch time. `fresh` is False when served from the cache.
    """
    if period not in PERIOD_MAP:
        raise ValueError(f"Unsupported period: {period}")

    key = (symbol.upper(), period)
    now = time.time()
    hit = _CACHE.get(key)
    if hit and now - hit[0] < _CACHE_TTL_SECONDS:
        return hit[1], datetime.fromtimestamp(hit[0], timezone.utc), False

    try:
        df = _download(symbol, period)
    except Exception as exc:  # ImportError, network, rate limiting, ...
        logger.warning("Yahoo history failed for %s (%s)", symbol, exc)
        raise MarketDataError(str(exc)) from exc

    rows = dataframe_to_rows(df)
    if not rows:
        raise NoDataError(f"No price data for {symbol}")

    if len(_CACHE) >= _CACHE_MAX_ENTRIES:
        _CACHE.clear()
    _CACHE[key] = (now, rows)
    return rows, datetime.fromtimestamp(now, timezone.utc), True


def get_history(symbol: str, period: str) -> list[dict]:
    """OHLCV rows only (see get_history_with_meta for the retrieval timestamp)."""
    return get_history_with_meta(symbol, period)[0]
