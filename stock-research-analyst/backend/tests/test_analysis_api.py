import pytest

from app import fundamentals, market_data
from tests.sample_data import rich_raw


@pytest.fixture()
def rich(monkeypatch):
    monkeypatch.setattr(fundamentals, "_fetch_raw", rich_raw)
    fundamentals.clear_cache()


def get_analysis(client, ticker="TCS", market="NSE"):
    return client.get("/api/analysis/fundamental", params={"ticker": ticker, "market": market})


def test_fundamental_analysis_returns_all_sections(client, alice, rich):
    r = get_analysis(client)
    assert r.status_code == 200
    body = r.json()
    price = body["price"]["value"]
    assert price == 130.0  # last close of the fake price history
    assert body["ratios"]["pe"]["value"] == round(price / 10.0, 2)  # price / trailing EPS
    assert body["ratios"]["pb"]["value"] == 5.1 and body["ratios"]["roe"]["latest_pct"] == 20.41
    assert body["profitability"]["label"] == "Highly profitable"
    assert body["stability"]["label"] == "Strong" and body["stability"]["debt_to_equity_trend"] == "Falling"
    assert body["history"]["periods"][0] == "2026-03-31"
    assert any(m["key"] == "revenue" and m["label"] == "Growing" for m in body["history"]["metrics"])
    assert body["currency"] == "INR" and body["note"]
    # data quality: Yahoo's reported P/E (25) differs from price/EPS (13) -> flagged as inconsistent
    assert any("differs from Yahoo's reported P/E" in i["message"] for i in body["data_quality"]["issues"])
    assert {s["section"] for s in body["sources"]} == {"company_profile", "income_statement", "balance_sheet", "cash_flow", "price_history"}


def test_analysis_records_sources(client, alice, rich):
    get_analysis(client)
    types = {r["data_type"] for r in client.get("/api/sources", params={"ticker": "TCS", "market": "NSE"}).json()}
    assert types == {"company_profile", "income_statement", "balance_sheet", "cash_flow", "price_history"}


def test_analysis_without_price_still_works(client, alice, rich, monkeypatch):
    def boom(s, p):
        raise RuntimeError("rate limited")

    monkeypatch.setattr(market_data, "_download", boom)
    body = get_analysis(client).json()
    assert body["price"] is None
    assert body["ratios"]["pe"]["value"] == 25.0 and body["ratios"]["pe"]["basis"] == "Market cap / latest annual net income"
    assert any("latest share price" in i["message"] for i in body["data_quality"]["issues"])


def test_analysis_errors_and_auth(client, rich, monkeypatch):
    assert get_analysis(client).status_code == 401


def test_analysis_unknown_ticker_and_provider_failures(client, alice, monkeypatch):
    assert get_analysis(client, "NOPE").status_code == 404

    def boom(s, f):
        raise RuntimeError("network down")

    monkeypatch.setattr(fundamentals, "_fetch_raw", boom)
    fundamentals.clear_cache()
    assert get_analysis(client).status_code == 502

    nothing = {"data": {k: None for k in ("info", "income_statement", "balance_sheet", "cash_flow")}, "errors": {}}
    monkeypatch.setattr(fundamentals, "_fetch_raw", lambda s, f: nothing)
    fundamentals.clear_cache()
    assert get_analysis(client).status_code == 404


def get_peers(client, ticker="TCS", market="NSE", peers=None):
    params = {"ticker": ticker, "market": market, **({"peers": peers} if peers else {})}
    return client.get("/api/analysis/peers", params=params)


def test_peers_default_group_comparison(client, alice, rich):
    body = get_peers(client).json()
    assert body["peer_group"] == "IT services (India)"
    assert [p["ticker"] for p in body["peers"]] == ["INFY", "WIPRO"] and all(p["available"] for p in body["peers"])
    assert body["target"]["metrics"]["roe_pct"] == 20.41
    rows = {c["key"]: c for c in body["comparisons"]}
    assert rows["roe_pct"]["position"] == "in_line" and rows["roe_pct"]["peers_with_data"] == 2  # same fake data everywhere
    assert body["note"] is None and body["skipped"] == []


def test_peers_manual_selection_and_skipped(client, alice, rich):
    body = get_peers(client, peers="infy, tcs.ns, NOPE, AAPL").json()
    assert [p["ticker"] for p in body["peers"]] == ["INFY"]  # the company itself is dropped silently
    assert {s["ticker"] for s in body["skipped"]} == {"NOPE", "AAPL"}  # unknown or not on the same market
    assert all(c["position"] == "insufficient_data" for c in body["comparisons"])  # only 1 peer


def test_peers_no_default_group(client, alice, rich):
    body = get_peers(client, "RELIANCE", "NSE").json()
    assert body["peers"] == [] and "No default peer group" in body["note"]


def test_peers_one_peer_data_missing(client, alice, monkeypatch):
    def selective(symbol, frequency):
        if symbol == "INFY.NS":
            raise RuntimeError("blocked")
        return rich_raw(symbol, frequency)

    monkeypatch.setattr(fundamentals, "_fetch_raw", selective)
    fundamentals.clear_cache()
    body = get_peers(client).json()
    infy = next(p for p in body["peers"] if p["ticker"] == "INFY")
    assert infy["available"] is False and "Could not retrieve" in infy["reason"]
    assert next(p for p in body["peers"] if p["ticker"] == "WIPRO")["available"] is True
    assert all(c["position"] == "insufficient_data" for c in body["comparisons"])  # needs 2 peers with data


def test_research_report_contains_analysis_sections(client, alice, rich):
    tid = client.post("/api/research", json={"ticker": "TCS", "market": "NSE"}, headers=alice).json()["task_id"]
    detail = client.get(f"/api/research/{tid}").json()
    assert detail["status"] == "Completed"
    for text in ("FINANCIAL RATIOS", "P/E:", "ROE: 20.41%", "PROFITABILITY: Highly profitable",
                 "FINANCIAL STABILITY: Strong", "HISTORICAL PERFORMANCE", "DATA QUALITY:"):
        assert text in detail["report"], text
