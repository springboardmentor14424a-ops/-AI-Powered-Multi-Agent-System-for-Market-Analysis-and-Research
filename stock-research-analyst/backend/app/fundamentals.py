"""Company profile and financial statements from Yahoo Finance via yfinance.

Yahoo does not have every field for every company (small caps often lack years of history),
so each section is fetched and converted independently: whatever is available is returned and
the rest is listed in `unavailable` with a reason instead of failing the whole request.
"""
import logging
import math
import time
from datetime import datetime, timezone

from .market_data import MarketDataError, NoDataError

logger = logging.getLogger(__name__)

# output key -> candidate Yahoo `info` keys (first one present wins)
PROFILE_FIELDS = [
    ("name", ("longName", "shortName")),
    ("sector", ("sector",)),
    ("industry", ("industry",)),
    ("country", ("country",)),
    ("website", ("website",)),
    ("employees", ("fullTimeEmployees",)),
    ("business_summary", ("longBusinessSummary",)),
    ("exchange", ("fullExchangeName", "exchange")),
    ("currency", ("currency",)),
    ("financial_currency", ("financialCurrency",)),
    ("market_cap", ("marketCap",)),
    ("pe_ratio", ("trailingPE",)),
    ("forward_pe", ("forwardPE",)),
    ("eps", ("trailingEps",)),
    ("price_to_book", ("priceToBook",)),
    ("dividend_yield", ("dividendYield",)),
    ("beta", ("beta",)),
    ("fifty_two_week_high", ("fiftyTwoWeekHigh",)),
    ("fifty_two_week_low", ("fiftyTwoWeekLow",)),
]

SECTIONS = ("income_statement", "balance_sheet", "cash_flow")
SECTION_LABELS = {
    "company_profile": "Company profile",
    "income_statement": "Income statement",
    "balance_sheet": "Balance sheet",
    "cash_flow": "Cash flow statement",
}

_CACHE: dict[tuple, tuple[float, dict]] = {}
_CACHE_TTL_SECONDS = 1800
_CACHE_MAX_ENTRIES = 100


def clear_cache() -> None:
    _CACHE.clear()


def _fetch_raw(symbol: str, frequency: str) -> dict:
    """Call Yahoo once per section. Isolated so tests can replace it.

    Returns {"data": {section: object or None}, "errors": {section: message}}.
    """
    import yfinance as yf  # lazy import so the app still starts without yfinance

    t = yf.Ticker(symbol)
    q = frequency == "quarterly"
    getters = {
        "info": lambda: t.info,
        "income_statement": lambda: t.quarterly_income_stmt if q else t.income_stmt,
        "balance_sheet": lambda: t.quarterly_balance_sheet if q else t.balance_sheet,
        "cash_flow": lambda: t.quarterly_cashflow if q else t.cashflow,
    }
    data, errors = {}, {}
    for key, getter in getters.items():
        try:
            data[key] = getter()
        except Exception as exc:  # one failing section must not hide the others
            data[key] = None
            errors[key] = str(exc)[:200]
    return {"data": data, "errors": errors}


def _num(v):
    """Python float, or None for missing/NaN/inf/non-numeric."""
    if v is None:
        return None
    if hasattr(v, "item"):  # numpy scalar
        v = v.item()
    if isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else f


def _clean(v):
    """JSON-safe profile value: str (trimmed), int/float, or None."""
    if v is None:
        return None
    if hasattr(v, "item"):
        v = v.item()
    if isinstance(v, str):
        v = v.strip()
        return v[:2000] if v else None
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    n = _num(v)
    return n


def build_profile(info) -> dict | None:
    """Company profile dict, or None when Yahoo returned nothing useful."""
    if not isinstance(info, dict) or not info:
        return None
    profile = {}
    for out_key, candidates in PROFILE_FIELDS:
        value = None
        for k in candidates:
            value = _clean(info.get(k))
            if value is not None:
                break
        profile[out_key] = value
    if all(profile[k] is None for k in ("name", "sector", "industry", "market_cap")):
        return None
    return profile


def statement_from_df(df) -> dict | None:
    """Statement as {"periods": [...latest first], "rows": [{"item", "values"}]}, or None if empty."""
    if df is None or getattr(df, "empty", True):
        return None
    periods = [c.strftime("%Y-%m-%d") if hasattr(c, "strftime") else str(c)[:10] for c in df.columns]
    rows = []
    for item, series in df.iterrows():
        values = [_num(v) for v in series.tolist()]
        if all(v is None for v in values):
            continue  # skip line items with no data at all
        rows.append({"item": str(item), "values": values})
    if not rows:
        return None
    return {"periods": periods, "rows": rows}


def get_fundamentals(symbol: str, frequency: str = "annual") -> tuple[dict, datetime, bool]:
    """Returns (result, retrieved_at, fresh) where result is:

    {"profile": dict|None,
     "statements": {"income_statement": ..|None, "balance_sheet": ..|None, "cash_flow": ..|None},
     "unavailable": [{"section", "reason"}]}
    Raises NoDataError if Yahoo has nothing at all, MarketDataError if Yahoo could not be reached.
    """
    if frequency not in ("annual", "quarterly"):
        raise ValueError(f"Unsupported frequency: {frequency}")

    key = (symbol.upper(), frequency)
    now = time.time()
    hit = _CACHE.get(key)
    if hit and now - hit[0] < _CACHE_TTL_SECONDS:
        return hit[1], datetime.fromtimestamp(hit[0], timezone.utc), False

    try:
        raw = _fetch_raw(symbol, frequency)
    except Exception as exc:  # ImportError, network, ...
        logger.warning("Yahoo fundamentals failed for %s (%s)", symbol, exc)
        raise MarketDataError(str(exc)) from exc

    data, errors = raw.get("data", {}), raw.get("errors", {})
    profile = build_profile(data.get("info"))
    statements = {s: statement_from_df(data.get(s)) for s in SECTIONS}

    unavailable = []
    sections = {"company_profile": profile, **statements}
    err_keys = {"company_profile": "info", **{s: s for s in SECTIONS}}
    for section, value in sections.items():
        if value is None:
            err = errors.get(err_keys[section])
            reason = (
                f"Yahoo Finance returned an error: {err}" if err
                else "Yahoo Finance has no data for this stock."
            )
            unavailable.append({"section": section, "reason": reason})

    if len(unavailable) == len(sections):
        if len(errors) >= len(sections):  # every call errored -> provider problem, not "no data"
            raise MarketDataError("; ".join(errors.values()) or "Yahoo Finance request failed")
        raise NoDataError(f"No company data for {symbol}")

    result = {"profile": profile, "statements": statements, "unavailable": unavailable}
    if len(_CACHE) >= _CACHE_MAX_ENTRIES:
        _CACHE.clear()
    _CACHE[key] = (now, result)
    return result, datetime.fromtimestamp(now, timezone.utc), True
