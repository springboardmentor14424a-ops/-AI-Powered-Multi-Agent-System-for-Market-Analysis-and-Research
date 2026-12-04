"""Pure unit tests for app.analysis (no web server, database or network)."""
import copy
from datetime import date

from app import analysis as a
from app.peer_groups import default_peers
from tests.sample_data import RICH, make_fund

TODAY = date(2026, 11, 27)


def test_ratios_pe_pb_roe_when_data_available():
    r = a.compute_ratios(make_fund(), price=250.0)
    assert r["pe"]["value"] == 25.0 and r["pe"]["basis"] == "Latest price / trailing EPS"
    assert r["pb"]["value"] == 5.1 and r["pb"]["basis"] == "Market cap / shareholders' equity"  # 5000 / 980
    assert r["roe"]["latest_pct"] == 20.41  # 200 / 980
    assert [x["value_pct"] for x in r["roe"]["by_period"]] == [20.41, 21.69, 20.41, 18.75]
    assert r["roa"]["latest_pct"] == 10.0
    assert r["margins"] == {"gross_pct": 50.0, "operating_pct": 25.0, "net_pct": 16.67}


def test_pe_falls_back_to_market_cap_over_net_income():
    fund = make_fund(profile={"market_cap": 5000, "currency": "INR", "financial_currency": "INR"})
    r = a.compute_ratios(fund, price=None)
    assert r["pe"]["value"] == 25.0 and r["pe"]["basis"] == "Market cap / latest annual net income"


def test_ratios_not_calculated_when_data_missing_or_not_meaningful():
    loss = copy.deepcopy(RICH)
    loss["income_statement"]["Net Income"] = [-50, 180, 150, 120]
    loss["income_statement"]["Diluted EPS"] = [-2, 9, 7.5, 6]
    r = a.compute_ratios(make_fund(loss, profile={"market_cap": 5000, "eps": -2.0}), price=250.0)
    assert r["pe"]["value"] is None and "zero or negative" in r["pe"]["reason"]
    assert r["roe"]["latest_pct"] == -5.1

    neg_equity = copy.deepcopy(RICH)
    neg_equity["balance_sheet"]["Stockholders Equity"] = [-10, 830, 735, 640]
    r2 = a.compute_ratios(make_fund(neg_equity), price=250.0)
    assert r2["pb"]["value"] is None and "equity is zero or negative" in r2["pb"]["reason"]
    assert r2["roe"]["latest_pct"] is None and r2["roe"]["reason"]

    empty = a.compute_ratios({"profile": None, "statements": {}, "unavailable": []}, price=None)
    assert empty["pe"]["value"] is None and empty["pb"]["value"] is None and empty["roe"]["latest_pct"] is None


def test_currency_mismatch_skips_valuation_ratios():
    fund = make_fund(profile={"market_cap": 5000, "eps": 10.0, "currency": "USD", "financial_currency": "TWD"})
    r = a.compute_ratios(fund, price=250.0)
    assert r["pe"]["value"] is None and "TWD" in r["pe"]["reason"] and r["pb"]["value"] is None


def test_profitability_range_highly_moderately_not():
    hi = a.analyze_company(make_fund(), 250.0, TODAY)["profitability"]
    assert hi["rating"] == "highly_profitable" and hi["label"] == "Highly profitable"

    mid = copy.deepcopy(RICH)
    mid["income_statement"]["Net Income"] = [80, 70, 60, 50]  # ROE ~8.2%, margin 6.7%
    assert a.analyze_company(make_fund(mid), 250.0, TODAY)["profitability"]["rating"] == "moderately_profitable"

    loss = copy.deepcopy(RICH)
    loss["income_statement"]["Net Income"] = [-30, 180, 150, 120]
    p = a.analyze_company(make_fund(loss), 250.0, TODAY)["profitability"]
    assert p["rating"] == "not_profitable" and p["label"] == "Not profitable"

    tiny = copy.deepcopy(RICH)
    tiny["income_statement"]["Net Income"] = [10, 9, 8, 7]  # positive but ROE ~1%, margin <1%
    assert a.analyze_company(make_fund(tiny), 250.0, TODAY)["profitability"]["rating"] == "not_profitable"

    # only one of ROE / net margin known: never rated "highly" on partial evidence
    no_equity = copy.deepcopy(RICH)
    del no_equity["balance_sheet"]["Stockholders Equity"]
    assert a.analyze_company(make_fund(no_equity), 250.0, TODAY)["profitability"]["rating"] == "moderately_profitable"

    unknown = a.rate_profitability(a.compute_ratios({"profile": None, "statements": {}, "unavailable": []}, None), None)
    assert unknown["rating"] == "unknown"


def test_stability_strong_for_healthy_company():
    s = a.analyze_stability(make_fund())
    assert s["rating"] == "strong" and s["score"] == 2.0
    by_key = {m["key"]: m for m in s["metrics"]}
    assert by_key["debt_to_equity"]["value"] == 0.41 and by_key["debt_to_equity"]["rating"] == "good"
    assert by_key["current_ratio"]["value"] == 1.6
    assert by_key["interest_coverage"]["value"] == 15.0
    assert by_key["net_debt"]["value"] == 250 and by_key["net_debt"]["rating"] is None  # informational only
    assert s["debt_to_equity_trend"] == "Falling"


