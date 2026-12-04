"""Fundamental analysis (Module 3): financial ratios, profitability range, debt and financial
stability, historical performance comparison, peer comparison and data-quality checks.

Everything here is pure (no network, no database): it works on the structure returned by
`fundamentals.get_fundamentals` and never invents numbers. When the data needed for a figure is
missing, the figure is None and a `reason` explains why, so the rest of the analysis still runs.
"""
import math
import statistics
from datetime import date, datetime

# metric -> candidate Yahoo line-item names (first one with data wins)
ALIASES = {
    "revenue": ["Total Revenue", "Operating Revenue"],
    "gross_profit": ["Gross Profit"],
    "operating_income": ["Operating Income", "EBIT"],
    "net_income": ["Net Income", "Net Income Common Stockholders"],
    "interest_expense": ["Interest Expense", "Interest Expense Non Operating"],
    "eps": ["Diluted EPS", "Basic EPS"],
    "total_assets": ["Total Assets"],
    "total_liabilities": ["Total Liabilities Net Minority Interest"],
    "equity": ["Stockholders Equity", "Common Stock Equity"],
    "total_equity_gross": ["Total Equity Gross Minority Interest"],
    "total_debt": ["Total Debt"],
    "current_assets": ["Current Assets", "Total Current Assets"],
    "current_liabilities": ["Current Liabilities", "Total Current Liabilities"],
    "cash": ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"],
    "operating_cash_flow": ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"],
    "free_cash_flow": ["Free Cash Flow"],
    "capex": ["Capital Expenditure"],
}
SECTION_OF = {
    **{k: "income_statement" for k in ("revenue", "gross_profit", "operating_income", "net_income", "interest_expense", "eps")},
    **{k: "balance_sheet" for k in ("total_assets", "total_liabilities", "equity", "total_equity_gross", "total_debt",
                                    "current_assets", "current_liabilities", "cash")},
    **{k: "cash_flow" for k in ("operating_cash_flow", "free_cash_flow", "capex")},
}
LABELS = {
    "revenue": "Revenue", "gross_profit": "Gross profit", "operating_income": "Operating income",
    "net_income": "Net income", "interest_expense": "Interest expense", "eps": "EPS (diluted)",
    "total_assets": "Total assets", "total_liabilities": "Total liabilities", "equity": "Shareholders' equity",
    "total_equity_gross": "Total equity (incl. minority)", "total_debt": "Total debt",
    "current_assets": "Current assets", "current_liabilities": "Current liabilities", "cash": "Cash",
    "operating_cash_flow": "Operating cash flow", "free_cash_flow": "Free cash flow", "capex": "Capital expenditure",
}


# ---------------------------------------------------------------- helpers
def _r(x, n: int = 2):
    return None if x is None else round(x, n)


def _div(a, b):
    if a is None or b is None or b == 0:
        return None
    return a / b


def periods_of(fund: dict, section: str) -> list[str]:
    st = (fund.get("statements") or {}).get(section)
    return list(st["periods"]) if st else []


def _items(fund: dict, section: str) -> dict[str, list]:
    st = (fund.get("statements") or {}).get(section)
    return {r["item"]: r["values"] for r in st["rows"]} if st else {}


def by_period(fund: dict, key: str) -> dict[str, float | None]:
    """{period: value} for one metric (first alias that has any data), or {} if not reported."""
    section = SECTION_OF[key]
    periods, items = periods_of(fund, section), _items(fund, section)
    for alias in ALIASES[key]:
        vals = items.get(alias)
        if vals and any(v is not None for v in vals):
            return dict(zip(periods, vals))
    return {}


def latest(fund: dict, key: str):
    """Value in the statement's most recent period (None if not reported there)."""
    periods = periods_of(fund, SECTION_OF[key])
    return by_period(fund, key).get(periods[0]) if periods else None


