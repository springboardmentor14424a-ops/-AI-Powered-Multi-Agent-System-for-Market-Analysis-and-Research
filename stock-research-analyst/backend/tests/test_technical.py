"""Unit tests for app.technical (pure; pandas is only used as an independent reference)."""
import math

import numpy as np
import pandas as pd

from app import technical as t


def walk(n=300, seed=7):
    x, out = seed, []
    p = 100.0
    for _ in range(n):
        x = (x * 1103515245 + 12345) % 2**31  # deterministic pseudo-random
        p *= 1 + ((x / 2**31) - 0.5) * 0.04
        out.append(round(p, 4))
    return out


def rows_of(closes):
    return [{"date": f"d{i:04d}", "open": c, "high": c + 1, "low": c - 1, "close": c, "volume": 1000} for i, c in enumerate(closes)]


def close(a, b, tol=1e-9):
    return len(a) == len(b) and all((x is None and y is None) or (x is not None and y is not None and abs(x - y) <= tol * max(1, abs(y))) for x, y in zip(a, b))


def ref_ema(v, n):  # independent: pandas ewm on a series whose first value is the SMA seed
    s = pd.Series(v[n - 1:], dtype=float)
    s.iloc[0] = sum(v[:n]) / n
    return [None] * (n - 1) + s.ewm(span=n, adjust=False).mean().tolist()


def test_sma_matches_pandas():
    v = walk()
    ref = pd.Series(v).rolling(20).mean().tolist()
    assert close(t.sma(v, 20), [None if math.isnan(x) else x for x in ref])


def test_ema_matches_pandas_reference():
    v = walk()
    for n in (12, 26, 50):
        assert close(t.ema(v, n), ref_ema(v, n))


def test_macd_matches_reference():
    v = walk()
    line, sig, hist = t.macd(v)
    ef, es = ref_ema(v, 12), ref_ema(v, 26)
    ref_line = [a - b if a is not None and b is not None else None for a, b in zip(ef, es)]
    assert close(line, ref_line)
    first = next(i for i, x in enumerate(ref_line) if x is not None)
    ref_sig = [None] * first + ref_ema(ref_line[first:], 9)
    assert close(sig, ref_sig)
    assert close(hist, [a - b if a is not None and b is not None else None for a, b in zip(ref_line, ref_sig)])
    assert line.index(next(x for x in line if x is not None)) == 25 and sig.index(next(x for x in sig if x is not None)) == 33


def test_rsi_matches_published_wilder_example():
    closes = [44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42, 45.84, 46.08, 45.89, 46.03, 45.61, 46.28, 46.28, 46.00,
              46.03, 46.41, 46.22, 45.64, 46.21, 46.25, 45.71, 46.45, 45.78, 45.35, 44.03, 44.18, 44.22, 44.57, 43.42, 42.66, 43.13]
    expected = [70.53, 66.32, 66.55, 69.41, 66.36, 57.97, 62.93, 63.26, 56.06, 62.38, 54.71, 50.42, 39.99, 41.46, 41.87, 45.46, 37.30, 33.08, 37.77]
    got = t.rsi(closes)
    assert got[:14] == [None] * 14
    # the published figures were computed from unrounded prices, so allow a small tolerance
    assert all(abs(g - e) < 0.1 for g, e in zip(got[14:], expected)) and len(got[14:]) == len(expected)


def test_rsi_matches_pandas_wilder_reference():
    v = walk()
    d = pd.Series(v).diff().dropna()
    up, dn = d.clip(lower=0), (-d).clip(lower=0)

    def wilder(x):  # Wilder smoothing = EMA with alpha 1/14, seeded with the simple mean of the first 14 changes
        y = x.iloc[13:].copy()
        y.iloc[0] = x.iloc[:14].mean()
        return y.ewm(alpha=1 / 14, adjust=False).mean()

    au, ad = wilder(up), wilder(dn)
    ref = [None] * 14 + (100 - 100 / (1 + au / ad)).tolist()
    assert close(t.rsi(v), ref, 1e-9)


def test_rsi_edge_cases():
    assert t.rsi([1.0] * 30)[-1] == 50.0
    assert t.rsi([float(i) for i in range(30)])[-1] == 100.0
    assert t.rsi([float(-i) for i in range(30)])[-1] == 0.0
    assert t.rsi([1.0] * 14) == [None] * 14


