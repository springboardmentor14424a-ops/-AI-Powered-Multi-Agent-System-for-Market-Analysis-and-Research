from types import SimpleNamespace
from unittest.mock import Mock

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.market_data import yahoo


@pytest.fixture
def frame():
    return pd.DataFrame(
        [[11, 12, 9, 10, 5], [10, 13, 8, 12, 0]],
        columns=["Open", "High", "Low", "Close", "Volume"],
        index=pd.DatetimeIndex(["2025-01-03", "2025-01-02"], tz="Asia/Kolkata"),
    )


@pytest.fixture
def provider(monkeypatch, frame):
    instrument = SimpleNamespace(
        history=Mock(return_value=frame),
        history_metadata={"exchangeName": "NSI", "symbol": "ABC.NS", "currency": "INR"},
    )
    factory = Mock(return_value=instrument)
    monkeypatch.setattr(yahoo.yf, "Ticker", factory)
    return factory


def request(market="NSE", ticker="ABC", period="1mo"):
    with TestClient(app) as client:
        return client.get("/api/v1/market-data/history", params=dict(market=market, ticker=ticker, period=period))


@pytest.mark.parametrize("market,ticker,symbol,exchange,currency", [
    ("NSE", "abc", "ABC.NS", "NSI", "INR"),
    ("BSE", "abc.bo", "ABC.BO", "BSE", "INR"),
    ("NASDAQ", "abc", "ABC", "NMS", "USD"),
])
def test_historical_prices(provider, market, ticker, symbol, exchange, currency):
    provider.return_value.history_metadata.update(symbol=symbol, exchangeName=exchange, currency=currency)
    response = request(market, ticker)
    assert response.status_code == 200
    result = response.json()
    provider.assert_called_once_with(symbol)
    assert result["source"] == "Yahoo Finance" and symbol in result["source_url"]
    assert result["retrieved_at"].endswith("Z") and result["currency"] == currency
    assert [bar["date"] for bar in result["bars"]] == ["2025-01-02", "2025-01-03"]
    assert result["bars"][0] == dict(date="2025-01-02", open=10, high=13, low=8, close=12, volume=0)


@pytest.mark.parametrize("market,ticker,period", [
    ("BSE", "ABC.NS", "1mo"), ("NYSE", "ABC", "1mo"), ("NASDAQ", "ABC", "bad"),
])
def test_invalid_query(provider, market, ticker, period):
    assert request(market, ticker, period).status_code == 422
    provider.assert_not_called()


@pytest.mark.parametrize("bad", ["duplicate", "missing", "range", "volume", "infinite"])
def test_invalid_history(provider, frame, bad):
    if bad == "duplicate":
        frame.index = frame.index.repeat(2)[:2]
    elif bad == "missing":
        frame = frame.drop(columns="Open")
    elif bad == "range":
        frame.loc[:, "High"] = 5
    elif bad == "volume":
        frame.loc[:, "Volume"] = -1
    else:
        frame["Close"] = float("inf")
    provider.return_value.history.return_value = frame
    assert request().status_code == 502


def test_unavailable_history(provider, frame):
    provider.return_value.history.return_value = frame.iloc[:0]
    assert request().status_code == 404


def test_wrong_exchange(provider):
    provider.return_value.history_metadata.update(exchangeName="NYQ", symbol="ABC")
    assert request("NASDAQ").status_code == 404


def test_provider_outage(provider):
    provider.return_value.history.side_effect = TimeoutError("internal details")
    response = request()
    assert response.status_code == 502 and "internal details" not in response.text
