from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import html
import re
import unicodedata
from typing import Any
from urllib.parse import quote, urlparse
import xml.etree.ElementTree as ET

import httpx

from ..analytics.financial_math import validate_and_normalize_ohlcv

CANONICAL_INSTRUMENTS: list[dict[str, Any]] = [
    {"ticker": "RELIANCE", "companyName": "Reliance Industries Limited", "exchange": "NSE", "providerSymbol": "RELIANCE.NS", "currency": "INR", "sector": "Energy", "industry": "Oil & Gas Integrated", "provider": "stockpilot-catalog"},
    {"ticker": "TCS", "companyName": "Tata Consultancy Services Limited", "exchange": "NSE", "providerSymbol": "TCS.NS", "currency": "INR", "sector": "Technology", "industry": "IT Services", "provider": "stockpilot-catalog"},
    {"ticker": "INFY", "companyName": "Infosys Limited", "exchange": "NSE", "providerSymbol": "INFY.NS", "currency": "INR", "sector": "Technology", "industry": "IT Services", "provider": "stockpilot-catalog"},
    {"ticker": "HDFCBANK", "companyName": "HDFC Bank Limited", "exchange": "NSE", "providerSymbol": "HDFCBANK.NS", "currency": "INR", "sector": "Financial Services", "industry": "Banks - Regional", "provider": "stockpilot-catalog"},
    {"ticker": "ICICIBANK", "companyName": "ICICI Bank Limited", "exchange": "NSE", "providerSymbol": "ICICIBANK.NS", "currency": "INR", "sector": "Financial Services", "industry": "Banks - Regional", "provider": "stockpilot-catalog"},
    {"ticker": "RELIANCE", "companyName": "Reliance Industries Limited", "exchange": "BSE", "providerSymbol": "RELIANCE.BO", "currency": "INR", "sector": "Energy", "industry": "Oil & Gas Integrated", "provider": "stockpilot-catalog"},
    {"ticker": "TCS", "companyName": "Tata Consultancy Services Limited", "exchange": "BSE", "providerSymbol": "TCS.BO", "currency": "INR", "sector": "Technology", "industry": "IT Services", "provider": "stockpilot-catalog"},
    {"ticker": "AAPL", "companyName": "Apple Inc.", "exchange": "NASDAQ", "providerSymbol": "AAPL", "currency": "USD", "sector": "Technology", "industry": "Consumer Electronics", "provider": "stockpilot-catalog"},
    {"ticker": "MSFT", "companyName": "Microsoft Corporation", "exchange": "NASDAQ", "providerSymbol": "MSFT", "currency": "USD", "sector": "Technology", "industry": "Software - Infrastructure", "provider": "stockpilot-catalog"},
    {"ticker": "NVDA", "companyName": "NVIDIA Corporation", "exchange": "NASDAQ", "providerSymbol": "NVDA", "currency": "USD", "sector": "Technology", "industry": "Semiconductors", "provider": "stockpilot-catalog"},
    {"ticker": "JPM", "companyName": "JPMorgan Chase & Co.", "exchange": "NYSE", "providerSymbol": "JPM", "currency": "USD", "sector": "Financial Services", "industry": "Banks - Diversified", "provider": "stockpilot-catalog"},
    {"ticker": "V", "companyName": "Visa Inc.", "exchange": "NYSE", "providerSymbol": "V", "currency": "USD", "sector": "Financial Services", "industry": "Credit Services", "provider": "stockpilot-catalog"},
]

PERIOD_MAPPING = {
    "1M": ("1mo", 22),
    "3M": ("3mo", 65),
    "6M": ("6mo", 130),
    "1Y": ("1y", 252),
    "5Y": ("5y", 1260),
}

YAHOO_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"


def normalize_ticker_for_exchange(raw_ticker: str, exchange: str) -> dict[str, str]:
    clean = re.sub(r"\.(NS|BO)$", "", raw_ticker.strip().upper())
    if exchange == "NSE":
        return {"localTicker": clean, "providerSymbol": f"{clean}.NS", "currency": "INR"}
    if exchange == "BSE":
        return {"localTicker": clean, "providerSymbol": f"{clean}.BO", "currency": "INR"}
    return {"localTicker": clean, "providerSymbol": clean, "currency": "USD"}


