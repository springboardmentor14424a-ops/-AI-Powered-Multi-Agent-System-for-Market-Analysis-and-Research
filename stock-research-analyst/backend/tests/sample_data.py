"""Sample financial data for the analysis tests (pure Python; DataFrames only built on request)."""

PERIODS = ["2026-03-31", "2025-03-31", "2024-03-31", "2023-03-31"]  # latest first

RICH = {
    "income_statement": {
        "Total Revenue": [1200, 1100, 1000, 900],
        "Gross Profit": [600, 540, 480, 430],
        "Operating Income": [300, 270, 240, 210],
        "Net Income": [200, 180, 150, 120],
        "Interest Expense": [20, 22, 25, 28],
        "Diluted EPS": [10, 9, 7.5, 6],
    },
    "balance_sheet": {
        "Total Assets": [2000, 1800, 1700, 1600],
        "Total Liabilities Net Minority Interest": [1000, 950, 950, 950],
        "Total Equity Gross Minority Interest": [1000, 850, 750, 650],
        "Stockholders Equity": [980, 830, 735, 640],
        "Total Debt": [400, 420, 450, 480],
        "Current Assets": [800, 700, 650, 600],
        "Current Liabilities": [500, 480, 470, 460],
        "Cash And Cash Equivalents": [150, 130, 120, 100],
    },
    "cash_flow": {
        "Operating Cash Flow": [260, 230, 200, 170],
        "Capital Expenditure": [-80, -70, -60, -50],
        "Free Cash Flow": [180, 160, 140, 120],
    },
}

RICH_PROFILE = {
    "name": "Rich Co", "sector": "Technology", "industry": "Software", "country": "India",
    "market_cap": 5000, "eps": 10.0, "pe_ratio": 25.0, "price_to_book": 5.1,
    "currency": "INR", "financial_currency": "INR",
}


def statement(periods, rows):
    return {"periods": list(periods), "rows": [{"item": k, "values": list(v)} for k, v in rows.items()]}


def make_fund(spec=None, profile=None, periods=PERIODS):
    spec = RICH if spec is None else spec
    return {
        "profile": dict(RICH_PROFILE if profile is None else profile),
        "statements": {s: (statement(periods, rows) if rows else None) for s, rows in spec.items()},
        "unavailable": [],
    }


def rich_raw(symbol="X", frequency="annual"):
    """Same data as a yfinance-like raw payload (DataFrames) for API tests."""
    import pandas as pd

    cols = pd.to_datetime(PERIODS)
    frames = {s: pd.DataFrame({c: [rows[k][i] for k in rows] for i, c in enumerate(cols)}, index=list(rows)) for s, rows in RICH.items()}
    info = {
        "longName": "Rich Co", "sector": "Technology", "industry": "Software", "country": "India",
        "marketCap": 5000, "trailingEps": 10.0, "trailingPE": 25.0, "priceToBook": 5.1,
        "currency": "INR", "financialCurrency": "INR",
    }
    return {"data": {"info": info, **frames}, "errors": {}}