def aligned(fund: dict, key: str, periods: list[str]) -> list:
    bp = by_period(fund, key)
    return [bp.get(p) for p in periods]


def currency_mismatch(profile: dict | None):
    p = profile or {}
    trading, reporting = p.get("currency"), p.get("financial_currency")
    if trading and reporting and str(trading).upper() != str(reporting).upper():
        return str(trading).upper(), str(reporting).upper()
    return None


def is_financial_company(profile: dict | None) -> bool:
    return "financial" in str((profile or {}).get("sector") or "").lower()


# ---------------------------------------------------------------- ratios (P/E, P/B, ROE ...)
def _pe(profile, price, ni_latest, mismatch) -> dict:
    out = {"value": None, "basis": None, "reported": _r(profile.get("pe_ratio")), "reason": None}
    eps, mcap = profile.get("eps"), profile.get("market_cap")
    if mismatch:
        out["reason"] = f"Trading currency ({mismatch[0]}) differs from reporting currency ({mismatch[1]}), so P/E was not calculated."
    elif price is not None and eps is not None and eps > 0:
        out.update(value=_r(price / eps), basis="Latest price / trailing EPS")
    elif mcap and ni_latest is not None and ni_latest > 0:
        out.update(value=_r(mcap / ni_latest), basis="Market cap / latest annual net income")
    elif (eps is not None and eps <= 0) or (ni_latest is not None and ni_latest <= 0):
        out["reason"] = "Earnings are zero or negative, so P/E is not meaningful."
    else:
        out["reason"] = "Price or earnings data is not available."
    return out


def _pb(profile, equity_latest, mismatch) -> dict:
    out = {"value": None, "basis": None, "reported": _r(profile.get("price_to_book")), "reason": None}
    mcap = profile.get("market_cap")
    if mismatch:
        out["reason"] = f"Trading currency ({mismatch[0]}) differs from reporting currency ({mismatch[1]}), so P/B was not calculated."
    elif mcap and equity_latest is not None and equity_latest > 0:
        out.update(value=_r(mcap / equity_latest), basis="Market cap / shareholders' equity")
    elif equity_latest is not None and equity_latest <= 0:
        out["reason"] = "Shareholders' equity is zero or negative, so P/B is not meaningful."
    else:
        out["reason"] = "Market cap or equity data is not available."
    return out


def _return_ratio(numerator: dict, denominator: dict, periods: list[str], what: str) -> dict:
    series = []
    for p in periods:
        n, d = numerator.get(p), denominator.get(p)
        series.append({"period": p, "value_pct": _r(n / d * 100) if n is not None and d is not None and d > 0 else None})
    latest_pct = series[0]["value_pct"] if series else None
    reason = None
    if latest_pct is None:
        reason = f"{what} is not available or not meaningful for the latest period."
    return {"latest_pct": latest_pct, "by_period": series, "reason": reason}


def compute_ratios(fund: dict, price: float | None) -> dict:
    profile = fund.get("profile") or {}
    mismatch = currency_mismatch(profile)
    inc_periods = periods_of(fund, "income_statement")
    ni_latest, eq_latest, rev_latest = latest(fund, "net_income"), latest(fund, "equity"), latest(fund, "revenue")
    ni, eq, ta = by_period(fund, "net_income"), by_period(fund, "equity"), by_period(fund, "total_assets")

    def margin(key):
        v = _div(latest(fund, key), rev_latest)
        return _r(v * 100) if v is not None else None

    return {
        "pe": _pe(profile, price, ni_latest, mismatch),
        "pb": _pb(profile, eq_latest, mismatch),
        "roe": _return_ratio(ni, eq, inc_periods, "ROE (needs net income and positive equity)"),
        "roa": _return_ratio(ni, ta, inc_periods, "ROA (needs net income and total assets)"),
        "margins": {
            "gross_pct": margin("gross_profit"),
            "operating_pct": margin("operating_income"),
            "net_pct": margin("net_income"),
        },
    }