def test_stability_weak_for_overleveraged_company():
    bad = copy.deepcopy(RICH)
    bad["balance_sheet"]["Total Debt"] = [3000, 2000, 1500, 1000]
    bad["balance_sheet"]["Current Assets"] = [400, 400, 400, 400]
    bad["income_statement"]["Interest Expense"] = [200, 150, 100, 80]
    bad["cash_flow"]["Free Cash Flow"] = [-40, -10, 20, 30]
    s = a.analyze_stability(make_fund(bad))
    assert s["rating"] == "weak" and s["debt_to_equity_trend"] == "Rising"
    by_key = {m["key"]: m for m in s["metrics"]}
    assert by_key["debt_to_equity"]["rating"] == "weak" and by_key["current_ratio"]["rating"] == "weak"
    assert by_key["free_cash_flow"]["rating"] == "weak"


def test_stability_insufficient_data_and_financial_company_caveat():
    s = a.analyze_stability({"profile": {"sector": "Financial Services"}, "statements": {}, "unavailable": []})
    assert s["rating"] == "insufficient_data" and s["label"] == "Not enough data"
    full = a.analyze_stability(make_fund(profile={"sector": "Financial Services"}))
    assert full["caveats"] and "banks" in full["caveats"][0]


def test_debt_free_company_is_rated_on_available_metrics():
    debt_free = copy.deepcopy(RICH)
    debt_free["balance_sheet"]["Total Debt"] = [0, 0, 0, 0]
    del debt_free["income_statement"]["Interest Expense"]
    s = a.analyze_stability(make_fund(debt_free))
    by_key = {m["key"]: m for m in s["metrics"]}
    assert by_key["interest_coverage"]["rating"] == "good" and "no debt" in by_key["interest_coverage"]["comment"]
    assert s["rating"] == "strong"


def test_history_growth_cagr_and_trends():
    h = a.analyze_history(make_fund())
    assert h["periods"][0] == "2026-03-31"
    m = {x["key"]: x for x in h["metrics"]}
    assert m["revenue"]["yoy_pct"] == [9.09, 10.0, 11.11, None]
    assert m["revenue"]["cagr_pct"] == 10.06  # (1200/900)^(1/3) - 1
    assert m["revenue"]["label"] == "Growing" and m["revenue"]["assessment"] == "positive"
    assert m["net_income"]["cagr_pct"] == 18.56
    assert m["net_margin"]["values"] == [16.67, 16.36, 15.0, 13.33] and m["net_margin"]["label"] == "Improving"
    assert m["debt_to_equity"]["label"] == "Falling" and m["debt_to_equity"]["assessment"] == "positive"
    assert any("Revenue is growing" in s for s in h["summary"])


def test_history_declining_and_limited_data():
    dec = copy.deepcopy(RICH)
    dec["income_statement"]["Total Revenue"] = [700, 800, 900, 1000]
    dec["income_statement"]["Net Income"] = [10, 60, 100, 150]
    m = {x["key"]: x for x in a.analyze_history(make_fund(dec))["metrics"]}
    assert m["revenue"]["label"] == "Declining" and m["revenue"]["assessment"] == "negative"
    assert m["net_income"]["label"] == "Declining" and m["net_margin"]["label"] == "Weakening"

    one = a.analyze_history(make_fund(periods=["2026-03-31"], spec={s: {k: v[:1] for k, v in rows.items()} for s, rows in RICH.items()}))
    assert any("Only one annual period" in s for s in one["summary"])
    assert a.analyze_history({"profile": None, "statements": {}, "unavailable": []})["metrics"] == []


def issue_msgs(dq, severity=None):
    return [i["message"] for i in dq["issues"] if severity in (None, i["severity"])]


def test_data_quality_clean_data():
    dq = a.analyze_company(make_fund(), 250.0, TODAY)["data_quality"]
    assert dq["status"] == "good" and dq["counts"] == {"error": 0, "warning": 0, "info": 0}, dq["issues"]


def test_data_quality_detects_missing_values():
    spec = copy.deepcopy(RICH)
    spec["income_statement"]["Net Income"] = [None, 180, 150, 120]
    del spec["balance_sheet"]["Total Debt"]
    fund = make_fund(spec)
    fund["unavailable"] = [{"section": "cash_flow", "reason": "Yahoo Finance has no data for this stock."}]
    dq = a.check_data_quality(fund, a.compute_ratios(fund, None), None, TODAY)
    msgs = issue_msgs(dq)
    assert any("Net income is missing for the latest period" in m for m in msgs)
    assert any("Net income is missing for 2026-03-31" in m for m in msgs)
    assert any("Total debt is missing" in m for m in msgs)
    assert any("Cash flow is unavailable" in m for m in msgs)
    assert any("latest share price" in m for m in msgs)
    assert dq["status"] == "poor" or dq["status"] == "fair"


