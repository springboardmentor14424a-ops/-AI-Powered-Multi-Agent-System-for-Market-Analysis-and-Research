import pandas as pd
import pytest

from app import market_data


def fake_frame():
    idx = pd.to_datetime(["2026-11-12", "2026-11-13", "2026-11-14", "2026-11-17"]).tz_localize("Asia/Kolkata")
    return pd.DataFrame(
        {
            "Open": [100.0, 101.5, float("nan"), 103.0],
            "High": [102.0, 103.0, 104.0, 105.5],
            "Low": [99.0, 100.5, 101.0, 102.0],
            "Close": [101.0, 102.5, 103.0, 104.25],
            "Volume": [1000, 2500.0, 0, float("nan")],
        },
        index=idx,
    )


@pytest.fixture()
def yahoo_prices(monkeypatch):
    monkeypatch.setattr(market_data, "_download", lambda symbol, period: fake_frame())
    market_data.clear_cache()
    yield
    market_data.clear_cache()


def test_dataframe_conversion_skips_incomplete_rows_and_handles_nan_volume():
    rows = market_data.dataframe_to_rows(fake_frame())
    assert [r["date"] for r in rows] == ["2026-11-12", "2026-11-13", "2026-11-17"]  # NaN-open row skipped
    assert rows[0] == {"date": "2026-11-12", "open": 100.0, "high": 102.0, "low": 99.0, "close": 101.0, "volume": 1000}
    assert rows[-1]["volume"] == 0  # NaN volume -> 0


def test_history_endpoint_returns_ohlcv(client, alice, yahoo_prices):
    r = client.get("/api/market/history", params={"ticker": "tcs", "market": "NSE", "period": "1M"})
    assert r.status_code == 200
    body = r.json()
    assert (body["ticker"], body["provider_symbol"], body["period"], body["count"]) == ("TCS", "TCS.NS", "1M", 3)
    assert set(body["data"][0]) == {"date", "open", "high", "low", "close", "volume"}


def test_history_requires_login(client):
    assert client.get("/api/market/history", params={"ticker": "TCS", "market": "NSE"}).status_code == 401


def test_history_validation_and_errors(client, alice, monkeypatch):
    assert client.get("/api/market/history", params={"ticker": "TCS", "market": "NSE", "period": "9Y"}).status_code == 422
    assert client.get("/api/market/history", params={"ticker": "NOPE", "market": "NSE"}).status_code == 404

    market_data.clear_cache()
    monkeypatch.setattr(market_data, "_download", lambda s, p: pd.DataFrame())
    assert client.get("/api/market/history", params={"ticker": "TCS", "market": "NSE"}).status_code == 404

    def boom(s, p):
        raise RuntimeError("rate limited")

    market_data.clear_cache()
    monkeypatch.setattr(market_data, "_download", boom)
    assert client.get("/api/market/history", params={"ticker": "TCS", "market": "NSE"}).status_code == 502
    market_data.clear_cache()
