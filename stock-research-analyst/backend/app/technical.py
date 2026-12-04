"""Technical analysis (Module 4): SMA, EMA, RSI, MACD, historical volatility, trend and predefined conditions.

Pure Python (no network or database). Indicators describe historical market conditions and are
not predictions. EMA is seeded with the SMA of its first window; RSI uses Wilder's smoothing.
"""
import math
import statistics

DISCLAIMER = "Technical indicators describe historical market conditions and should not be treated as guaranteed predictions."
WINDOW = {"1M": 21, "3M": 63, "6M": 126, "1Y": 252, "5Y": 1260}  # trading days shown for each period


def fetch_period_for(period: str) -> str:
    """Indicators like SMA200 need warm-up history, so short periods are computed on 1 year of data."""
    return "5Y" if period == "5Y" else "1Y"


def sma(v, n):
    out, s = [None] * len(v), 0.0
    for i, x in enumerate(v):
        s += x - (v[i - n] if i >= n else 0)
        if i >= n - 1:
            out[i] = s / n
    return out


def ema(v, n):
    """SMA-seeded EMA; leading None values (e.g. a MACD line) are skipped."""
    s = next((i for i, x in enumerate(v) if x is not None), len(v))
    out = [None] * len(v)
    if len(v) - s < n:
        return out
    k, e = 2 / (n + 1), sum(v[s:s + n]) / n
    out[s + n - 1] = e
    for i in range(s + n, len(v)):
        e = v[i] * k + e * (1 - k)
        out[i] = e
    return out


def rsi(v, n=14):
    out = [None] * len(v)
    if len(v) <= n:
        return out
    d = [b - a for a, b in zip(v, v[1:])]
    g, l = [max(x, 0) for x in d], [max(-x, 0) for x in d]
    ag, al = sum(g[:n]) / n, sum(l[:n]) / n

    def value():
        return 50.0 if ag == al == 0 else 100.0 if al == 0 else 100 - 100 / (1 + ag / al)

    out[n] = value()
    for i in range(n, len(d)):
        ag, al = (ag * (n - 1) + g[i]) / n, (al * (n - 1) + l[i]) / n
        out[i + 1] = value()
    return out


def macd(v, fast=12, slow=26, signal=9):
    ef, es = ema(v, fast), ema(v, slow)
    line = [a - b if a is not None and b is not None else None for a, b in zip(ef, es)]
    sig = ema(line, signal)
    return line, sig, [m - s if m is not None and s is not None else None for m, s in zip(line, sig)]


def volatility(v, days=252):
    """Annualised standard deviation of daily log returns, in percent (None if under 20 returns)."""
    r = [math.log(b / a) for a, b in zip(v, v[1:]) if a > 0 and b > 0]
    return statistics.stdev(r) * math.sqrt(days) * 100 if len(r) >= 20 else None


def last_cross(a, b, lookback):
    """('up'|'down', bars_ago) for the most recent a-vs-b crossover in the last `lookback` bars, else None."""
    for back in range(lookback):
        i = len(a) - 1 - back
        if i < 1 or None in (a[i], b[i], a[i - 1], b[i - 1]):
            return None
        p, c = a[i - 1] - b[i - 1], a[i] - b[i]
        if (p <= 0 < c) or (p >= 0 > c):
            return ("up" if c > 0 else "down", back)
    return None


def _ago(k):
    return "today" if k == 0 else f"{k} bar{'s' if k > 1 else ''} ago"


def summarize(signals):
    """Overall reading from +1 (bullish) / -1 (bearish) / 0 (neutral) / None (unavailable) signals."""
    vals = [s for s in signals.values() if s is not None]
    n, bull, bear = len(vals), sum(s > 0 for s in vals), sum(s < 0 for s in vals)
    if n < 3:
        label = "Not enough data"
    elif bull * 3 >= 2 * n and bull > bear:
        label = "Upward trend"
    elif bear * 3 >= 2 * n and bear > bull:
        label = "Downward trend"
    else:
        label = "Mixed signals"
    return {"label": label, "bullish": bull, "bearish": bear, "neutral": n - bull - bear, "signals_used": n}


def _r(x, n=2):
    return None if x is None else round(x, n)