def test_data_quality_detects_inconsistencies():
    spec = copy.deepcopy(RICH)
    spec["income_statement"]["Gross Profit"] = [1500, 540, 480, 430]  # more than revenue
    spec["balance_sheet"]["Total Liabilities Net Minority Interest"] = [500, 950, 950, 950]  # breaks assets = L + E
    spec["cash_flow"]["Free Cash Flow"] = [50, 160, 140, 120]  # != 260 - 80
    fund = make_fund(spec, profile={**make_fund()["profile"], "currency": "USD", "financial_currency": "INR"})
    dq = a.check_data_quality(fund, a.compute_ratios(fund, 250.0), 250.0, TODAY)
    msgs = issue_msgs(dq)
    assert any("Gross profit is larger than revenue" in m for m in msgs)
    assert any("liabilities plus equity" in m for m in msgs)
    assert any("Free cash flow does not match" in m for m in msgs)
    assert any("quoted in USD" in m for m in msgs)
    assert dq["status"] == "poor" and dq["counts"]["error"] >= 1


def test_data_quality_stale_duplicate_and_mismatched_periods():
    stale = make_fund(periods=["2024-03-31", "2023-03-31", "2022-03-31", "2021-03-31"])
    assert any("over 18 months old" in m for m in issue_msgs(a.check_data_quality(stale, a.compute_ratios(stale, 250.0), 250.0, TODAY)))

    dup = make_fund(periods=["2026-03-31", "2026-03-31", "2024-03-31", "2023-03-31"])
    assert any("Duplicate reporting periods" in m for m in issue_msgs(a.check_data_quality(dup, a.compute_ratios(dup, 250.0), 250.0, TODAY), "error"))

    fund = make_fund()
    fund["statements"]["balance_sheet"]["periods"] = ["2026-06-30", "2025-06-30", "2024-06-30", "2023-06-30"]
    assert any("cover different periods" in m for m in issue_msgs(a.check_data_quality(fund, a.compute_ratios(fund, 250.0), 250.0, TODAY)))

    short = make_fund(periods=["2026-03-31", "2025-03-31"], spec={s: {k: v[:2] for k, v in rows.items()} for s, rows in RICH.items()})
    assert any("Only 2 annual period" in m for m in issue_msgs(a.check_data_quality(short, a.compute_ratios(short, 250.0), 250.0, TODAY), "info"))


def test_reported_vs_calculated_multiples_mismatch():
    fund = make_fund(profile={**make_fund()["profile"], "pe_ratio": 60.0})
    dq = a.check_data_quality(fund, a.compute_ratios(fund, 250.0), 250.0, TODAY)
    assert any("differs from Yahoo's reported P/E" in m for m in issue_msgs(dq))


def peer(**kw):
    base = {"pe": 20.0, "pb": 4.0, "roe_pct": 15.0, "net_margin_pct": 12.0, "debt_to_equity": 0.5, "revenue_growth_pct": 8.0}
    return {**base, **kw}


def test_peer_comparison_positions_and_verdicts():
    target = peer(pe=30.0, pb=4.0, roe_pct=25.0, net_margin_pct=6.0, debt_to_equity=0.2, revenue_growth_pct=None)
    res = a.compare_to_peers(target, [peer(), peer(pe=22.0), peer(pe=18.0)])
    rows = {r["key"]: r for r in res["comparisons"]}
    assert rows["pe"]["position"] == "above" and rows["pe"]["verdict"] == "Trades at a premium to peers." and rows["pe"]["peer_median"] == 20.0
    assert rows["pb"]["position"] == "in_line"
    assert rows["roe_pct"]["verdict"] == "Better than peers."
    assert rows["net_margin_pct"]["verdict"] == "Weaker than peers."
    assert rows["debt_to_equity"]["verdict"] == "Less leveraged than peers."
    assert rows["revenue_growth_pct"]["position"] == "insufficient_data" and "Not available" in rows["revenue_growth_pct"]["verdict"]


def test_peer_comparison_needs_two_peers_with_data():
    res = a.compare_to_peers(peer(), [peer(), peer(pe=None, roe_pct=None)])
    rows = {r["key"]: r for r in res["comparisons"]}
    assert rows["pe"]["position"] == "insufficient_data" and "Fewer than 2 peers" in rows["pe"]["verdict"]
    assert rows["pb"]["position"] == "in_line"
    none = a.compare_to_peers(peer(), [])
    assert none["summary"] == ["There was not enough comparable peer data to draw conclusions."]


def test_company_metrics_and_default_peers():
    m = a.company_metrics(make_fund(), 250.0)
    assert m["pe"] == 25.0 and m["roe_pct"] == 20.41 and m["debt_to_equity"] == 0.41
    assert m["revenue_growth_pct"] == 9.09 and m["profitability"] == "Highly profitable" and m["stability"] == "Strong"
    assert default_peers("TCS", "NSE") == ("IT services (India)", ["INFY", "WIPRO"])
    assert default_peers("AAPL", "NASDAQ", limit=2)[1] == ["MSFT", "GOOGL"]
    assert default_peers("RELIANCE", "NSE") == (None, [])
    assert default_peers("TCS", "NYSE") == (None, [])
