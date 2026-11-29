"""Validated ticker list used for stock search and the watchlist.

This is a curated sample of well-known listings, not the full exchanges. To use a
live market-data provider later, replace `search_stocks` / `find_stock` only.

Ticker formats (as stored in this app):
  NSE        plain symbol            RELIANCE, TCS
  BSE        6-digit scrip code      500325 (Reliance), 532540 (TCS)
  NASDAQ/NYSE  plain symbol          AAPL, JPM
`provider_symbol()` converts to the Yahoo-Finance-style form many data
providers expect (RELIANCE.NS, 500325.BO, AAPL).
"""

# (market, ticker, company name)
_STOCKS: list[tuple[str, str, str]] = [
    # NASDAQ
    ("NASDAQ", "AAPL", "Apple Inc."),
    ("NASDAQ", "MSFT", "Microsoft Corporation"),
    ("NASDAQ", "GOOGL", "Alphabet Inc."),
    ("NASDAQ", "AMZN", "Amazon.com, Inc."),
    ("NASDAQ", "NVDA", "NVIDIA Corporation"),
    ("NASDAQ", "META", "Meta Platforms, Inc."),
    ("NASDAQ", "TSLA", "Tesla, Inc."),
    ("NASDAQ", "NFLX", "Netflix, Inc."),
    ("NASDAQ", "AMD", "Advanced Micro Devices, Inc."),
    ("NASDAQ", "INTC", "Intel Corporation"),
    ("NASDAQ", "ADBE", "Adobe Inc."),
    ("NASDAQ", "CSCO", "Cisco Systems, Inc."),
    ("NASDAQ", "PEP", "PepsiCo, Inc."),
    ("NASDAQ", "COST", "Costco Wholesale Corporation"),
    ("NASDAQ", "QCOM", "QUALCOMM Incorporated"),
    ("NASDAQ", "AVGO", "Broadcom Inc."),
    ("NASDAQ", "PYPL", "PayPal Holdings, Inc."),
    ("NASDAQ", "SBUX", "Starbucks Corporation"),
    # NYSE
    ("NYSE", "JPM", "JPMorgan Chase & Co."),
    ("NYSE", "V", "Visa Inc."),
    ("NYSE", "WMT", "Walmart Inc."),
    ("NYSE", "JNJ", "Johnson & Johnson"),
    ("NYSE", "XOM", "Exxon Mobil Corporation"),
    ("NYSE", "BAC", "Bank of America Corporation"),
    ("NYSE", "KO", "The Coca-Cola Company"),
    ("NYSE", "DIS", "The Walt Disney Company"),
    ("NYSE", "NKE", "NIKE, Inc."),
    ("NYSE", "MCD", "McDonald's Corporation"),
    ("NYSE", "BA", "The Boeing Company"),
    ("NYSE", "IBM", "International Business Machines Corporation"),
    ("NYSE", "ORCL", "Oracle Corporation"),
    ("NYSE", "T", "AT&T Inc."),
    ("NYSE", "PFE", "Pfizer Inc."),
    ("NYSE", "UBER", "Uber Technologies, Inc."),
    ("NYSE", "CRM", "Salesforce, Inc."),
    ("NYSE", "GS", "The Goldman Sachs Group, Inc."),
    # NSE
    ("NSE", "RELIANCE", "Reliance Industries Limited"),
    ("NSE", "TCS", "Tata Consultancy Services Limited"),
    ("NSE", "HDFCBANK", "HDFC Bank Limited"),
    ("NSE", "INFY", "Infosys Limited"),
    ("NSE", "ICICIBANK", "ICICI Bank Limited"),
    ("NSE", "SBIN", "State Bank of India"),
    ("NSE", "BHARTIARTL", "Bharti Airtel Limited"),
    ("NSE", "ITC", "ITC Limited"),
    ("NSE", "HINDUNILVR", "Hindustan Unilever Limited"),
    ("NSE", "LT", "Larsen & Toubro Limited"),
    ("NSE", "KOTAKBANK", "Kotak Mahindra Bank Limited"),
    ("NSE", "AXISBANK", "Axis Bank Limited"),
    ("NSE", "WIPRO", "Wipro Limited"),
    ("NSE", "HCLTECH", "HCL Technologies Limited"),
    ("NSE", "MARUTI", "Maruti Suzuki India Limited"),
    ("NSE", "SUNPHARMA", "Sun Pharmaceutical Industries Limited"),
    ("NSE", "ASIANPAINT", "Asian Paints Limited"),
    ("NSE", "BAJFINANCE", "Bajaj Finance Limited"),
    ("NSE", "TITAN", "Titan Company Limited"),
    ("NSE", "NTPC", "NTPC Limited"),
    ("NSE", "ONGC", "Oil and Natural Gas Corporation Limited"),
    ("NSE", "TATASTEEL", "Tata Steel Limited"),
    # BSE (scrip codes)
    ("BSE", "500325", "Reliance Industries Limited"),
    ("BSE", "532540", "Tata Consultancy Services Limited"),
    ("BSE", "500180", "HDFC Bank Limited"),
    ("BSE", "500209", "Infosys Limited"),
    ("BSE", "532174", "ICICI Bank Limited"),
    ("BSE", "500112", "State Bank of India"),
    ("BSE", "532454", "Bharti Airtel Limited"),
    ("BSE", "500875", "ITC Limited"),
    ("BSE", "500696", "Hindustan Unilever Limited"),
    ("BSE", "500510", "Larsen & Toubro Limited"),
]