def _map_yahoo_exchange(yahoo_exch: str | None, symbol: str) -> str | None:
    code = (yahoo_exch or "").upper()
    if code in {"NSI", "NSE"} or symbol.endswith(".NS"):
        return "NSE"
    if code in {"BSE", "BOM"} or symbol.endswith(".BO"):
        return "BSE"
    if code in {"NMS", "NGM", "NCM", "NASDAQ"}:
        return "NASDAQ"
    if code in {"NYQ", "NYSE", "ASE"}:
        return "NYSE"
    return None


async def search_instruments(query: str, market_filter: str = "ALL") -> dict[str, Any]:
    q = query.strip().lower()
    local_matches = [
        inst
        for inst in CANONICAL_INSTRUMENTS
        if (market_filter == "ALL" or inst["exchange"] == market_filter)
        and (
            not q
            or q in inst["ticker"].lower()
            or q in inst["companyName"].lower()
            or q in inst["providerSymbol"].lower()
        )
    ]
    if not q:
        return {"results": local_matches[:20], "provider": "stockpilot-catalog"}

    try:
        url = f"https://query1.finance.yahoo.com/v1/finance/search?q={quote(query.strip())}&quotesCount=12&newsCount=0"
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(url, headers={"User-Agent": YAHOO_UA, "Accept": "application/json"})
        if resp.status_code == 200:
            data = resp.json()
            merged: dict[str, dict[str, Any]] = {
                f"{item['exchange']}:{item['ticker']}": item for item in local_matches
            }
            for quote_row in data.get("quotes") or []:
                symbol = quote_row.get("symbol")
                if not symbol or quote_row.get("quoteType") != "EQUITY":
                    continue
                exch = _map_yahoo_exchange(quote_row.get("exchange"), symbol)
                if not exch or (market_filter != "ALL" and exch != market_filter):
                    continue
                local_ticker = re.sub(r"\.(NS|BO)$", "", symbol.upper())
                key = f"{exch}:{local_ticker}"
                if key not in merged:
                    merged[key] = {
                        "ticker": local_ticker,
                        "companyName": quote_row.get("longname") or quote_row.get("shortname") or local_ticker,
                        "exchange": exch,
                        "providerSymbol": symbol.upper(),
                        "currency": "INR" if exch in {"NSE", "BSE"} else "USD",
                        "sector": quote_row.get("sector"),
                        "industry": quote_row.get("industry"),
                        "provider": "yahoo-finance-search",
                    }
            return {"results": list(merged.values())[:20], "provider": "yahoo-finance-search + stockpilot-catalog"}
    except Exception:
        pass

    return {
        "results": local_matches[:20],
        "provider": "stockpilot-catalog",
        "warning": "Live directory lookup unavailable; showing canonical catalog.",
    }


def _deterministic_prng(seed_str: str):
    h = 2166136261
    for ch in seed_str:
        h ^= ord(ch)
        h = (h * 16777619) & 0xFFFFFFFF

    def _next() -> float:
        nonlocal h
        h = (h + 0x6D2B79F5) & 0xFFFFFFFF
        t = ((h ^ (h >> 15)) * (1 | h)) & 0xFFFFFFFF
        t ^= (t + ((t ^ (t >> 7)) * (61 | t))) & 0xFFFFFFFF
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296.0

    return _next


