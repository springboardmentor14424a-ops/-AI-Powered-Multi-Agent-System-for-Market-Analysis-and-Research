from unittest.mock import Mock

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from yfinance.exceptions import YFRateLimitError

from app.main import app
from app.market_data import yahoo_company


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


@pytest.fixture
def search(monkeypatch):
    quotes = [
        dict(symbol=symbol, exchange=exchange, quoteType=kind, longname="Reliance Industries Limited")
        for symbol, exchange, kind in [
            ("RELIANCE.NS", "NSI", "EQUITY"), ("RELIANCE.BO", "BSE", "EQUITY"),
            ("RELIANCE.NS", "NSI", "EQUITY"), ("WRONG.NS", "BSE", "EQUITY"),
            ("OTHER", "NYQ", "EQUITY"), ("ETF", "NMS", "ETF"),
        ]
    ]
    quotes.append(dict(symbol="AAPL", exchange="NMS", quoteType="EQUITY", shortname="Apple Inc."))
    search = Mock()
    search.return_value.response = {"quotes": quotes}
    search.return_value.quotes = quotes
    monkeypatch.setattr(yahoo_company.yf, "Search", search)
    return search


@pytest.mark.parametrize("query,market,expected", [
    ("Reliance Industries Limited", None, ["RELIANCE.NS", "RELIANCE.BO"]),
    ("industr", None, ["RELIANCE.NS", "RELIANCE.BO"]),
    ("RELI", "BSE", ["RELIANCE.BO"]), ("reliance.ns", None, ["RELIANCE.NS"]),
    ("aap", None, ["AAPL"]), ("AAPL", "NASDAQ", ["AAPL"]), ("unknown", None, []),
])
def test_search(client, search, query, market, expected):
    params = {"q": query}
    if market:
        params["market"] = market
    response = client.get("/api/v1/market-data/search", params=params)
    assert response.status_code == 200
    data = response.json()
    assert data["retrieved_at"].endswith("Z")
    assert [row["provider_symbol"] for row in data["results"]] == expected
    for row in data["results"]:
        assert row["company_name"] and row["exchange"] and row["ticker"] in row["provider_symbol"]


def test_confirms_omitted_indian_cross_listing(client, search):
    rows = search.return_value.quotes
    search.side_effect = [
        Mock(response={"quotes": [row]}, quotes=[row]) for row in (rows[0], rows[1])
    ]
    result = client.get("/api/v1/market-data/search?q=Reliance&market=BSE")
    assert result.status_code == 200
    assert [item["provider_symbol"] for item in result.json()["results"]] == ["RELIANCE.BO"]
    assert search.call_args.args == ("RELIANCE.BO",)


@pytest.fixture
def instrument(monkeypatch):
    instrument = Mock()
    instrument.get_info.return_value = dict(symbol="ABC.NS", exchange="NSI", quoteType="EQUITY",
                                            longName="ABC Ltd", currency="INR", marketCap=0)
    monkeypatch.setattr(yahoo_company.yf, "Ticker", Mock(return_value=instrument))
    return instrument


def get(client, path, **params):
    return client.get("/api/v1/market-data/" + path, params={"market": "NSE", "ticker": "ABC", **params})


def test_profile(client, instrument):
    response = get(client, "profile")
    assert response.status_code == 200
    data = response.json()
    assert (data["company_name"], data["market_cap"], data["currency"]) == ("ABC Ltd", 0, "INR")
    assert data["sector"] is None and data["website"] is None
    assert data["source_url"].endswith("ABC.NS/profile/") and data["retrieved_at"].endswith("Z")


@pytest.mark.parametrize("statement,method", [
    ("income", "get_income_stmt"), ("balance-sheet", "get_balance_sheet"), ("cash-flow", "get_cash_flow"),
])
@pytest.mark.parametrize("frequency", ["annual", "quarterly"])
def test_statement(client, instrument, statement, method, frequency):
    instrument.get_info.return_value["financialCurrency"] = "USD"
    fetch = getattr(instrument, method)
    fetch.return_value = pd.DataFrame(
        [[1.5, 0], [-10, float("nan")]], index=["ItemA", "ItemB"],
        columns=pd.to_datetime(["2024-03-31", "2025-03-31"]),
    )
    response = get(client, "statements", statement=statement, frequency=frequency)
    assert response.status_code == 200
    data = response.json()
    assert data["frequency"] == frequency and data["currency"] == "USD"
    assert data["periods"] == [
        {"period_end": "2025-03-31", "values": {"ItemA": 0, "ItemB": None}},
        {"period_end": "2024-03-31", "values": {"ItemA": 1.5, "ItemB": -10}},
    ]
    assert data["retrieved_at"].endswith("Z") and "ABC.NS/" in data["source_url"]
    fetch.assert_called_once_with(freq="yearly" if frequency == "annual" else frequency)


def test_unavailable_statement_and_currency(client, instrument):
    instrument.get_income_stmt.return_value = pd.DataFrame()
    data = get(client, "statements", statement="income").json()
    assert data["currency"] is None and data["periods"] == []


def test_invalid_or_unconfirmed_ticker(client, instrument):
    assert get(client, "profile", ticker="ABC.BO").status_code == 422
    instrument.get_info.assert_not_called()
    instrument.get_info.return_value["exchange"] = "NYQ"
    assert get(client, "profile").status_code == 404


def test_provider_failures(client, instrument, search):
    search.side_effect = TimeoutError()
    assert client.get("/api/v1/market-data/search?q=ABC").status_code == 502
    instrument.get_income_stmt.side_effect = YFRateLimitError()
    assert get(client, "statements", statement="income").status_code == 429