def test_volatility_matches_pandas():
    v = walk(120)
    ref = float(np.log(pd.Series(v)).diff().std() * math.sqrt(252) * 100)
    assert abs(t.volatility(v) - ref) < 1e-9
    assert t.volatility(v[:20]) is None and t.volatility([5.0] * 50) == 0.0


def test_ema_skips_leading_none_and_short_input():
    out = t.ema([None, None, 1.0, 2.0, 3.0, 4.0], 3)
    assert out[:4] == [None] * 4 and out[4] == 2.0 and abs(out[5] - 3.0) < 1e-12
    assert t.ema([1.0, 2.0], 3) == [None, None]


def test_last_cross_detects_recent_crossover():
    assert t.last_cross([1, 1, 1, 3, 3], [2, 2, 2, 2, 2], 5) == ("up", 1)
    assert t.last_cross([3, 3, 3, 1], [2, 2, 2, 2], 3) == ("down", 0)
    assert t.last_cross([3, 3, 3, 3], [2, 2, 2, 2], 3) is None
    assert t.last_cross([None, 3], [2, 2], 3) is None


def test_summarize_labels():
    assert t.summarize({"a": 1, "b": 1, "c": 1, "d": 1, "e": 0})["label"] == "Upward trend"
    assert t.summarize({"a": -1, "b": -1, "c": -1, "d": -1, "e": 0})["label"] == "Downward trend"
    assert t.summarize({"a": 1, "b": -1, "c": 1, "d": -1, "e": 0})["label"] == "Mixed signals"
    assert t.summarize({"a": 1, "b": 1, "c": 1, "d": 0, "e": 0})["label"] == "Mixed signals"
    assert t.summarize({"a": 1, "b": 1, "c": None})["label"] == "Not enough data"


def test_analyze_uptrend():
    up = [100 + i * 0.5 + (i % 7) * 0.3 for i in range(320)]
    res = t.analyze(rows_of(up), "1Y")
    assert res["summary"]["label"] == "Upward trend" and res["limitations"] == []
    assert res["window_days"] == 252 and len(res["series"]) == 252 and res["trading_days_used"] == 320
    states = {c["key"]: c["state"] for c in res["conditions"]}
    assert states["price_vs_sma50"] == "bullish" and states["price_vs_sma200"] == "bullish" and states["cross"] == "bullish"
    assert res["indicators"]["rsi"] > 55 and res["indicators"]["sma200"] is not None
    assert res["volatility"]["annualized_pct"] is not None and res["disclaimer"]
    assert res["series"][-1]["close"] == up[-1] and res["series"][-1]["sma200"] is not None
    assert res["series"][0]["sma50"] is not None  # indicators are warmed up on history before the shown window


def test_analyze_downtrend_and_window_trimming():
    down = [400 - i * 0.5 + (i % 7) * 0.3 for i in range(320)]
    res = t.analyze(rows_of(down), "6M")
    assert res["summary"]["label"] == "Downward trend" and len(res["series"]) == 126 and res["window_days"] == 126
    assert res["price_trend"]["window_change_pct"] < 0


def test_analyze_short_history_is_flagged_not_guessed():
    res = t.analyze(rows_of(walk(30)), "1Y")
    assert res["summary"]["label"] == "Not enough data"
    assert res["indicators"]["sma200"] is None and res["indicators"]["signal"] is None  # MACD signal needs 34 days
    assert any("200-day" in x for x in res["limitations"]) and any("MACD" in x for x in res["limitations"])
    tiny = t.analyze(rows_of([10.0, 11.0, 12.0]), "1M")
    assert tiny["volatility"]["annualized_pct"] is None and tiny["indicators"]["rsi"] is None


def test_analyze_rsi_zones_and_cross_events():
    rally = t.analyze(rows_of([100 + i * 2 for i in range(60)]), "3M")
    rsi_cond = next(c for c in rally["conditions"] if c["key"] == "rsi")
    assert rsi_cond["state"] == "caution" and "overbought" in rsi_cond["detail"]
    slump = t.analyze(rows_of([300 - i * 2 for i in range(60)]), "3M")
    assert "oversold" in next(c for c in slump["conditions"] if c["key"] == "rsi")["detail"]
    v = [100.0] * 220 + [100 + 4 * i for i in range(1, 16)]  # flat, then a rally: 50-day crosses above 200-day
    cross = next(c for c in t.analyze(rows_of(v), "1Y")["conditions"] if c["key"] == "cross")
    assert "crossed up" in cross["detail"]