def generate_demo_market_history(instrument: dict[str, Any], period: str) -> dict[str, Any]:
    _, trading_days = PERIOD_MAPPING.get(period, ("1y", 252))
    rand = _deterministic_prng(f"{instrument['exchange']}:{instrument['ticker']}:{period}")
    is_inr = instrument["currency"] == "INR"
    price = (1450.0 + rand() * 1400.0) if is_inr else (120.0 + rand() * 240.0)
    dates: list[str] = []
    cur = datetime(2026, 12, 8, tzinfo=timezone.utc).date()
    while len(dates) < trading_days:
        if cur.weekday() < 5:
            dates.append(cur.isoformat())
        cur -= timedelta(days=1)
    dates.reverse()

    raw_rows: list[dict[str, Any]] = []
    for d in dates:
        shock = (rand() - 0.49) * 2.2 * 0.0155
        o = price
        c = max(10.0, o * (1.0 + 0.00035 + shock))
        spread = abs(c - o) + o * (0.004 + rand() * 0.012)
        h = max(o, c) + spread * 0.5
        l = max(5.0, min(o, c) - spread * 0.45)
        vol = round((1_800_000 if is_inr else 8_500_000) * (0.65 + rand() * 0.9))
        raw_rows.append({
            "date": d,
            "open": round(o, 2),
            "high": round(h, 2),
            "low": round(l, 2),
            "close": round(c, 2),
            "adjClose": round(c, 2),
            "volume": vol,
        })
        price = c

    validated = validate_and_normalize_ohlcv(
        raw_rows,
        provider="stockpilot-offline-demo",
        provenance="demo_sample",
        price_basis="adjusted",
    )
    return {
        "bars": validated["bars"],
        "validation": validated["summary"],
        "currency": instrument["currency"],
        "exchangeTimezone": "Asia/Kolkata" if is_inr else "America/New_York",
    }


def generate_demo_financials(instrument: dict[str, Any], latest_close: float | None) -> dict[str, Any]:
    is_inr = instrument["currency"] == "INR"
    rand = _deterministic_prng(f"fin:{instrument['exchange']}:{instrument['ticker']}")
    revenue = round((48 + rand() * 190) * 1e9)
    revenue_prior = round(revenue * (0.86 + rand() * 0.1))
    net_margin = 0.11 + rand() * 0.14
    net_income = round(revenue * net_margin)
    net_income_prior = round(revenue_prior * (net_margin - 0.012))
    shares = round((600 + rand() * 2400) * 1e6)
    equity = round(revenue * (0.65 + rand() * 0.4))
    equity_prior = round(equity * 0.91)
    total_debt = round(equity * (0.22 + rand() * 0.45))
    fcf = round(net_income * (0.82 + rand() * 0.25))
    price = latest_close or (1850.0 if is_inr else 210.0)
    return {
        "provider": "stockpilot-offline-demo",
        "retrievedAt": datetime.now(timezone.utc).isoformat(),
        "currency": instrument["currency"],
        "reportingPeriod": "FY2025-26 (Sample Demo)",
        "asOfDate": "2026-09-30",
        "currentPrice": price,
        "marketCap": round(price * shares),
        "sharesOutstanding": shares,
        "revenue": revenue,
        "revenuePrior": revenue_prior,
        "netIncome": net_income,
        "netIncomePrior": net_income_prior,
        "eps": round(net_income / shares, 2),
        "bookValuePerShare": round(equity / shares, 2),
        "shareholdersEquity": equity,
        "shareholdersEquityPrior": equity_prior,
        "totalDebt": total_debt,
        "freeCashFlow": fcf,
        "operatingMarginPct": round((net_margin + 0.045) * 100, 2),
        "netMarginPct": round(net_margin * 100, 2),
        "sector": instrument.get("sector") or "Technology",
        "industry": instrument.get("industry") or "Enterprise Solutions",
        "description": f"{instrument['companyName']} ({instrument['exchange']}: {instrument['ticker']}) sample profile for Offline Demo verification.",
        "dataGaps": ["Offline Demo Mode active: financial figures are synthetic sample fixtures for testing."],
    }


