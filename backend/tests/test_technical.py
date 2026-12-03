import numpy as np
import pandas as pd
import pytest

from app.analysis.indicators import add_moving_averages, ema, sma
from app.analysis.trend import ML_FEATURES, analyze_trend, build_ml_features


def prices_dict(close, volume=1000):
    dates = pd.bdate_range("2024-01-01", periods=len(close))
    rows = [
        {"date": d.strftime("%Y-%m-%d"), "open": c, "high": c * 1.01, "low": c * 0.99, "close": c, "volume": volume}
        for d, c in zip(dates, close)
    ]
    return {"prices": rows, "source": "test"}


# ---------------------------------------------------------------- SMA ----------
def test_sma_hand_calculation():
    s = sma(pd.Series([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], dtype=float), 3)
    assert s.iloc[:2].isna().all()
    assert s.iloc[2] == pytest.approx(2.0)
    assert s.iloc[3] == pytest.approx(3.0)
    assert s.iloc[9] == pytest.approx(9.0)


def test_sma_matches_numpy_mean():
    rng = np.random.default_rng(1)
    close = pd.Series(100 + rng.normal(0, 2, 120).cumsum())
    out = sma(close, 20)
    for t in (19, 50, 119):
        assert out.iloc[t] == pytest.approx(close.iloc[t - 19 : t + 1].mean())


def test_sma_window_longer_than_data_is_all_nan():
    assert sma(pd.Series([1.0, 2.0, 3.0]), 5).isna().all()


# ---------------------------------------------------------------- EMA ----------
def test_ema_hand_calculation():
    e = ema(pd.Series([10, 11, 12, 11, 13, 14], dtype=float), 3)  # alpha = 0.5
    assert e.iloc[:2].isna().all()
    assert e.iloc[2] == pytest.approx(11.0)  # seed = SMA of first 3
    assert e.iloc[3] == pytest.approx(11.0)  # .5*11 + .5*11
    assert e.iloc[4] == pytest.approx(12.0)  # .5*13 + .5*11
    assert e.iloc[5] == pytest.approx(13.0)  # .5*14 + .5*12


def test_ema_matches_pandas_ewm_reference():
    rng = np.random.default_rng(2)
    close = pd.Series(50 + rng.normal(0, 1, 200).cumsum())
    w = 12
    seeded = pd.concat([pd.Series([close.iloc[:w].mean()]), close.iloc[w:]], ignore_index=True)
    reference = seeded.ewm(span=w, adjust=False).mean().to_numpy()
    ours = ema(close, w).to_numpy()[w - 1 :]
    assert np.allclose(ours, reference)


def test_ema_reacts_faster_than_sma():
    close = pd.Series([100.0] * 30 + [120.0] * 5)
    # after a jump, the EMA (which weights recent prices more) sits above the SMA of the same window
    assert ema(close, 20).iloc[-1] > sma(close, 20).iloc[-1]


def test_invalid_window():
    with pytest.raises(ValueError):
        sma(pd.Series([1.0, 2.0]), 0)
    with pytest.raises(ValueError):
        ema(pd.Series([1.0, 2.0]), 0)


# ------------------------------------------------------- no look-ahead ----------
def test_features_do_not_use_future_data():
    rng = np.random.default_rng(3)
    close = 100 + rng.normal(0, 1, 150).cumsum()
    df = pd.DataFrame({"close": close, "volume": rng.integers(1000, 2000, 150)})
    full = build_ml_features(df)

    altered = df.copy()
    altered.loc[100:, "close"] = altered.loc[100:, "close"] * 3  # change the future only
    altered.loc[100:, "volume"] = 1
    changed = build_ml_features(altered)

    pd.testing.assert_frame_equal(full.iloc[:100], changed.iloc[:100])
    assert list(full.columns) == ML_FEATURES


# ------------------------------------------------------------- trend ------------
def test_uptrend_detected():
    close = [100 * (1.003**i) for i in range(300)]
    result, df = analyze_trend(prices_dict(close), "UP", "UP", "NASDAQ")
    assert result.trend == "Uptrend"
    assert result.score == 6
    assert result.trend_slope_pct_per_day > 0
    assert result.trend_strength_r2 > 0.95
    assert "sma_200" in df.columns


def test_downtrend_detected():
    close = [100 * (0.997**i) for i in range(300)]
    result, _ = analyze_trend(prices_dict(close), "DN", "DN", "NASDAQ")
    assert result.trend == "Downtrend"
    assert result.score == -6


def test_short_history_is_flagged_not_invented():
    close = [100 + i * 0.1 for i in range(40)]
    result, _ = analyze_trend(prices_dict(close), "NEW", "NEW", "NASDAQ")
    by_name = {c.name: c.result for c in result.checks}
    assert by_name["Price vs 200-day SMA"] == "unavailable"
    assert by_name["50-day vs 200-day SMA"] == "unavailable"
    assert result.trend == "Mixed"
    assert any("200-day" in line for line in result.summary)


def test_golden_cross_detected():
    close = [100 - i * 0.2 for i in range(250)] + [60 + i * 1.2 for i in range(150)]
    result, _ = analyze_trend(prices_dict(close), "X", "X", "NASDAQ")
    assert result.latest_cross is not None
    assert result.latest_cross.kind == "golden cross"


def test_returns_match_hand_calculation():
    close = [100.0] * 300
    close[-1] = 110.0
    result, _ = analyze_trend(prices_dict(close), "R", "R", "NASDAQ")
    one_month = next(r for r in result.returns if r.window == "1M")
    assert one_month.return_pct == pytest.approx(10.0)


def test_model_missing_is_handled(monkeypatch, tmp_path):
    from app.analysis import trend

    monkeypatch.setattr(trend, "MODEL_FILE", tmp_path / "none.joblib")
    result, _ = analyze_trend(prices_dict([100 + i for i in range(120)]), "M", "M", "NASDAQ")
    assert result.ml_signal.available is False


def test_empty_data_raises():
    with pytest.raises(ValueError):
        analyze_trend({"prices": []}, "E", "E", "NASDAQ")


def test_add_moving_averages_columns():
    df = add_moving_averages(pd.DataFrame({"close": np.arange(1.0, 301.0)}))
    for col in ("sma_20", "sma_50", "sma_200", "ema_12", "ema_20", "ema_26", "ema_50"):
        assert col in df.columns