PROFITABILITY_LABELS = {
    "highly_profitable": "Highly profitable",
    "moderately_profitable": "Moderately profitable",
    "not_profitable": "Not profitable",
    "unknown": "Not enough data",
}


def rate_profitability(ratios: dict, ni_latest) -> dict:
    """Highly / moderately / not profitable from ROE and net margin."""
    roe, nm = ratios["roe"]["latest_pct"], ratios["margins"]["net_pct"]
    known = [v for v in (roe, nm) if v is not None]
    note = ("Highly profitable: ROE >= 15% and net margin >= 10%. Moderately profitable: ROE >= 8% or net margin >= 5%. "
            "Otherwise not profitable.")
    if not known and ni_latest is None:
        return {"rating": "unknown", "label": PROFITABILITY_LABELS["unknown"],
                "reason": "ROE, net margin and net income are not available.", "roe_pct": roe, "net_margin_pct": nm, "criteria": note}
    if (ni_latest is not None and ni_latest <= 0) or any(v <= 0 for v in known):
        rating, why = "not_profitable", "The company reported a net loss or zero return in its latest year."
    elif not known:
        rating, why = "unknown", "Not enough data to size profitability."
    elif roe is not None and nm is not None and roe >= 15 and nm >= 10:
        rating, why = "highly_profitable", "Returns on equity and margins are both strong."
    elif (roe is not None and roe >= 8) or (nm is not None and nm >= 5):
        rating, why = "moderately_profitable", "Profitable, but returns or margins are below the 'high' thresholds."
    else:
        rating, why = "not_profitable", "Profits are very small relative to equity and sales."
    parts = []
    if roe is not None:
        parts.append(f"ROE {roe:.1f}%")
    if nm is not None:
        parts.append(f"net margin {nm:.1f}%")
    return {"rating": rating, "label": PROFITABILITY_LABELS[rating],
            "reason": f"{why} ({' and '.join(parts)})" if parts else why,
            "roe_pct": roe, "net_margin_pct": nm, "criteria": note}


# ---------------------------------------------------------------- debt and financial stability
def _score(value, good, ok, higher_is_better=True) -> int:
    if higher_is_better:
        return 2 if value >= good else 1 if value >= ok else 0
    return 2 if value < good else 1 if value < ok else 0


RATING_OF = {2: "good", 1: "fair", 0: "weak"}
STABILITY_LABELS = {"strong": "Strong", "moderate": "Moderate", "weak": "Weak", "insufficient_data": "Not enough data"}