def generate_demo_news(instrument: dict[str, Any]) -> list[dict[str, Any]]:
    retrieved_at = datetime.now(timezone.utc).isoformat()
    base = datetime(2026, 12, 6, 9, 30, tzinfo=timezone.utc)
    samples = [
        (f"{instrument['companyName']} reports steady quarterly margin discipline [Demo Fixture]", "StockPilot Demo Wire", 2, "positive", "Operating margin stability and disciplined capex indicate supportive earnings durability in the demo fixture."),
        (f"Regulatory compliance review highlights elevated cost scrutiny across sector peers [Demo Fixture]", "StockPilot Demo Regulatory Feed", 5, "negative", "Compliance costs represent near-term margin risk in the demo scenario."),
        (f"{instrument['ticker']} announces multi-year enterprise partnership expansion [Demo Fixture]", "StockPilot Demo Exchange Disclosures", 9, "positive", "Commercial expansion strengthens medium-term pipeline while leaving guidance unchanged."),
        (f"Analysts note mixed institutional positioning ahead of earnings cycle for {instrument['ticker']} [Demo Fixture]", "StockPilot Demo Market Brief", 12, "neutral", "Balanced viewpoints reflect neutral near-term news flow."),
    ]
    items: list[dict[str, Any]] = []
    for idx, (headline, publisher, offset_days, sentiment, rationale) in enumerate(samples, start=1):
        content_hash = hashlib.sha256(re.sub(r"[^a-z0-9]", "", headline.lower()).encode()).hexdigest()[:16]
        items.append({
            "id": f"demo-news-{idx}",
            "headline": headline,
            "publisher": publisher,
            "url": f"https://example.com/stockpilot-demo/{quote(instrument['ticker'])}/{idx}",
            "publishedAt": (base - timedelta(days=offset_days)).isoformat(),
            "retrievedAt": retrieved_at,
            "ticker": instrument["ticker"],
            "summary": rationale,
            "sentiment": sentiment,
            "rationale": rationale,
            "relevance": "high",
            "contentHash": content_hash,
        })
    return items


async def fetch_market_history(instrument: dict[str, Any], period: str, mode: str) -> dict[str, Any]:
    if mode == "demo":
        return generate_demo_market_history(instrument, period)

    range_str, _ = PERIOD_MAPPING.get(period, ("1y", 252))
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(instrument['providerSymbol'])}?range={range_str}&interval=1d&events=div,splits"
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(url, headers={"User-Agent": YAHOO_UA, "Accept": "application/json"})
    if resp.status_code != 200:
        raise RuntimeError(f"Market data provider returned HTTP {resp.status_code} for {instrument['providerSymbol']}.")

    payload = resp.json()
    chart = payload.get("chart") or {}
    if chart.get("error"):
        raise RuntimeError(chart["error"].get("description") or "Provider rejected symbol.")
    result = (chart.get("result") or [None])[0]
    if not result:
        raise RuntimeError(f"No OHLCV bars returned by provider for {instrument['providerSymbol']}.")

    timestamps = result.get("timestamp") or []
    quote_block = ((result.get("indicators") or {}).get("quote") or [{}])[0]
    adj_block = (((result.get("indicators") or {}).get("adjclose") or [{}])[0]).get("adjclose") or []

    raw_rows: list[dict[str, Any]] = []
    opens = quote_block.get("open") or []
    highs = quote_block.get("high") or []
    lows = quote_block.get("low") or []
    closes = quote_block.get("close") or []
    vols = quote_block.get("volume") or []

    for i, ts in enumerate(timestamps):
        raw_rows.append({
            "date": datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d"),
            "open": opens[i] if i < len(opens) else None,
            "high": highs[i] if i < len(highs) else None,
            "low": lows[i] if i < len(lows) else None,
            "close": closes[i] if i < len(closes) else None,
            "adjClose": adj_block[i] if i < len(adj_block) else None,
            "volume": vols[i] if i < len(vols) else None,
        })

    validated = validate_and_normalize_ohlcv(
        raw_rows,
        provider="yahoo-finance-v8-chart",
        provenance="provider_fetched",
        price_basis="adjusted" if adj_block else "unadjusted",
    )
    if not validated["summary"]["isValid"]:
        raise RuntimeError(f"OHLCV validation failed: {' '.join(validated['summary']['errors'])}")

    meta = result.get("meta") or {}
    return {
        "bars": validated["bars"],
        "validation": validated["summary"],
        "currency": meta.get("currency") or instrument["currency"],
        "exchangeTimezone": meta.get("exchangeTimezoneName") or "UTC",
    }


