import numpy as np
import pandas as pd
import pytest

from app.analysis.indicators import ema, macd, rsi
from app.analysis.momentum import analyze_momentum


def frame(close):
    idx = pd.bdate_range("2024-01-01", periods=len(close))
    return pd.DataFrame({"close": np.asarray(close, dtype=float)}, index=idx)


# Well-known worked example (StockCharts RSI sheet), 14-day RSI. The sheet rounds its
# intermediate steps, so it differs slightly from exact arithmetic (first value 70.53 vs 70.46).
CLASSIC = [44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42, 45.84, 46.08,
           45.89, 46.03, 45.61, 46.28, 46.28, 46.00, 46.03, 46.41, 46.22, 45.64]


# ---------------------------------------------------------------- RSI ----------
def test_rsi_matches_published_worked_example():
    out = rsi(pd.Series(CLASSIC), 14)
    assert out.iloc[:14].isna().all()
    assert out.iloc[14] == pytest.approx(70.53, abs=0.1)
    assert out.iloc[15] == pytest.approx(66.32, abs=0.1)
    assert out.iloc[16] == pytest.approx(66.55, abs=0.1)
    assert out.iloc[19] == pytest.approx(57.97, abs=0.1)


def test_rsi_first_value_matches_exact_fraction_arithmetic():
    from fractions import Fraction as F

    c = [F(str(x)) for x in CLASSIC]
    ch = [c[i] - c[i - 1] for i in range(1, 15)]
    gain = sum(x for x in ch if x > 0) / 14
    loss = sum(-x for x in ch if x < 0) / 14
    exact = float(100 - 100 / (1 + gain / loss))
    assert rsi(pd.Series(CLASSIC), 14).iloc[14] == pytest.approx(exact, abs=1e-9)


def test_rsi_hand_calculation_window_3():
    # changes: +2, -1, +3  -> avg gain = 5/3, avg loss = 1/3, RS = 5, RSI = 100 - 100/6
    out = rsi(pd.Series([10, 12, 11, 14], dtype=float), 3)
    assert out.iloc[:3].isna().all()
    assert out.iloc[3] == pytest.approx(100 - 100 / 6)


def test_rsi_all_gains_is_100_all_losses_is_0_flat_is_50():
    assert rsi(pd.Series(np.arange(1, 40, dtype=float)), 14).dropna().eq(100).all()
    assert rsi(pd.Series(np.arange(40, 1, -1, dtype=float)), 14).dropna().eq(0).all()
    assert rsi(pd.Series([5.0] * 30), 14).dropna().eq(50).all()


def test_rsi_always_between_0_and_100():
    rng = np.random.default_rng(3)
    out = rsi(pd.Series(100 + rng.normal(0, 3, 500).cumsum()), 14).dropna()
    assert len(out) == 486
    assert out.between(0, 100).all()


def test_rsi_too_little_data_and_bad_window():
    assert rsi(pd.Series([1.0, 2.0, 3.0]), 14).isna().all()
    with pytest.raises(ValueError):
        rsi(pd.Series([1.0, 2.0]), 0)


def test_rsi_no_lookahead():
    rng = np.random.default_rng(4)
    close = 100 + rng.normal(0, 2, 200).cumsum()
    changed = close.copy()
    changed[150:] += 50
    a, b = rsi(pd.Series(close)), rsi(pd.Series(changed))
    pd.testing.assert_series_equal(a.iloc[:150], b.iloc[:150])


# ---------------------------------------------------------------- MACD ---------
def test_macd_line_is_fast_ema_minus_slow_ema():
    rng = np.random.default_rng(5)
    close = pd.Series(100 + rng.normal(0, 2, 120).cumsum())
    m = macd(close)
    expected = ema(close, 12) - ema(close, 26)
    pd.testing.assert_series_equal(m["macd"], expected, check_names=False)
    assert m["macd"].iloc[:25].isna().all() and m["macd"].iloc[25:].notna().all()


def test_macd_signal_starts_after_nine_valid_macd_values_and_is_seeded_by_their_mean():
    rng = np.random.default_rng(6)
    close = pd.Series(100 + rng.normal(0, 2, 80).cumsum())
    m = macd(close)
    assert m["macd_signal"].iloc[:33].isna().all()
    assert m["macd_signal"].iloc[33] == pytest.approx(m["macd"].iloc[25:34].mean())
    assert m["macd_hist"].iloc[40] == pytest.approx(m["macd"].iloc[40] - m["macd_signal"].iloc[40])


def test_macd_constant_price_is_zero_and_uptrend_is_positive():
    flat = macd(pd.Series([50.0] * 60)).dropna()
    assert (flat.abs() < 1e-9).all().all()
    up = macd(pd.Series(np.linspace(100, 200, 120)))
    assert up["macd"].iloc[-1] > 0


def test_macd_rejects_fast_not_smaller_than_slow():
    with pytest.raises(ValueError):
        macd(pd.Series(np.arange(50.0)), fast=26, slow=12)


def test_macd_no_lookahead():
    rng = np.random.default_rng(7)
    close = 100 + rng.normal(0, 2, 200).cumsum()
    changed = close.copy()
    changed[150:] += 50
    a, b = macd(pd.Series(close)), macd(pd.Series(changed))
    pd.testing.assert_frame_equal(a.iloc[:150], b.iloc[:150])


# ---------------------------------------------------------------- analysis -----
def test_strong_rally_is_overbought_with_bullish_macd():
    result, df = analyze_momentum(frame(np.linspace(100, 160, 80) + np.sin(np.arange(80)) * 0.5))
    assert result.rsi.zone == "overbought" and result.rsi.value >= 70
    assert result.macd.state == "bullish" and result.macd.above_zero
    assert {"rsi_14", "macd", "macd_signal", "macd_hist"} <= set(df.columns)


def test_strong_selloff_is_oversold_with_bearish_macd():
    result, _ = analyze_momentum(frame(np.linspace(160, 100, 80) + np.sin(np.arange(80)) * 0.5))
    assert result.rsi.zone == "oversold" and result.rsi.value <= 30
    assert result.macd.above_zero is False  # fast average is below the slow one in a fall


def test_bullish_crossover_detected_after_fall_then_rise():
    close = np.concatenate([np.linspace(150, 100, 60), np.linspace(100, 130, 30)])
    result, _ = analyze_momentum(frame(close))
    cross = result.macd.latest_cross
    assert cross is not None and cross.kind == "bullish crossover"
    assert 0 <= cross.days_ago < 30


def test_short_history_is_marked_unavailable_not_guessed():
    result, _ = analyze_momentum(frame(np.linspace(100, 110, 10)))
    assert result.rsi.zone == "unavailable" and result.rsi.value is None
    assert result.macd.state == "unavailable"


def test_empty_data_raises():
    with pytest.raises(ValueError):
        analyze_momentum(pd.DataFrame({"close": []}))
