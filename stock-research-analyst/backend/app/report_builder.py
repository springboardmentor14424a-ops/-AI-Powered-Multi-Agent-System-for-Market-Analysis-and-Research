"""Builds the plain-text research report from collected market data (no database/network here)."""

PERIOD_LABELS = {"1M": "1 Month", "3M": "3 Months", "6M": "6 Months", "1Y": "1 Year", "5Y": "5 Years"}

KEY_ITEMS = {
    "income_statement": ("Income statement", ["Total Revenue", "Operating Income", "Net Income"]),
    "balance_sheet": ("Balance sheet", ["Total Assets", "Total Liabilities Net Minority Interest", "Total Debt", "Stockholders Equity"]),
    "cash_flow": ("Cash flow statement", ["Operating Cash Flow", "Free Cash Flow"]),
}


def _num(x: float | None, nd: int = 2) -> str:
    return "n/a" if x is None else f"{x:,.{nd}f}"


def _big(v: float | None) -> str:
    if v is None:
        return "n/a"
    a = abs(v)
    for limit, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M")):
        if a >= limit:
            return f"{v / limit:,.2f} {suffix}"
    return f"{v:,.0f}"


def _latest(statement: dict, item: str):
    for row in statement["rows"]:
        if row["item"] == item:
            return row["values"][0] if row["values"] else None
    return None


def _ratio_text(label: str, r: dict, suffix: str = "") -> str:
    if r["value"] is not None:
        return f"{label}: {r['value']:.2f}{suffix} ({r['basis']})"
    return f"{label}: not available ({r['reason']})"


def _analysis_lines(an: dict) -> list[str]:
    ratios, prof, stab = an["ratios"], an["profitability"], an["stability"]
    hist, dq = an["history"], an["data_quality"]
    roe, roa, m = ratios["roe"], ratios["roa"], ratios["margins"]
    out = ["", "FINANCIAL RATIOS", _ratio_text("P/E", ratios["pe"]), _ratio_text("P/B", ratios["pb"])]
    out.append(f"ROE: {roe['latest_pct']:.2f}%" if roe["latest_pct"] is not None else f"ROE: not available ({roe['reason']})")
    out.append(f"ROA: {roa['latest_pct']:.2f}%" if roa["latest_pct"] is not None else f"ROA: not available ({roa['reason']})")
    margins = [f"{k} {v:.1f}%" for k, v in (("gross", m["gross_pct"]), ("operating", m["operating_pct"]), ("net", m["net_pct"])) if v is not None]
    if margins:
        out.append("Margins: " + ", ".join(margins))

    out += ["", f"PROFITABILITY: {prof['label']}", prof["reason"]]

    score = f" (score {stab['score']:.1f} out of 2)" if stab["score"] is not None else ""
    out += ["", f"FINANCIAL STABILITY: {stab['label']}{score}"]
    out += [f"- {x}" for x in stab["findings"]] + [f"- Note: {c}" for c in stab["caveats"]]

    if hist["metrics"]:
        out += ["", f"HISTORICAL PERFORMANCE ({len(hist['periods'])} annual periods, {hist['periods'][-1]} to {hist['periods'][0]})"]
    else:
        out += ["", "HISTORICAL PERFORMANCE"]
    out += [f"- {x}" for x in hist["summary"]]

    c = dq["counts"]
    out += ["", f"DATA QUALITY: {dq['status']} ({c['error']} errors, {c['warning']} warnings, {c['info']} notes)"]
    out += [f"- [{i['severity'].upper()}] {i['message']}" for i in dq["issues"]]
    return out


def _technical_lines(t: dict) -> list[str]:
    s, i, v, p = t["summary"], t["indicators"], t["volatility"], t["price_trend"]

    def f(x):
        return "n/a" if x is None else f"{x:,.2f}"

    out = ["", "TECHNICAL ANALYSIS (historical conditions, not predictions)", f"Overall: {s['label']}. {s['explanation']}",
           f"Price {f(i['price'])} | SMA 20/50/200: {f(i['sma20'])} / {f(i['sma50'])} / {f(i['sma200'])} | EMA 12/26: {f(i['ema12'])} / {f(i['ema26'])}",
           f"RSI (14): {f(i['rsi'])} | MACD {f(i['macd'])} vs signal {f(i['signal'])}"]
    if v["annualized_pct"] is not None:
        out.append(f"Volatility: {v['annualized_pct']:.1f}% annualised ({v['level']}); last 30 days {f(v['last_30d_pct'])}%")
    moves = [(f"{t['period']} window", p["window_change_pct"]), ("1M", p["change_1m_pct"]), ("3M", p["change_3m_pct"]), ("6M", p["change_6m_pct"])]
    shown = [f"{k} {x:+.1f}%" for k, x in moves if x is not None]
    if shown:
        out.append("Price change: " + ", ".join(shown))
    out += [f"- [{c['state'].upper()}] {c['detail']}" for c in t["conditions"]]
    out += [f"- Limitation: {x}" for x in t["limitations"]]
    out.append(t["disclaimer"])
    return out