async def fetch_company_financials(
    instrument: dict[str, Any], latest_close: float | None, mode: str
) -> dict[str, Any]:
    if mode == "demo":
        return generate_demo_financials(instrument, latest_close)

    retrieved_at = datetime.now(timezone.utc).isoformat()
    modules = "assetProfile,summaryDetail,defaultKeyStatistics,financialData,incomeStatementHistory,balanceSheetHistory"
    try:
        async with httpx.AsyncClient(timeout=10.0, headers={"User-Agent": YAHOO_UA}, follow_redirects=False) as client:
            await client.get("https://fc.yahoo.com")
            crumb_resp = await client.get("https://query1.finance.yahoo.com/v1/test/getcrumb")
            if crumb_resp.status_code != 200 or not crumb_resp.text.strip():
                raise RuntimeError(f"Yahoo crumb failed ({crumb_resp.status_code})")
            crumb = crumb_resp.text.strip()
            summary_url = (
                f"https://query1.finance.yahoo.com/v10/finance/quoteSummary/"
                f"{quote(instrument['providerSymbol'])}?modules={modules}&crumb={quote(crumb)}"
            )
            resp = await client.get(summary_url, headers={"Accept": "application/json"})
        if resp.status_code != 200:
            raise RuntimeError(f"quoteSummary HTTP {resp.status_code}")

        summary = (((resp.json().get("quoteSummary") or {}).get("result")) or [None])[0] or {}
        profile = summary.get("assetProfile") or {}
        fin = summary.get("financialData") or {}
        stats = summary.get("defaultKeyStatistics") or {}
        detail = summary.get("summaryDetail") or {}
        inc_list = (summary.get("incomeStatementHistory") or {}).get("incomeStatementHistory") or []
        bal_list = (summary.get("balanceSheetHistory") or {}).get("balanceSheetStatements") or []
        latest_inc = inc_list[0] if len(inc_list) > 0 else {}
        prior_inc = inc_list[1] if len(inc_list) > 1 else {}
        latest_bal = bal_list[0] if len(bal_list) > 0 else {}
        prior_bal = bal_list[1] if len(bal_list) > 1 else {}

        def _raw(node: Any) -> float | None:
            if isinstance(node, dict) and isinstance(node.get("raw"), (int, float)):
                return float(node["raw"])
            return None

        op_m = _raw(fin.get("operatingMargins"))
        net_m = _raw(fin.get("profitMargins"))
        return {
            "provider": "yahoo-finance-quoteSummary",
            "retrievedAt": retrieved_at,
            "currency": fin.get("financialCurrency") or instrument["currency"],
            "reportingPeriod": f"FY ending {latest_inc.get('endDate', {}).get('fmt')}" if latest_inc.get("endDate", {}).get("fmt") else "Trailing Twelve Months",
            "asOfDate": latest_inc.get("endDate", {}).get("fmt") or retrieved_at[:10],
            "currentPrice": _raw(fin.get("currentPrice")) or latest_close,
            "marketCap": _raw(detail.get("marketCap")),
            "sharesOutstanding": _raw(stats.get("sharesOutstanding")),
            "revenue": _raw(fin.get("totalRevenue")) or _raw(latest_inc.get("totalRevenue")),
            "revenuePrior": _raw(prior_inc.get("totalRevenue")),
            "netIncome": _raw(stats.get("netIncomeToCommon")) or _raw(latest_inc.get("netIncome")),
            "netIncomePrior": _raw(prior_inc.get("netIncome")),
            "eps": _raw(stats.get("trailingEps")),
            "bookValuePerShare": _raw(stats.get("bookValue")),
            "shareholdersEquity": _raw(latest_bal.get("totalStockholderEquity")),
            "shareholdersEquityPrior": _raw(prior_bal.get("totalStockholderEquity")),
            "totalDebt": _raw(fin.get("totalDebt")),
            "freeCashFlow": _raw(fin.get("freeCashflow")),
            "operatingMarginPct": round(op_m * 100, 2) if op_m is not None else None,
            "netMarginPct": round(net_m * 100, 2) if net_m is not None else None,
            "sector": profile.get("sector") or instrument.get("sector"),
            "industry": profile.get("industry") or instrument.get("industry"),
            "description": profile.get("longBusinessSummary"),
            "dataGaps": [],
        }
    except Exception as exc:
        return {
            "provider": "yahoo-finance-quoteSummary",
            "retrievedAt": retrieved_at,
            "currency": instrument["currency"],
            "reportingPeriod": None,
            "asOfDate": None,
            "currentPrice": latest_close,
            "marketCap": None,
            "sharesOutstanding": None,
            "revenue": None,
            "revenuePrior": None,
            "netIncome": None,
            "netIncomePrior": None,
            "eps": None,
            "bookValuePerShare": None,
            "shareholdersEquity": None,
            "shareholdersEquityPrior": None,
            "totalDebt": None,
            "freeCashFlow": None,
            "operatingMarginPct": None,
            "netMarginPct": None,
            "sector": instrument.get("sector"),
            "industry": instrument.get("industry"),
            "description": None,
            "dataGaps": [f"Financial statements unavailable from upstream provider ({exc})."],
        }