_INDEX = {(m, t): n for m, t, n in _STOCKS}
_NSE_BY_NAME = {n: t for m, t, n in _STOCKS if m == "NSE"}


def bse_symbol(ticker: str) -> str | None:
    """Map BSE scrip code (e.g. 500325) to standard equity ticker (e.g. RELIANCE)."""
    name = _INDEX.get(("BSE", ticker.upper()))
    if name:
        return _NSE_BY_NAME.get(name)
    return None


# Approximate calendar days covered by each analysis period.
PERIOD_DAYS = {"1 month": 30, "3 months": 90, "6 months": 182, "1 year": 365, "5 years": 1825}


def provider_symbol(market: str, ticker: str) -> str:
    if market == "NSE":
        return f"{ticker}.NS"
    if market == "BSE":
        return f"{ticker}.BO"
    return ticker


def _as_dict(market: str, ticker: str, name: str) -> dict:
    return {
        "ticker": ticker,
        "company_name": name,
        "market": market,
        "provider_symbol": provider_symbol(market, ticker),
    }


def find_stock(market: str, ticker: str) -> dict | None:
    name = _INDEX.get((market, ticker.upper()))
    return _as_dict(market, ticker.upper(), name) if name else None


def search_stocks(query: str, market: str | None = None, limit: int = 10) -> list[dict]:
    """Case-insensitive search by ticker or company name, best matches first."""
    q = query.strip().lower()
    if not q:
        return []
    scored = []
    for m, t, n in _STOCKS:
        if market and m != market:
            continue
        tl, nl = t.lower(), n.lower()
        if tl == q:
            score = 0
        elif tl.startswith(q):
            score = 1
        elif nl.startswith(q):
            score = 2
        elif q in tl:
            score = 3
        elif q in nl:
            score = 4
        else:
            continue
        scored.append((score, n, m, t))
    scored.sort()
    return [_as_dict(m, t, n) for _, n, m, t in scored[:limit]]


PEER_GROUPS: list[list[tuple[str, str]]] = [
    # US Big Tech
    [("NASDAQ", "AAPL"), ("NASDAQ", "MSFT"), ("NASDAQ", "GOOGL"), ("NASDAQ", "META"), ("NASDAQ", "AMZN")],
    # US Semiconductors
    [("NASDAQ", "NVDA"), ("NASDAQ", "AMD"), ("NASDAQ", "INTC"), ("NASDAQ", "QCOM"), ("NASDAQ", "AVGO")],
    # US Enterprise Tech & Cloud
    [("NASDAQ", "MSFT"), ("NYSE", "ORCL"), ("NYSE", "CRM"), ("NASDAQ", "ADBE"), ("NYSE", "IBM"), ("NASDAQ", "CSCO")],
    # US Banking & Financial Services
    [("NYSE", "JPM"), ("NYSE", "BAC"), ("NYSE", "GS")],
    # US Payments & Fintech
    [("NYSE", "V"), ("NASDAQ", "PYPL")],
    # US Consumer & Retail
    [("NYSE", "WMT"), ("NASDAQ", "COST"), ("NYSE", "MCD"), ("NASDAQ", "SBUX"), ("NYSE", "NKE"), ("NYSE", "KO"), ("NASDAQ", "PEP")],
    # US Healthcare & Pharma
    [("NYSE", "JNJ"), ("NYSE", "PFE")],
    # US Media & Telecom
    [("NYSE", "T"), ("NYSE", "DIS"), ("NASDAQ", "NFLX")],
    # Indian IT Services
    [("NSE", "TCS"), ("NSE", "INFY"), ("NSE", "WIPRO"), ("NSE", "HCLTECH"), ("BSE", "532540"), ("BSE", "500209")],
    # Indian Banking & Finance
    [("NSE", "HDFCBANK"), ("NSE", "ICICIBANK"), ("NSE", "SBIN"), ("NSE", "KOTAKBANK"), ("NSE", "AXISBANK"), ("NSE", "BAJFINANCE"), ("BSE", "500180"), ("BSE", "532174"), ("BSE", "500112")],
    # Indian FMCG & Consumer
    [("NSE", "ITC"), ("NSE", "HINDUNILVR"), ("NSE", "ASIANPAINT"), ("NSE", "TITAN"), ("BSE", "500875"), ("BSE", "500696")],
    # Indian Energy, Metals & Conglomerate
    [("NSE", "RELIANCE"), ("NSE", "ONGC"), ("NSE", "NTPC"), ("NSE", "TATASTEEL"), ("BSE", "500325")],
]


def get_peers(market: str, ticker: str, max_peers: int = 4) -> list[tuple[str, str]]:
    """Return hand-picked peer tuples (market, ticker) for comparable peer analysis."""
    target = (market.upper(), ticker.upper())
    peers: list[tuple[str, str]] = []
    seen_names = set()
    self_stock = find_stock(market, ticker)
    if self_stock:
        seen_names.add(self_stock["company_name"])

    for group in PEER_GROUPS:
        if target in group:
            for m, t in group:
                if (m, t) == target:
                    continue
                st = find_stock(m, t)
                name = st["company_name"] if st else t
                if name in seen_names:
                    continue
                seen_names.add(name)
                peers.append((m, t))
                if len(peers) >= max_peers:
                    return peers
    return peers

