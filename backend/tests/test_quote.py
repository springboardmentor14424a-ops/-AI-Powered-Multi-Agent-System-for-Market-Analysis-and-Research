from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd
from fastapi.testclient import TestClient

from app import main
from app.main import app
from app.market_data import fetch_stock_quote

client = TestClient(app)


def _daily_history(rows: int = 25) -> pd.DataFrame:
    end = datetime(2025, 1, 31, tzinfo=timezone.utc)
    dates = [end - timedelta(days=rows - index - 1) for index in range(rows)]
    return pd.DataFrame(
        {
            "Open": [100.0 + index for index in range(rows)],
            "High": [102.0 + index for index in range(rows)],
            "Low": [99.0 + index for index in range(rows)],
            "Close": [101.0 + index for index in range(rows)],
            "Volume": [10 + index for index in range(rows)],
        },
        index=pd.DatetimeIndex(dates),
    )


class FakeTicker:
    def __init__(self, _ticker: str, info: dict, history: pd.DataFrame):
        self.info = info
        self.history_data = history

    def get_info(self):
        return self.info

    def history(self, period, auto_adjust):
        assert period == "1y"
        assert auto_adjust is False
        return self.history_data


def test_quote_uses_provider_values_and_calculates_20_session_volume(monkeypatch):
    info = {
        "shortName": "Example Corp",
        "exchangeName": "Nasdaq",
        "sector": "Technology",
        "industry": "Software",
        "currency": "USD",
        "marketState": "REGULAR",
        "currentPrice": 126.0,
        "regularMarketChange": 1.0,
        "regularMarketPreviousClose": 125.0,
        "regularMarketOpen": 124.0,
        "regularMarketDayHigh": 127.0,
        "regularMarketDayLow": 123.0,
        "regularMarketVolume": 30,
        "fiftyTwoWeekHigh": 150.0,
        "fiftyTwoWeekLow": 80.0,
        "marketCap": 1_000_000_000,
        "beta": 1.2,
    }
    monkeypatch.setattr("app.market_data.yf.Ticker", lambda ticker: FakeTicker(ticker, info, _daily_history()))

    result = fetch_stock_quote("EXMP", "US")

    assert result.ticker == "EXMP"
    assert result.last_price == 126.0
    assert result.day_change_percent == 0.8
    assert result.average_volume_20d == 24.5
    assert result.volume_vs_average_percent == (30 / 24.5 - 1) * 100
    assert result.fifty_two_week_position_percent == 65.71428571428571
    assert result.market_status == "Open"
    assert not result.data_quality.field_reasons
    assert result.data_quality.cleaning_actions


def test_quote_reports_missing_values_without_fabricating_them(monkeypatch):
    monkeypatch.setattr("app.market_data.yf.Ticker", lambda ticker: FakeTicker(ticker, {}, pd.DataFrame()))

    result = fetch_stock_quote("EXMP", "US")

    assert result.last_price is None
    assert result.average_volume_20d is None
    assert result.fifty_two_week_high is None
    assert result.data_quality.status == "warnings"
    assert "last_price" in result.data_quality.field_reasons
    assert "average_volume_20d" in result.data_quality.field_reasons


def test_quote_excludes_open_partial_candle_from_daily_volume_average(monkeypatch):
    end = datetime.now(ZoneInfo("America/New_York"))
    history = _daily_history(21)
    history.index = pd.date_range(end=end, periods=21, freq="D")
    info = {"marketState": "REGULAR", "regularMarketVolume": 500}
    monkeypatch.setattr("app.market_data.yf.Ticker", lambda ticker: FakeTicker(ticker, info, history))

    result = fetch_stock_quote("EXMP", "US")

    assert result.average_volume_20d == 19.5
    assert any("live volume may be partial" in issue for issue in result.data_quality.issues)


def test_quote_endpoint_requires_authentication():
    response = client.get("/api/stocks/EXMP/quote?market=US")

    assert response.status_code == 401


def test_quote_endpoint_returns_typed_provider_response(monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, main.current_user, lambda: object())
    monkeypatch.setattr(main, "fetch_stock_quote", lambda ticker, market: fetch_stock_quote(ticker, market))
    monkeypatch.setattr(
        "app.market_data.yf.Ticker",
        lambda ticker: FakeTicker(ticker, {"shortName": "Example Corp"}, _daily_history()),
    )

    response = client.get("/api/stocks/EXMP/quote?market=US")

    assert response.status_code == 200
    assert response.json()["ticker"] == "EXMP"
    assert response.json()["data_quality"]["status"] == "warnings"