async def fetch_financial_statements(
    instrument: dict[str, Any], period: str
) -> dict[str, Any]:
    """Fetch provider-supplied annual or quarterly financial statements."""
    period = period.strip().lower()
    if period not in {"annual", "quarterly"}:
        raise ValueError("period must be annual or quarterly")

    retrieved_at = datetime.now(timezone.utc).isoformat()
    suffix = "Quarterly" if period == "quarterly" else ""
    modules = ",".join([
        f"incomeStatementHistory{suffix}",
        f"balanceSheetHistory{suffix}",
        f"cashflowStatementHistory{suffix}",
    ])

    def extract_rows(module: dict[str, Any], candidates: tuple[str, ...]):
        for key in candidates:
            rows = module.get(key)
            if isinstance(rows, list):
                return rows
        return []

    def normalize_row(row: dict[str, Any]) -> dict[str, Any]:
        values: dict[str, Any] = {}
        for key, value in row.items():
            if key in {"maxAge"}:
                continue
            if isinstance(value, dict) and ("raw" in value or "fmt" in value):
                raw_value = value.get("raw")
                formatted_value = value.get("fmt")
                long_formatted_value = value.get("longFmt")

                # Yahoo sometimes returns raw=0 with no formatted value
                # for metrics it has not actually supplied. Treat these
                # placeholders as unavailable, not as genuine zeroes.
                if (
                    isinstance(raw_value, (int, float))
                    and not isinstance(raw_value, bool)
                    and raw_value == 0
                    and formatted_value is None
                ):
                    continue

                values[key] = {
                    "raw": raw_value,
                    "formatted": formatted_value,
                }
            else:
                values[key] = value
        end_date = row.get("endDate") or {}
        return {
            "periodEnd": end_date.get("fmt") if isinstance(end_date, dict) else None,
            "values": values,
        }

    try:
        async with httpx.AsyncClient(
            timeout=12.0,
            headers={"User-Agent": YAHOO_UA},
            follow_redirects=False,
        ) as client:
            await client.get("https://fc.yahoo.com")
            crumb_resp = await client.get(
                "https://query1.finance.yahoo.com/v1/test/getcrumb"
            )
            if crumb_resp.status_code != 200 or not crumb_resp.text.strip():
                raise RuntimeError("Yahoo authentication handshake failed")

            crumb = crumb_resp.text.strip()
            url = (
                "https://query1.finance.yahoo.com/v10/finance/quoteSummary/"
                f"{quote(instrument['providerSymbol'])}"
                f"?modules={modules}&crumb={quote(crumb)}"
            )
            response = await client.get(
                url, headers={"Accept": "application/json"}
            )

        if response.status_code != 200:
            raise RuntimeError(
                f"Yahoo quoteSummary returned HTTP {response.status_code}"
            )

        payload = response.json()
        quote_summary = payload.get("quoteSummary") or {}
        if quote_summary.get("error"):
            raise RuntimeError("Yahoo quoteSummary reported an upstream error")

        result = (quote_summary.get("result") or [None])[0]
        if not isinstance(result, dict):
            raise RuntimeError("Yahoo returned no financial statement data")

        definitions = {
            "incomeStatement": (
                f"incomeStatementHistory{suffix}",
                ("incomeStatementHistory",),
            ),
            "balanceSheet": (
                f"balanceSheetHistory{suffix}",
                ("balanceSheetStatements", "balanceSheetHistory"),
            ),
            "cashFlow": (
                f"cashflowStatementHistory{suffix}",
                ("cashflowStatements", "cashflowStatementHistory"),
            ),
        }

        statements: dict[str, list[dict[str, Any]]] = {}
        unavailable: list[str] = []
        warnings: list[str] = []

        def populated_metric_keys(
            rows: list[dict[str, Any]],
        ) -> set[str]:
            populated: set[str] = set()
            metadata_keys = {"endDate", "currencyCode"}

            for row in rows:
                values = row.get("values", {})
                if not isinstance(values, dict):
                    continue

                for key, cell in values.items():
                    if key in metadata_keys or not isinstance(cell, dict):
                        continue

                    raw_value = cell.get("raw")
                    formatted_value = cell.get("formatted")

                    if (
                        raw_value is not None
                        or (
                            formatted_value is not None
                            and formatted_value != ""
                        )
                    ):
                        populated.add(key)

            return populated

        cash_flow_metric_keys = {
            "totalCashFromOperatingActivities",
            "capitalExpenditures",
            "investments",
            "otherCashflowsFromInvestingActivities",
            "totalCashflowsFromInvestingActivities",
            "dividendsPaid",
            "netBorrowings",
            "otherCashflowsFromFinancingActivities",
            "totalCashFromFinancingActivities",
            "changeInCash",
            "changeInCashAndCashEquivalents",
            "beginningCashPosition",
            "endCashPosition",
            "freeCashFlow",
        }

        for name, (module_name, candidates) in definitions.items():
            module = result.get(module_name) or {}
            if not isinstance(module, dict):
                module = {}

            rows = extract_rows(module, candidates)
            statements[name] = [
                normalize_row(row) for row in rows if isinstance(row, dict)
            ]

            populated = populated_metric_keys(statements[name])

            if name == "cashFlow":
                cash_flow_metrics = populated & cash_flow_metric_keys
                if not cash_flow_metrics:
                    unavailable.append(name)
                    warnings.append(
                        "Cash Flow: Yahoo returned reporting rows but did "
                        "not supply operating, investing, or financing "
                        "cash-flow metrics. Net income alone is insufficient."
                    )
            elif not populated:
                unavailable.append(name)
                warnings.append(
                    f"{name}: Yahoo returned no populated financial metrics."
                )
            elif name == "incomeStatement" and len(populated) < 3:
                warnings.append(
                    "Income Statement: Partial data only. Yahoo supplied "
                    f"{len(populated)} populated metrics: "
                    f"{', '.join(sorted(populated))}."
                )

        if all(not rows for rows in statements.values()):
            raise RuntimeError("Yahoo returned no usable statement rows")

        currencies = [
            (row.get("values", {}).get("currencyCode"))
            for rows in statements.values()
            for row in rows
            if row.get("values", {}).get("currencyCode")
        ]

        return {
            "provider": "yahoo-finance-quoteSummary",
            "retrievedAt": retrieved_at,
            "providerSymbol": instrument["providerSymbol"],
            "currency": currencies[0] if currencies else instrument["currency"],
            "period": period,
            "statements": statements,
            "unavailableStatements": unavailable,
            "warnings": warnings,
        }

    except Exception:
        # Do not expose request URLs, cookies, crumbs or upstream response bodies.
        raise RuntimeError(
            "Financial statement retrieval failed. Yahoo Finance did not "
            "provide usable data for this instrument and period."
        ) from None