def analyze_stability(fund: dict) -> dict:
    profile = fund.get("profile") or {}
    debt, equity, assets = latest(fund, "total_debt"), latest(fund, "equity"), latest(fund, "total_assets")
    cur_a, cur_l = latest(fund, "current_assets"), latest(fund, "current_liabilities")
    op_inc, interest, cash = latest(fund, "operating_income"), latest(fund, "interest_expense"), latest(fund, "cash")
    metrics, scores, caveats = [], [], []

    def add(key, label, value, formula, comment, score=None):
        metrics.append({"key": key, "label": label, "value": _r(value), "formula": formula,
                        "rating": RATING_OF.get(score), "comment": comment})
        if score is not None:
            scores.append(score)

    # debt-to-equity
    if debt is not None and equity is not None:
        if equity <= 0:
            add("debt_to_equity", "Debt-to-equity", None, "Total debt / shareholders' equity",
                "Shareholders' equity is zero or negative, which is a serious warning sign.", 0)
        else:
            de = debt / equity
            note = "low borrowing" if de < 0.5 else "moderate borrowing" if de < 1.5 else "heavy borrowing"
            add("debt_to_equity", "Debt-to-equity", de, "Total debt / shareholders' equity",
                f"Debt is {de:.2f}x equity ({note}).", _score(de, 0.5, 1.5, higher_is_better=False))
    else:
        add("debt_to_equity", "Debt-to-equity", None, "Total debt / shareholders' equity", "Total debt or equity is not available.")

    # current ratio
    cr = _div(cur_a, cur_l)
    if cr is not None:
        note = "comfortable liquidity" if cr >= 1.5 else "adequate liquidity" if cr >= 1 else "short-term bills exceed liquid assets"
        add("current_ratio", "Current ratio", cr, "Current assets / current liabilities", f"{cr:.2f} ({note}).", _score(cr, 1.5, 1.0))
    else:
        add("current_ratio", "Current ratio", None, "Current assets / current liabilities", "Current assets or liabilities are not available.")

    # interest coverage
    if op_inc is not None and interest is not None and abs(interest) > 0:
        ic = op_inc / abs(interest)
        note = "profits cover interest easily" if ic >= 6 else "interest is covered" if ic >= 2.5 else "interest burden is high"
        add("interest_coverage", "Interest coverage", ic, "Operating income / interest expense", f"{ic:.1f}x ({note}).", _score(ic, 6, 2.5))
    elif debt == 0:
        add("interest_coverage", "Interest coverage", None, "Operating income / interest expense", "The company reports no debt, so there is no interest burden.", 2)
    else:
        add("interest_coverage", "Interest coverage", None, "Operating income / interest expense", "Operating income or interest expense is not available.")

    # net debt
    if debt is not None and cash is not None:
        nd = debt - cash
        add("net_debt", "Net debt", nd, "Total debt - cash",
            "The company holds more cash than debt (net cash)." if nd <= 0 else "Debt exceeds cash on hand.")
    else:
        add("net_debt", "Net debt", None, "Total debt - cash", "Total debt or cash is not available.")

    # debt to assets (informational)
    dta = _div(debt, assets)
    add("debt_to_assets", "Debt-to-assets", dta, "Total debt / total assets",
        f"{dta * 100:.0f}% of assets are financed by debt." if dta is not None else "Total debt or assets are not available.")

    # free cash flow
    fcf_by = by_period(fund, "free_cash_flow")
    fcf_vals = [v for v in fcf_by.values() if v is not None]
    fcf_latest = latest(fund, "free_cash_flow")
    if fcf_latest is not None and fcf_vals:
        positive = sum(1 for v in fcf_vals if v > 0)
        score = 2 if positive == len(fcf_vals) and fcf_latest > 0 else 1 if fcf_latest > 0 else 0
        add("free_cash_flow", "Free cash flow (latest)", fcf_latest, "Operating cash flow - capital expenditure",
            f"Positive in {positive} of {len(fcf_vals)} reported years.", score)
    else:
        add("free_cash_flow", "Free cash flow (latest)", None, "Operating cash flow - capital expenditure", "Free cash flow is not available.")

    # trend of debt-to-equity
    bs_periods = periods_of(fund, "balance_sheet")
    debt_bp, eq_bp = by_period(fund, "total_debt"), by_period(fund, "equity")
    de_series = [_div(debt_bp.get(p), eq_bp.get(p)) if (eq_bp.get(p) or 0) > 0 else None for p in bs_periods]
    known = [v for v in de_series if v is not None]
    trend = None
    if len(known) >= 2:
        delta = known[0] - known[-1]  # latest minus oldest
        trend = "Rising" if delta > 0.1 else "Falling" if delta < -0.1 else "Stable"

    if is_financial_company(profile):
        caveats.append("Debt and liquidity ratios are not very meaningful for banks and other financial companies, because borrowing is part of their business.")

    if len(scores) < 2:
        rating, avg = "insufficient_data", None
    else:
        avg = sum(scores) / len(scores)
        rating = "strong" if avg >= 1.5 else "moderate" if avg >= 0.8 else "weak"

    findings = [f"{m['label']}: {m['comment']}" for m in metrics if m["rating"] in ("good", "weak")]
    if trend:
        findings.append(f"Debt-to-equity has been {trend.lower()} over the available years.")
    if rating == "insufficient_data":
        findings = ["Too little balance sheet and cash flow data was available to rate financial stability."]
    return {"rating": rating, "label": STABILITY_LABELS[rating], "score": _r(avg), "metrics": metrics,
            "debt_to_equity_trend": trend, "findings": findings, "caveats": caveats,
            "criteria": "Rated from debt-to-equity, current ratio, interest coverage and free cash flow (2 = good, 1 = fair, 0 = weak): average >= 1.5 is strong, >= 0.8 is moderate, below is weak."}


