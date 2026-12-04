import pandas as pd
import pytest

from app import fundamentals, market_data
from app.stock_catalog import PROVIDER_SUFFIX
from tests.conftest import fake_fundamentals_raw, login, register

ALL_TYPES = {"price_history", "company_profile", "income_statement", "balance_sheet", "cash_flow"}


# ---------- point 7: supported markets ----------
def test_supported_markets_and_ticker_formats(client, alice):
    body = client.get("/api/market/supported").json()
    by_market = {m["market"]: m for m in body}
    assert set(by_market) == {"NSE", "BSE", "NASDAQ", "NYSE"}
    assert by_market["NSE"]["example_symbol"] == "TCS.NS"
    assert by_market["BSE"]["suffix"] == ".BO"
    assert by_market["NASDAQ"]["suffix"] == "" and by_market["NYSE"]["suffix"] == ""
    assert {k: v["suffix"] for k, v in by_market.items()} == PROVIDER_SUFFIX


@pytest.mark.parametrize(
    "ticker,market,expected_symbol",
    [("TCS", "NSE", "TCS.NS"), ("INFY", "BSE", "INFY.BO"), ("AAPL", "NASDAQ", "AAPL"), ("KO", "NYSE", "KO")],
)
def test_each_market_uses_correct_yahoo_symbol(client, alice, monkeypatch, ticker, market, expected_symbol):
    seen = []
    monkeypatch.setattr(market_data, "_download", lambda s, p: (seen.append(s), pd.DataFrame({
        "Open": [1.0], "High": [2.0], "Low": [0.5], "Close": [1.5], "Volume": [10]},
        index=pd.to_datetime(["2026-11-17"])))[1])
    r = client.get("/api/market/history", params={"ticker": ticker, "market": market, "period": "1M"})
    assert r.status_code == 200
    assert r.json()["provider_symbol"] == expected_symbol
    assert seen == [expected_symbol]


def test_ticker_typed_with_suffix_is_accepted(client, alice):
    r = client.post("/api/watchlist", json={"ticker": "tcs.ns", "market": "NSE"}, headers=alice)
    assert r.status_code == 201 and r.json()["ticker"] == "TCS"
    bad = client.post("/api/watchlist", json={"ticker": "TC S!", "market": "NSE"}, headers=alice)
    assert bad.status_code == 404


# ---------- point 4: company profile + financial statements ----------
def test_fundamentals_returns_profile_and_three_statements(client, alice):
    r = client.get("/api/market/fundamentals", params={"ticker": "TCS", "market": "NSE"})
    assert r.status_code == 200
    body = r.json()
    assert body["profile"]["name"] == "Test Co" and body["profile"]["sector"] == "Technology"
    assert body["profile"]["market_cap"] == 123456789
    inc = body["income_statement"]
    assert inc["periods"] == ["2026-03-31", "2025-03-31"]
    net = next(row for row in inc["rows"] if row["item"] == "Net Income")
    assert net["values"] == [200.0, None]  # NaN becomes null
    assert body["balance_sheet"]["rows"][0]["item"] == "Total Assets"
    assert body["cash_flow"]["rows"][0]["values"] == [300.0, 250.0]
    assert body["unavailable"] == []
    assert {s["section"] for s in body["sources"]} == ALL_TYPES - {"price_history"}


def test_fundamentals_frequency_is_passed_to_provider(client, alice, monkeypatch):
    seen = []
    monkeypatch.setattr(fundamentals, "_fetch_raw", lambda s, f: (seen.append((s, f)), fake_fundamentals_raw())[1])
    assert client.get("/api/market/fundamentals", params={"ticker": "AAPL", "market": "NASDAQ", "frequency": "quarterly"}).status_code == 200
    assert seen == [("AAPL", "quarterly")]
    assert client.get("/api/market/fundamentals", params={"ticker": "AAPL", "market": "NASDAQ", "frequency": "weekly"}).status_code == 422


def test_fundamentals_partial_data_lists_unavailable_sections(client, alice, monkeypatch):
    raw = fake_fundamentals_raw()
    raw["data"]["balance_sheet"] = None
    raw["data"]["cash_flow"] = None
    raw["errors"] = {"cash_flow": "boom"}
    monkeypatch.setattr(fundamentals, "_fetch_raw", lambda s, f: raw)
    body = client.get("/api/market/fundamentals", params={"ticker": "TCS", "market": "NSE"}).json()
    assert body["balance_sheet"] is None and body["cash_flow"] is None and body["income_statement"] is not None
    reasons = {u["section"]: u["reason"] for u in body["unavailable"]}
    assert set(reasons) == {"balance_sheet", "cash_flow"}
    assert "no data" in reasons["balance_sheet"].lower() and "error" in reasons["cash_flow"].lower()