def _news_title_relevance(title: str, instrument: dict[str, Any]) -> str | None:
    """Return high/medium only for defensibly relevant company headlines."""
    def normalize(value: str) -> str:
        value = unicodedata.normalize("NFKC", value).casefold()
        value = re.sub(r"[^a-z0-9]+", " ", value)
        return " ".join(value.split())

    headline = normalize(title)
    company = normalize(str(instrument.get("companyName") or ""))
    ticker = normalize(str(instrument.get("ticker") or ""))

    suffixes = {
        "limited", "ltd", "inc", "incorporated", "corporation",
        "corp", "company", "co", "plc", "llc"
    }
    company_tokens = [t for t in company.split() if t not in suffixes]
    headline_tokens = set(headline.split())

    if len(company_tokens) >= 2:
        phrase = " ".join(company_tokens)
        if f" {phrase} " in f" {headline} ":
            return "high"

    # Single-word company names and short/ambiguous tickers need stricter
    # handling. Never accept TCS-like short ticker substrings.
    if len(company_tokens) == 1 and len(ticker) >= 4:
        if company_tokens[0] in headline_tokens:
            return "high"

    if len(ticker) >= 4 and ticker in headline_tokens:
        return "medium"

    return None


async def fetch_permitted_news(instrument: dict[str, Any], mode: str) -> dict[str, Any]:
    if mode == "demo":
        return {
            "items": generate_demo_news(instrument),
            "provider": "stockpilot-offline-demo-news",
            "warnings": ["Offline Demo Mode active: news items are labeled demo fixtures, not live articles."],
        }

    retrieved_at = datetime.now(timezone.utc).isoformat()
    q = quote(f'"{instrument["companyName"]}" OR {instrument["ticker"]} stock')
    rss_url = f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(rss_url, headers={"User-Agent": YAHOO_UA})
        if resp.status_code != 200:
            raise RuntimeError(f"RSS returned HTTP {resp.status_code}")

        root = ET.fromstring(resp.text)
        seen_hashes: set[str] = set()
        items: list[dict[str, Any]] = []

        for elem in root.findall(".//item"):
            title = html.unescape((elem.findtext("title") or "").strip())[:260]
            link = (elem.findtext("link") or "").strip()
            parsed_url = urlparse(link)

            if (
                not title
                or parsed_url.scheme not in {"http", "https"}
                or not parsed_url.netloc
            ):
                continue

            relevance = _news_title_relevance(title, instrument)
            if relevance is None:
                continue

            c_hash = hashlib.sha256(
                re.sub(r"[^a-z0-9]", "", title.casefold()).encode()
            ).hexdigest()[:16]
            if c_hash in seen_hashes:
                continue
            seen_hashes.add(c_hash)

            items.append({
                "id": f"rss-{c_hash}",
                "headline": title,
                "publisher": (elem.findtext("source") or "Financial News RSS").strip()[:80],
                "url": link,
                "publishedAt": (elem.findtext("pubDate") or None),
                "retrievedAt": retrieved_at,
                "ticker": instrument["ticker"],
                "summary": title,
                "sentiment": "neutral",
                "rationale": "Awaiting News & Sentiment Agent classification.",
                "relevance": relevance,
                "contentHash": c_hash,
            })
            if len(items) >= 12:
                break

        warnings = []
        if not items:
            warnings.append(
                "No relevant company news articles passed headline relevance validation."
            )
        return {"items": items, "provider": "google-news-rss", "warnings": warnings}

    except Exception as exc:
        return {
            "items": [],
            "provider": "google-news-rss",
            "warnings": [f"News retrieval failed ({exc}). No articles were fabricated."],
        }
