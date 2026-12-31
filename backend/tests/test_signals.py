import numpy as np
import pandas as pd
import pytest

from app.analysis.indicators import historical_volatility
from app.analysis.signals import analyze_signals


def frame(close, volume=1000):
    idx = pd.bdate_range("2023-01-02", periods=len(close))
    return pd.DataFrame({"close": np.asarray(close, dtype=float), "volume": float(volume)}, index=idx)


def by_id(report):
    return {c.id: c for c in report.conditions}


# ------------------------------------------------------------ volatility --------
def test_volatility_hand_calculation():
    # closes 100,110,100: log returns ln(1.1), ln(100/110); sample std of two numbers
    close = pd.Series([100.0, 110.0, 100.0])
    r1, r2 = np.log(1.1), np.log(100 / 110)
    expected = np.std([r1, r2], ddof=1) * np.sqrt(252) * 100
    out = historical_volatility(close, window=2)
    assert out.iloc[:2].isna().all()
    assert out.iloc[2] == pytest.approx(expected)


def test_volatility_zero_for_constant_price_and_for_constant_growth():
    assert historical_volatility(pd.Series([50.0] * 30), 20).dropna().abs().max() < 1e-9
    steady = pd.Series(100 * 1.01 ** np.arange(60))  # same return every day
    assert historical_volatility(steady, 20).dropna().abs().max() < 1e-6


def test_volatility_scales_with_noise_and_matches_numpy():
    rng = np.random.default_rng(1)
    calm = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.005, 300))))
    wild = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.03, 300))))
    assert historical_volatility(wild, 20).iloc[-1] > 3 * historical_volatility(calm, 20).iloc[-1]
    r = np.log(wild / wild.shift(1)).to_numpy()
    assert historical_volatility(wild, 20).iloc[-1] == pytest.approx(np.std(r[-20:], ddof=1) * np.sqrt(252) * 100)
    # annualised daily sigma of 3% is about 47.6%
    assert 35 < historical_volatility(wild, 20).dropna().mean() < 60


def test_volatility_bad_window_and_no_lookahead():
    with pytest.raises(ValueError):
        historical_volatility(pd.Series([1.0, 2.0]), 1)
    rng = np.random.default_rng(2)
    c = 100 + rng.normal(0, 2, 200).cumsum() + 500
    c2 = c.copy(); c2[150:] *= 1.5
    pd.testing.assert_series_equal(historical_volatility(pd.Series(c)).iloc[:150], historical_volatility(pd.Series(c2)).iloc[:150])


def test_volatility_level_high_after_a_calm_year_then_a_wild_month():
    rng = np.random.default_rng(3)
    returns = np.concatenate([rng.normal(0, 0.005, 300), rng.normal(0, 0.04, 25)])
    report, _ = analyze_signals(frame(100 * np.exp(np.cumsum(returns))))
    assert report.volatility.level == "high"
    assert by_id(report)["high_volatility"].triggered is True


def test_volatility_unavailable_for_tiny_history():
    report, _ = analyze_signals(frame(np.linspace(100, 101, 10)))
    assert report.volatility.level == "unavailable" and report.volatility.annualized_pct is None


# ------------------------------------------------------------ conditions --------
def test_rally_triggers_trend_and_overbought_conditions():
    close = np.linspace(100, 220, 300) + np.sin(np.arange(300)) * 0.3
    report, _ = analyze_signals(frame(close))
    c = by_id(report)
    assert c["price_above_sma200"].triggered is True
    assert c["price_above_sma50"].triggered is True
    assert c["near_52w_high"].triggered is True
    assert c["near_52w_low"].triggered is False
    assert c["rsi_overbought"].triggered is True and c["rsi_oversold"].triggered is False
    assert report.triggered_count == sum(1 for x in report.conditions if x.triggered)


def test_selloff_triggers_oversold_and_near_low():
    close = np.linspace(220, 100, 300) + np.sin(np.arange(300)) * 0.3
    c = by_id(analyze_signals(frame(close))[0])
    assert c["price_above_sma200"].triggered is False
    assert c["rsi_oversold"].triggered is True
    assert c["near_52w_low"].triggered is True


def test_volume_spike_detected():
    df = frame(np.linspace(100, 110, 60))
    df.loc[df.index[-1], "volume"] = 5000
    assert by_id(analyze_signals(df)[0])["volume_spike"].triggered is True
    assert by_id(analyze_signals(frame(np.linspace(100, 110, 60)))[0])["volume_spike"].triggered is False


def test_golden_cross_flagged_when_recent():
    # long decline then a sharp rise so the 50-day average crosses above the 200-day recently
    close = np.concatenate([np.linspace(200, 100, 250), np.linspace(100, 200, 90)])
    report, _ = analyze_signals(frame(close))
    cond = by_id(report)
    crossed_now = cond["golden_cross"].triggered
    # find whether the cross really happened in the last 20 days using plain pandas, independently
    s = pd.Series(close)
    a, b = s.rolling(50).mean(), s.rolling(200).mean()
    above = (a > b)[b.notna()].astype(int)
    expect = bool((above.iloc[-21:].diff() == 1).any())
    assert crossed_now == expect


def test_short_history_marks_conditions_unavailable_not_false():
    c = by_id(analyze_signals(frame(np.linspace(100, 110, 30)))[0])
    for key in ("price_above_sma200", "golden_cross", "near_52w_high"):
        assert c[key].triggered is None
    assert c["price_above_sma50"].triggered is None


def test_condition_ids_are_unique_and_empty_raises():
    report, _ = analyze_signals(frame(np.linspace(100, 200, 300)))
    ids = [x.id for x in report.conditions]
    assert len(ids) == len(set(ids)) == 12
    with pytest.raises(ValueError):
        analyze_signals(pd.DataFrame({"close": [], "volume": []}))