def build_report(task: dict, rows: list[dict], fund: dict | None, limitations: list[str], sources: list[dict], analysis: dict | None = None, technical: dict | None = None) -> str:
    """task: company_name, ticker, market, analysis_period, provider_symbol.
    rows: OHLCV rows oldest-first. fund: result of fundamentals.get_fundamentals or None.
    sources: [{"title", "url", "retrieved_at": datetime}]."""
    first, last = rows[0], rows[-1]
    high = max(rows, key=lambda r: r["high"])
    low = min(rows, key=lambda r: r["low"])
    change = (last["close"] / first["close"] - 1) * 100 if first["close"] else None
    avg_vol = sum(r["volume"] for r in rows) / len(rows)
    period = PERIOD_LABELS.get(task["analysis_period"], task["analysis_period"])
    profile = (fund or {}).get("profile")
    cur = (profile or {}).get("financial_currency") or (profile or {}).get("currency") or ""

    out = [
        f"{task['company_name']} ({task['ticker']}) - {task['market']}",
        f"Data symbol: {task['provider_symbol']}",
        f"Requested analysis period: {period}",
        "",
        "PRICE SUMMARY (daily, adjusted prices)",
        f"Trading days collected: {len(rows)} ({first['date']} to {last['date']})",
        f"Latest close: {_num(last['close'])} on {last['date']}",
        f"Period change: {_num(change)}% (first close {_num(first['close'])} to last close {_num(last['close'])})",
        f"Period high: {_num(high['high'])} on {high['date']}",
        f"Period low: {_num(low['low'])} on {low['date']}",
        f"Average daily volume: {avg_vol:,.0f}",
    ]

    if profile:
        out += ["", "COMPANY PROFILE"]
        for label, key in (("Sector", "sector"), ("Industry", "industry"), ("Country", "country"),
                           ("Exchange", "exchange"), ("Employees", "employees")):
            if profile.get(key) is not None:
                out.append(f"{label}: {profile[key]:,}" if key == "employees" else f"{label}: {profile[key]}")
        if profile.get("market_cap") is not None:
            out.append(f"Market cap: {_big(profile['market_cap'])} {cur}".rstrip())
        if profile.get("pe_ratio") is not None:
            out.append(f"P/E ratio (trailing): {_num(profile['pe_ratio'])}")
        if profile.get("business_summary"):
            summary = profile["business_summary"]
            out.append(f"Business: {summary[:400]}{'...' if len(summary) > 400 else ''}")

    statements = (fund or {}).get("statements") or {}
    if any(statements.get(k) for k in KEY_ITEMS):
        out += ["", f"FINANCIAL STATEMENTS (annual{', ' + cur if cur else ''})"]
        for key, (label, items) in KEY_ITEMS.items():
            st = statements.get(key)
            if not st:
                continue
            parts = [f"{it}: {_big(_latest(st, it))}" for it in items if _latest(st, it) is not None]
            out.append(f"{label} (latest period {st['periods'][0]}): " + (", ".join(parts) if parts else "no key items available"))

    if analysis:
        out += _analysis_lines(analysis)
    if technical:
        out += _technical_lines(technical)

    out += ["", "DATA SOURCES"]
    for s in sources:
        out.append(f"- {s['title']} | retrieved {s['retrieved_at'].strftime('%Y-%m-%d %H:%M UTC')} | {s['url']}")

    if limitations:
        out += ["", "LIMITATIONS"] + [f"- {x}" for x in limitations]

    out += ["", "Note: this report collects market data only; the analysis agents are added in later modules."]
    return "\n".join(out)