# ---------------------------------------------------------------- historical performance
def _yoy(values: list) -> list:
    out = []
    for i, v in enumerate(values):
        prev = values[i + 1] if i + 1 < len(values) else None
        out.append(_r((v / prev - 1) * 100) if v is not None and prev is not None and prev > 0 else None)
    return out


def _cagr(values: list):
    idx = [i for i, v in enumerate(values) if v is not None and v > 0]
    if len(idx) < 2:
        return None
    n = idx[-1] - idx[0]
    return _r(((values[idx[0]] / values[idx[-1]]) ** (1 / n) - 1) * 100) if n > 0 else None


HISTORY_METRICS = [
    ("revenue", "Revenue", "amount"), ("gross_profit", "Gross profit", "amount"),
    ("operating_income", "Operating income", "amount"), ("net_income", "Net income", "amount"),
    ("eps", "EPS (diluted)", "amount"), ("operating_cash_flow", "Operating cash flow", "amount"),
    ("free_cash_flow", "Free cash flow", "amount"),
]
TREND_WORDS = {"amount": ("Growing", "Declining", "Stable"), "percent": ("Improving", "Weakening", "Stable"),
               "ratio": ("Rising", "Falling", "Stable")}


def _trend(kind: str, values: list, cagr, yoy: list) -> dict:
    up_w, down_w, flat_w = TREND_WORDS[kind]
    known = [v for v in values if v is not None]
    if kind == "amount":
        signal = cagr if cagr is not None else next((y for y in yoy if y is not None), None)
        direction = None if signal is None else "up" if signal >= 5 else "down" if signal <= -5 else "flat"
    else:  # percent points or ratio change, latest minus oldest
        if len(known) < 2:
            direction = None
        else:
            delta = known[0] - known[-1]
            thr = 1.0 if kind == "percent" else 0.1
            direction = "up" if delta >= thr else "down" if delta <= -thr else "flat"
    if direction is None:
        return {"direction": None, "label": "n/a", "assessment": "neutral"}
    label = {"up": up_w, "down": down_w, "flat": flat_w}[direction]
    good_up = kind != "ratio"  # a rising debt-to-equity is a negative
    assessment = "neutral" if direction == "flat" else "positive" if (direction == "up") == good_up else "negative"
    return {"direction": direction, "label": label, "assessment": assessment}