def analyze(rows, period="1Y"):
    """rows: OHLCV dicts, oldest first. Indicators use every row; the series shown covers `period`."""
    c, n = [r["close"] for r in rows], len(rows)
    ind = {"sma20": sma(c, 20), "sma50": sma(c, 50), "sma200": sma(c, 200), "ema12": ema(c, 12), "ema26": ema(c, 26), "rsi": rsi(c)}
    ind["macd"], ind["signal"], ind["hist"] = macd(c)
    now = {k: v[-1] for k, v in ind.items()}
    price, start = c[-1], n - min(n, WINDOW.get(period, 252))
    win = c[start:]
    conds, sig, limits = [], {}, []

    def cond(key, label, state, detail):
        conds.append({"key": key, "label": label, "state": state, "detail": detail})

    for key, name in (("sma50", "50-day"), ("sma200", "200-day")):
        if now[key] is None:
            sig["price_vs_" + key] = None
            limits.append(f"The {name} average needs {name.split('-')[0]} trading days of history (only {n} available).")
            continue
        up = price > now[key]
        sig["price_vs_" + key] = 1 if up else -1
        cond("price_vs_" + key, f"Price vs {name} average", "bullish" if up else "bearish",
             f"Price {price:.2f} is {'above' if up else 'below'} the {name} average ({now[key]:.2f}).")

    if None not in (now["sma50"], now["sma200"]):
        up, x = now["sma50"] > now["sma200"], last_cross(ind["sma50"], ind["sma200"], 20)
        sig["cross"] = 1 if up else -1
        extra = f" It crossed {x[0]} {_ago(x[1])}." if x else ""
        cond("cross", "50-day vs 200-day average", "bullish" if up else "bearish",
             ("Golden cross state: the 50-day average is above the 200-day." if up else "Death cross state: the 50-day average is below the 200-day.") + extra)
    else:
        sig["cross"] = None

    if now["macd"] is not None and now["signal"] is not None:
        up, x = now["macd"] > now["signal"], last_cross(ind["macd"], ind["signal"], 5)
        sig["macd"] = 1 if up else -1
        extra = f" A {'bullish' if x[0] == 'up' else 'bearish'} crossover happened {_ago(x[1])}." if x else ""
        cond("macd", "MACD", "bullish" if up else "bearish",
             f"MACD ({now['macd']:.2f}) is {'above' if up else 'below'} its signal line ({now['signal']:.2f}), so momentum is {'positive' if up else 'negative'}." + extra)
    else:
        sig["macd"] = None
        limits.append(f"MACD needs at least 34 trading days of history (only {n} available).")

    r = now["rsi"]
    if r is None:
        sig["rsi"] = None
        limits.append(f"RSI needs at least 15 trading days of history (only {n} available).")
    else:
        sig["rsi"] = 1 if r >= 55 else -1 if r <= 45 else 0
        if r >= 70:
            cond("rsi", "RSI (14)", "caution", f"RSI {r:.1f} is in the overbought zone (70 or more): the price has risen quickly.")
        elif r <= 30:
            cond("rsi", "RSI (14)", "caution", f"RSI {r:.1f} is in the oversold zone (30 or less): the price has fallen quickly.")
        else:
            cond("rsi", "RSI (14)", "bullish" if r >= 55 else "bearish" if r <= 45 else "neutral",
                 f"RSI {r:.1f} is in the neutral zone ({'leaning strong' if r >= 55 else 'leaning weak' if r <= 45 else 'balanced'}).")

    hi, lo = max(win), min(win)
    if price >= hi * 0.95:
        cond("range", "Position in period range", "neutral", f"Price is within 5% of the period high ({hi:.2f}).")
    elif price <= lo * 1.05:
        cond("range", "Position in period range", "neutral", f"Price is within 5% of the period low ({lo:.2f}).")

    vol, vol30 = volatility(win), volatility(c[-31:])
    level = None if vol is None else "Low" if vol < 20 else "Moderate" if vol < 40 else "High"
    if vol is None:
        limits.append("Volatility needs at least 21 trading days of history.")
    else:
        cond("volatility", "Historical volatility", "caution" if level == "High" else "neutral", f"{level} volatility: {vol:.1f}% annualised.")

    summary = summarize(sig)
    summary["explanation"] = (
        "Fewer than 3 indicators could be calculated, so no overall trend is given." if summary["label"] == "Not enough data"
        else f"{summary['bullish']} of {summary['signals_used']} indicators are bullish, {summary['bearish']} bearish and {summary['neutral']} neutral.")
    if summary["label"] == "Not enough data":
        limits.append(summary["explanation"])

    def change(k):
        return _r((price / c[-1 - k] - 1) * 100) if n > k else None

    keys = ("sma20", "sma50", "sma200", "ema12", "ema26", "rsi", "macd", "signal", "hist")
    series = [{"date": rows[i]["date"], **{k: rows[i][k] for k in ("open", "high", "low", "close", "volume")},
               **{k: _r(ind[k][i], 4) for k in keys}} for i in range(start, n)]
    return {
        "period": period, "window_days": len(win), "trading_days_used": n,
        "summary": summary, "conditions": conds,
        "indicators": {"price": _r(price), **{k: _r(now[k]) for k in keys}},
        "price_trend": {"window_change_pct": _r((price / win[0] - 1) * 100) if len(win) > 1 else None,
                        "change_1m_pct": change(21), "change_3m_pct": change(63), "change_6m_pct": change(126),
                        "high": _r(hi), "low": _r(lo),
                        "position_in_range_pct": _r((price - lo) / (hi - lo) * 100) if hi > lo else None},
        "volatility": {"annualized_pct": _r(vol), "last_30d_pct": _r(vol30), "level": level},
        "series": series, "limitations": limits, "disclaimer": DISCLAIMER,
    }
