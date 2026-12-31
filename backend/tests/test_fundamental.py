from datetime import datetime, timezone

from app.services import fundamental_agent


def test_fundamental_ratios_match_independent_reference_calculations(monkeypatch):
    def fake_profile(ticker, market):
        return {
            "ticker": ticker,
            "symbol": "TEST",
            "market": market,
            "source": "Yahoo Finance (via yfinance)",
            "retrieved_at": datetime.now(timezone.utc),
            "profile": {
                "name": "Test Corp",
                "sector": "Technology",
                "currency": "USD",
                "trailing_pe": 25.0,
                "price_to_book": 5.0,
                "return_on_equity": 0.18,
            },
        }

    def fake_financials(ticker, market):
        return {
            "ticker": ticker,
            "symbol": "TEST",
            "market": market,
            "source": "Yahoo Finance (via yfinance)",
            "retrieved_at": datetime.now(timezone.utc),
            "currency": "USD",
            "income_statement": {
                "periods": ["2025-12-31", "2024-12-31"],
                "rows": [
                    {"item": "Total Revenue", "values": [1200.0, 1000.0]},
                    {"item": "Gross Profit", "values": [600.0, 500.0]},
                    {"item": "Operating Income", "values": [300.0, 240.0]},
                    {"item": "Net Income", "values": [180.0, 150.0]},
                ],
            },
            "balance_sheet": {
                "periods": ["2025-12-31", "2024-12-31"],
                "rows": [
                    {"item": "Total Assets", "values": [2400.0, 2000.0]},
                    {"item": "Total Debt", "values": [400.0, 350.0]},
                    {"item": "Stockholders Equity", "values": [1000.0, 900.0]},
                    {"item": "Cash And Cash Equivalents", "values": [300.0, 250.0]},
                ],
            },
            "cash_flow": {"periods": [], "rows": []},
            "notes": [],
        }

    monkeypatch.setattr(fundamental_agent.market_data, "fetch_profile", fake_profile)
    monkeypatch.setattr(fundamental_agent.market_data, "fetch_financials", fake_financials)

    out = fundamental_agent.analyze_fundamentals("TEST", "NASDAQ")

    # Independent hand calculations:
    # revenue_growth = (1200 - 1000) / 1000 = 0.20
    # earnings_growth = (180 - 150) / 150 = 0.20
    # gross_margin = 600 / 1200 = 0.50
    # operating_margin = 300 / 1200 = 0.25
    # net_margin = 180 / 1200 = 0.15
    # debt_to_equity = 400 / 1000 = 0.40
    # roe = 180 / 1000 = 0.18
    # asset_turnover = 1200 / 2400 = 0.50
    assert out["revenue_and_earnings"]["revenue_growth"] == 0.2
    assert out["revenue_and_earnings"]["earnings_growth"] == 0.2
    assert out["profitability"]["gross_margin"] == 0.5
    assert out["profitability"]["operating_margin"] == 0.25
    assert out["profitability"]["net_margin"] == 0.15
    assert out["debt_and_stability"]["debt_to_equity"] == 0.4
    assert out["profitability"]["roe"] == 0.18
    assert out["debt_and_stability"]["asset_turnover"] == 0.5
    assert out["valuation_ratios"]["pe_ratio"] == 25.0
    assert out["valuation_ratios"]["pb_ratio"] == 5.0


def test_fundamental_operating_revenue_fallback_and_negative_equity_flag(monkeypatch):
    def fake_profile(ticker, market):
        return {
            "ticker": ticker,
            "symbol": "TEST.NS",
            "market": market,
            "source": "Yahoo Finance (via yfinance)",
            "retrieved_at": datetime.now(timezone.utc),
            "profile": {"name": "Test India", "sector": "Financials", "currency": "INR"},
        }

    def fake_financials(ticker, market):
        return {
            "ticker": ticker,
            "symbol": "TEST.NS",
            "market": market,
            "source": "Yahoo Finance (via yfinance)",
            "retrieved_at": datetime.now(timezone.utc),
            "currency": "INR",
            "income_statement": {
                "periods": ["2025-03-31", "2024-03-31"],
                "rows": [
                    {"item": "Total Revenue", "values": [None, None]},
                    {"item": "Operating Revenue", "values": [550.0, 500.0]},
                    {"item": "Net Income", "values": [55.0, 50.0]},
                ],
            },
            "balance_sheet": {
                "periods": ["2025-03-31", "2024-03-31"],
                "rows": [
                    {"item": "Stockholders Equity", "values": [-100.0, -80.0]},
                    {"item": "Total Debt", "values": [200.0, 180.0]},
                ],
            },
            "cash_flow": {"periods": [], "rows": []},
            "notes": [],
        }

    monkeypatch.setattr(fundamental_agent.market_data, "fetch_profile", fake_profile)
    monkeypatch.setattr(fundamental_agent.market_data, "fetch_financials", fake_financials)

    out = fundamental_agent.analyze_fundamentals("TEST", "NSE")
    assert out["revenue_and_earnings"]["latest_revenue"] == 550.0
    assert out["revenue_and_earnings"]["revenue_growth"] == 0.1
    assert out["profitability"]["net_margin"] == 0.1
    assert any("Negative stockholders' equity" in f for f in out["data_quality_flags"])
