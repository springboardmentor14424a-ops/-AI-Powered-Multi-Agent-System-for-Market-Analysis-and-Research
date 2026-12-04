import pandas as pd
import pytest

from app import market_data


def frame(closes):
    idx = pd.bdate_range("2025-01-01", periods=len(closes))
    return pd.DataFrame({"Open": closes, "High": [c + 1 for c in closes], "Low": [c - 1 for c in closes],
                         "Close": closes, "Volume": [1000] * len(closes)}, index=idx)


UP = [100 + i * 0.5 + (i % 7) * 0.3 for i in range(320)]
DOWN = [400 - i * 0.5 + (i % 7) * 0.3 for i in range(320)]


def use_prices(monkeypatch, closes):
    monkeypatch.setattr(market_data, "_download", lambda s, p: frame(closes))
    market_data.clear_cache()


def get_tech(client, ticker="TCS", market="NSE", period="1Y"):
    return client.get("/api/technical/analysis", params={"ticker": ticker, "market": market, "period": period})


def test_technical_analysis_uptrend(client, alice, monkeypatch):
    use_prices(monkeypatch, UP)
    r = get_tech(client)
    assert r.status_code == 200
    b = r.json()
    assert b["summary"]["label"] == "Upward trend" and b["limitations"] == [] and b["disclaimer"]
    assert len(b["series"]) == 252 and b["indicators"]["sma200"] is not None and b["indicators"]["rsi"] > 55
    assert {c["key"]: c["state"] for c in b["conditions"]}["price_vs_sma50"] == "bullish"
    assert b["volatility"]["annualized_pct"] is not None and b["source"]["section"] == "price_history"
    assert set(b["series"][-1]) >= {"date", "open", "high", "low", "close", "volume", "sma20", "sma50", "sma200", "ema12", "ema26", "rsi", "macd", "signal", "hist"}


def test_technical_period_and_downtrend(client, alice, monkeypatch):
    use_prices(monkeypatch, DOWN)
    b = get_tech(client, period="6M").json()
    assert b["summary"]["label"] == "Downward trend" and len(b["series"]) == 126 and b["period"] == "6M"


def test_technical_short_history_reports_limits(client, alice):
    b = get_tech(client).json()  # default fake history has only 30 days
    assert b["summary"]["label"] == "Not enough data" and b["indicators"]["sma200"] is None
    assert any("200-day" in x for x in b["limitations"])


def test_technical_errors_and_auth(client, monkeypatch):
    assert get_tech(client).status_code == 401


def test_technical_unknown_ticker_and_provider_failures(client, alice, monkeypatch):
    assert get_tech(client, "NOPE").status_code == 404
    assert get_tech(client, period="9Y").status_code == 422

    def boom(s, p):
        raise RuntimeError("rate limited")

    monkeypatch.setattr(market_data, "_download", boom)
    market_data.clear_cache()
    assert get_tech(client).status_code == 502
    monkeypatch.setattr(market_data, "_download", lambda s, p: pd.DataFrame())
    market_data.clear_cache()
    assert get_tech(client).status_code == 404


def test_technical_records_source(client, alice, monkeypatch):
    use_prices(monkeypatch, UP)
    get_tech(client, period="3M")
    rows = client.get("/api/sources", params={"ticker": "TCS", "market": "NSE"}).json()
    price = next(r for r in rows if r["data_type"] == "price_history")
    assert price["period"] == "1Y" and price["record_count"] == 320  # fetched with warm-up history


@pytest.mark.parametrize("period", ["1Y", "6M"])
def test_research_report_contains_technical_section(client, alice, monkeypatch, period):
    use_prices(monkeypatch, UP)
    client.put("/api/preferences", json={"market": "NSE", "analysis_period": period}, headers=alice)
    tid = client.post("/api/research", json={"ticker": "TCS"}, headers=alice).json()["task_id"]
    d = client.get(f"/api/research/{tid}").json()
    assert d["status"] == "Completed"
    for text in ("TECHNICAL ANALYSIS", "Overall: Upward trend", "RSI (14):", "SMA 20/50/200", "Volatility:", "should not be treated as guaranteed predictions"):
        assert text in d["report"], text