def test_fundamentals_errors(client, alice, monkeypatch):
    assert client.get("/api/market/fundamentals", params={"ticker": "NOPE", "market": "NSE"}).status_code == 404

    nothing = {"data": {k: None for k in ("info", "income_statement", "balance_sheet", "cash_flow")}, "errors": {}}
    monkeypatch.setattr(fundamentals, "_fetch_raw", lambda s, f: nothing)
    assert client.get("/api/market/fundamentals", params={"ticker": "TCS", "market": "NSE"}).status_code == 404

    fundamentals.clear_cache()
    all_err = {"data": nothing["data"], "errors": {k: "429" for k in ("info", "income_statement", "balance_sheet", "cash_flow")}}
    monkeypatch.setattr(fundamentals, "_fetch_raw", lambda s, f: all_err)
    assert client.get("/api/market/fundamentals", params={"ticker": "TCS", "market": "NSE"}).status_code == 502

    def boom(s, f):
        raise RuntimeError("network down")

    fundamentals.clear_cache()
    monkeypatch.setattr(fundamentals, "_fetch_raw", boom)
    assert client.get("/api/market/fundamentals", params={"ticker": "TCS", "market": "NSE"}).status_code == 502


# ---------- point 5: data sources + retrieval timestamps ----------
def test_sources_recorded_once_per_retrieval_with_timestamps(client, alice):
    h1 = client.get("/api/market/history", params={"ticker": "TCS", "market": "NSE", "period": "6M"}).json()
    h2 = client.get("/api/market/history", params={"ticker": "TCS", "market": "NSE", "period": "6M"}).json()
    assert h1["source"]["retrieved_at"] == h2["source"]["retrieved_at"]  # cache keeps the original fetch time
    assert h1["source"]["from_cache"] is False and h2["source"]["from_cache"] is True
    assert "yahoo" in h1["source"]["url"].lower() and h1["source"]["name"].startswith("Yahoo Finance")
    client.get("/api/market/fundamentals", params={"ticker": "TCS", "market": "NSE"})
    client.get("/api/market/fundamentals", params={"ticker": "TCS", "market": "NSE"})

    rows = client.get("/api/sources", params={"ticker": "tcs", "market": "NSE"}).json()
    assert sorted(r["data_type"] for r in rows) == sorted(ALL_TYPES)  # no duplicates from repeat views
    price = next(r for r in rows if r["data_type"] == "price_history")
    assert price["retrieved_at"] and price["publication_time"].startswith("2026-")
    assert price["record_count"] == 30 and price["period"] == "6M"
    assert price["source_url"] == "https://finance.yahoo.com/quote/TCS.NS/history/"


def test_sources_are_private_to_each_user(client):
    register(client, email="alice@gmail.com")
    login(client, email="alice@gmail.com")
    client.get("/api/market/history", params={"ticker": "AAPL", "market": "NASDAQ"})
    assert len(client.get("/api/sources").json()) == 1
    client.post("/api/auth/logout")
    register(client, email="bob@gmail.com", name="Bob Test")
    login(client, email="bob@gmail.com")
    assert client.get("/api/sources").json() == []


# ---------- research workflow now collects real data ----------
def test_research_collects_data_and_records_sources(client, alice):
    task = client.post("/api/research", json={"ticker": "TCS", "market": "NSE"}, headers=alice).json()
    detail = client.get(f"/api/research/{task['task_id']}").json()
    assert detail["status"] == "Completed"
    for text in ("PRICE SUMMARY", "COMPANY PROFILE", "FINANCIAL STATEMENTS", "DATA SOURCES", "Trading days collected: 30"):
        assert text in detail["report"]
    sources = client.get(f"/api/research/{task['task_id']}/sources").json()
    assert {s["data_type"] for s in sources} == ALL_TYPES
    assert all(s["task_id"] == task["task_id"] and s["retrieved_at"] for s in sources)


def test_research_task_sources_are_owner_only(client):
    register(client, email="alice@gmail.com")
    alice_h = login(client, email="alice@gmail.com")
    tid = client.post("/api/research", json={"ticker": "AAPL", "market": "NASDAQ"}, headers=alice_h).json()["task_id"]
    client.post("/api/auth/logout")
    register(client, email="bob@gmail.com", name="Bob Test")
    login(client, email="bob@gmail.com")
    assert client.get(f"/api/research/{tid}/sources").status_code == 404


def test_research_fails_clearly_when_prices_unavailable(client, alice, monkeypatch):
    def boom(s, p):
        raise RuntimeError("rate limited")

    monkeypatch.setattr(market_data, "_download", boom)
    tid = client.post("/api/research", json={"ticker": "TCS", "market": "NSE"}, headers=alice).json()["task_id"]
    detail = client.get(f"/api/research/{tid}").json()
    assert detail["status"] == "Failed" and "Yahoo Finance" in detail["error_message"]


def test_research_completes_with_limitations_when_fundamentals_fail(client, alice, monkeypatch):
    def boom(s, f):
        raise RuntimeError("network down")

    monkeypatch.setattr(fundamentals, "_fetch_raw", boom)
    tid = client.post("/api/research", json={"ticker": "TCS", "market": "NSE"}, headers=alice).json()["task_id"]
    detail = client.get(f"/api/research/{tid}").json()
    assert detail["status"] == "Completed"
    assert "LIMITATIONS" in detail["report"] and "could not be retrieved" in detail["report"]
    types = {s["data_type"] for s in client.get(f"/api/research/{tid}/sources").json()}
    assert types == {"price_history"}