def analyze_history(fund: dict) -> dict:
    periods = periods_of(fund, "income_statement") or periods_of(fund, "balance_sheet")
    if not periods:
        return {"periods": [], "metrics": [], "summary": ["No annual financial statements were available for a historical comparison."]}

    rows = []

    def add(key, label, kind, values):
        if all(v is None for v in values):
            return
        yoy = _yoy(values) if kind == "amount" else [None] * len(values)
        cagr = _cagr(values) if kind == "amount" else None
        rows.append({"key": key, "label": label, "kind": kind, "values": [_r(v, 4) for v in values],
                     "yoy_pct": yoy, "cagr_pct": cagr, **_trend(kind, values, cagr, yoy)})

    for key, label, kind in HISTORY_METRICS:
        add(key, label, kind, aligned(fund, key, periods))
    rev, ni, op = aligned(fund, "revenue", periods), aligned(fund, "net_income", periods), aligned(fund, "operating_income", periods)
    eq, debt = aligned(fund, "equity", periods), aligned(fund, "total_debt", periods)
    add("net_margin", "Net margin (%)", "percent", [_r(_div(n, r) * 100) if _div(n, r) is not None else None for n, r in zip(ni, rev)])
    add("operating_margin", "Operating margin (%)", "percent", [_r(_div(o, r) * 100) if _div(o, r) is not None else None for o, r in zip(op, rev)])
    add("roe", "ROE (%)", "percent", [_r(n / e * 100) if n is not None and e is not None and e > 0 else None for n, e in zip(ni, eq)])
    add("debt_to_equity", "Debt-to-equity", "ratio", [_r(d / e) if d is not None and e is not None and e > 0 else None for d, e in zip(debt, eq)])

    summary = []
    if len(periods) < 2:
        summary.append("Only one annual period is available, so trends cannot be calculated.")
    by_key = {r["key"]: r for r in rows}
    n_years = len(periods) - 1
    for key, noun in (("revenue", "Revenue"), ("net_income", "Net income"), ("free_cash_flow", "Free cash flow")):
        r = by_key.get(key)
        if not r or r["direction"] is None:
            continue
        yoy_latest = r["yoy_pct"][0]
        if r["cagr_pct"] is not None:
            text = f"{noun} is {r['label'].lower()}: {r['cagr_pct']:+.1f}% a year over {n_years} years"
        else:
            text = f"{noun} is {r['label'].lower()}"
        summary.append(text + (f" (latest year {yoy_latest:+.1f}%)." if yoy_latest is not None else "."))
    for key, noun in (("net_margin", "Net margin"), ("roe", "ROE")):
        r = by_key.get(key)
        known = [v for v in (r or {}).get("values", []) if v is not None]
        if r and r["direction"] is not None and len(known) >= 2:
            summary.append(f"{noun} is {r['label'].lower()}: {known[-1]:.1f}% to {known[0]:.1f}%.")
    return {"periods": periods, "metrics": rows, "summary": summary}


# ---------------------------------------------------------------- missing / inconsistent data
CORE_KEYS = ("revenue", "net_income", "total_assets", "equity")
OPTIONAL_KEYS = {
    "total_debt": "debt-to-equity and net debt", "current_assets": "current ratio", "current_liabilities": "current ratio",
    "operating_income": "interest coverage and operating margin", "interest_expense": "interest coverage",
    "free_cash_flow": "free cash flow stability", "cash": "net debt",
}
CORE_USE = {"revenue": "margins and growth", "net_income": "ROE, net margin and P/E", "total_assets": "ROA and the balance sheet check",
            "equity": "ROE and P/B"}


def check_data_quality(fund: dict, ratios: dict, price: float | None, today: date | None = None) -> dict:
    today = today or date.today()
    profile = fund.get("profile")
    issues: list[dict] = []

    def issue(severity, category, section, message):
        issues.append({"severity": severity, "category": category, "section": section, "message": message})

    # 1. whole sections missing
    for u in fund.get("unavailable") or []:
        issue("warning", "missing", u["section"], f"{u['section'].replace('_', ' ').capitalize()} is unavailable: {u['reason']}")
    if price is None:
        issue("info", "missing", "price", "The latest share price could not be retrieved, so P/E may be unavailable.")

    # 2. missing line items in the latest period
    for key in CORE_KEYS + tuple(OPTIONAL_KEYS):
        section = SECTION_OF[key]
        if not periods_of(fund, section):
            continue  # whole statement missing, already reported
        if latest(fund, key) is None:
            core = key in CORE_KEYS
            use = CORE_USE.get(key) or OPTIONAL_KEYS[key]
            issue("warning" if core else "info", "missing", section, f"{LABELS[key]} is missing for the latest period (needed for {use}).")

    # 3. gaps inside a series
    for key in CORE_KEYS:
        bp = by_period(fund, key)
        gaps = [p for p, v in bp.items() if v is None]
        if bp and gaps and len(gaps) < len(bp):
            issue("warning", "missing", SECTION_OF[key], f"{LABELS[key]} is missing for {', '.join(gaps)}, which weakens trend analysis.")

    # 4. history length, duplicates, staleness, period alignment
    inc, bal = periods_of(fund, "income_statement"), periods_of(fund, "balance_sheet")
    longest = max((len(periods_of(fund, s)) for s in ("income_statement", "balance_sheet", "cash_flow")), default=0)
    if 0 < longest < 3:
        issue("info", "limited", "history", f"Only {longest} annual period(s) are available, so trends are based on limited history.")
    for section in ("income_statement", "balance_sheet", "cash_flow"):
        ps = periods_of(fund, section)
        if len(set(ps)) != len(ps):
            issue("error", "inconsistent", section, "Duplicate reporting periods were found in this statement.")
    newest = max([p[0] for p in (inc, bal) if p], default=None)
    if newest:
        try:
            age = (today - datetime.strptime(newest[:10], "%Y-%m-%d").date()).days
            if age > 548:
                issue("warning", "stale", "history", f"The latest financial statements are from {newest}, which is over 18 months old.")
        except ValueError:
            pass
    if inc and bal and inc[0] != bal[0]:
        issue("warning", "inconsistent", "balance_sheet", f"The income statement ends {inc[0]} but the balance sheet ends {bal[0]}, so the two cover different periods.")

    # 5. impossible or suspicious values
    rev, gp, ni, ta = latest(fund, "revenue"), latest(fund, "gross_profit"), latest(fund, "net_income"), latest(fund, "total_assets")
    if rev is not None and rev < 0:
        issue("error", "inconsistent", "income_statement", "Revenue is negative, which is not valid.")
    if rev is not None and gp is not None and rev > 0 and gp > rev * 1.001:
        issue("error", "inconsistent", "income_statement", "Gross profit is larger than revenue, which is not possible.")
    if rev is not None and ni is not None and rev > 0 and ni > rev * 1.001:
        issue("warning", "inconsistent", "income_statement", "Net income is larger than revenue (possibly a one-off gain); margins may be misleading.")
    if ta is not None and ta <= 0:
        issue("error", "inconsistent", "balance_sheet", "Total assets are zero or negative, which is not valid.")
    cl = latest(fund, "current_liabilities")
    if cl is not None and cl < 0:
        issue("error", "inconsistent", "balance_sheet", "Current liabilities are negative, which is not valid.")

    # 6. accounting identities
    tl, teg = latest(fund, "total_liabilities"), latest(fund, "total_equity_gross")
    if ta and tl is not None and teg is not None and abs(ta - (tl + teg)) > 0.02 * abs(ta):
        issue("warning", "inconsistent", "balance_sheet", "Total assets do not equal liabilities plus equity (difference over 2%).")
    ocf, capex, fcf = latest(fund, "operating_cash_flow"), latest(fund, "capex"), latest(fund, "free_cash_flow")
    if ocf and capex is not None and fcf is not None and abs(fcf - (ocf + capex)) > 0.05 * abs(ocf):
        issue("warning", "inconsistent", "cash_flow", "Free cash flow does not match operating cash flow minus capital expenditure (difference over 5%).")

    # 7. currency + calculated vs reported multiples
    mm = currency_mismatch(profile)
    if mm:
        issue("warning", "inconsistent", "company_profile", f"Prices are quoted in {mm[0]} but statements are reported in {mm[1]}, so valuation ratios were not calculated.")
    for label, r in (("P/E", ratios["pe"]), ("P/B", ratios["pb"])):
        calc, rep = r["value"], r["reported"]
        if calc is not None and rep is not None and rep > 0 and abs(calc - rep) / rep > 0.30:
            issue("warning", "inconsistent", "company_profile",
                  f"Calculated {label} ({calc:.2f}) differs from Yahoo's reported {label} ({rep:.2f}) by more than 30%, likely because of different earnings or book value periods.")

    counts = {s: sum(1 for i in issues if i["severity"] == s) for s in ("error", "warning", "info")}
    status = "poor" if counts["error"] or counts["warning"] >= 4 else "fair" if counts["warning"] else "good"
    return {"status": status, "issues": issues, "counts": counts}


# ---------------------------------------------------------------- combined analysis + peers
def analyze_company(fund: dict, price: float | None, today: date | None = None) -> dict:
    ratios = compute_ratios(fund, price)
    return {
        "ratios": ratios,
        "profitability": rate_profitability(ratios, latest(fund, "net_income")),
        "stability": analyze_stability(fund),
        "history": analyze_history(fund),
        "data_quality": check_data_quality(fund, ratios, price, today),
    }


def company_metrics(fund: dict, price: float | None) -> dict:
    """Compact set of numbers used in the peer table."""
    ratios = compute_ratios(fund, price)
    stab = analyze_stability(fund)
    de = next((m["value"] for m in stab["metrics"] if m["key"] == "debt_to_equity"), None)
    hist = analyze_history(fund)
    rev = next((m for m in hist["metrics"] if m["key"] == "revenue"), None)
    prof = fund.get("profile") or {}
    return {
        "market_cap": prof.get("market_cap"),
        "pe": ratios["pe"]["value"], "pb": ratios["pb"]["value"],
        "roe_pct": ratios["roe"]["latest_pct"], "net_margin_pct": ratios["margins"]["net_pct"],
        "debt_to_equity": de, "revenue_growth_pct": rev["yoy_pct"][0] if rev else None,
        "profitability": rate_profitability(ratios, latest(fund, "net_income"))["label"],
        "stability": stab["label"],
    }


PEER_METRICS = [  # key, label, kind
    ("pe", "P/E", "valuation"), ("pb", "P/B", "valuation"), ("roe_pct", "ROE (%)", "higher"),
    ("net_margin_pct", "Net margin (%)", "higher"), ("debt_to_equity", "Debt-to-equity", "lower"),
    ("revenue_growth_pct", "Revenue growth (%)", "higher"),
]


def compare_to_peers(target: dict, peers: list[dict]) -> dict:
    """Compare the target's metrics with the median of peers that have comparable data."""
    comparisons, summary = [], []
    for key, label, kind in PEER_METRICS:
        t = target.get(key)
        vals = [p[key] for p in peers if p.get(key) is not None]
        row = {"key": key, "label": label, "target": _r(t), "peer_median": None, "peers_with_data": len(vals),
               "position": "insufficient_data", "verdict": None}
        if t is None:
            row["verdict"] = "Not available for this company."
        elif len(vals) < 2:
            row["verdict"] = "Fewer than 2 peers have comparable data."
        else:
            med = statistics.median(vals)
            tol = max(abs(med) * 0.10, 0.01)
            pos = "in_line" if abs(t - med) <= tol else "above" if t > med else "below"
            row.update(peer_median=_r(med), position=pos)
            if pos == "in_line":
                row["verdict"] = "In line with peers."
            elif kind == "valuation":
                row["verdict"] = "Trades at a premium to peers." if pos == "above" else "Trades at a discount to peers."
            elif kind == "higher":
                row["verdict"] = "Better than peers." if pos == "above" else "Weaker than peers."
            else:
                row["verdict"] = "More leveraged than peers." if pos == "above" else "Less leveraged than peers."
            summary.append(f"{label}: {t:.2f} vs peer median {med:.2f}. {row['verdict']}")
        comparisons.append(row)
    if not summary:
        summary.append("There was not enough comparable peer data to draw conclusions.")
    return {"comparisons": comparisons, "summary": summary}
