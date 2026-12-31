import json
import math

import joblib
import numpy as np
import pandas as pd
import pytest
from sklearn.dummy import DummyRegressor

from app.analysis import forecast as fc
from app.analysis.trend import ML_FEATURES, build_ml_features


def prices(n=300, seed=1, vol=0.01):
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, vol, n)))
    idx = pd.bdate_range("2024-01-01", periods=n)
    return pd.DataFrame({"close": close, "volume": 1000.0}, index=idx)


def install_model(tmp_path, monkeypatch, z=0.5, beats_naive=True):
    """Write a tiny fake model (always predicts z) plus metrics, and point the module at them."""
    bundle = {"models": {}, "clip_lo": {f: -1e9 for f in ML_FEATURES}, "clip_hi": {f: 1e9 for f in ML_FEATURES}}
    metrics = {"horizons": {}}
    X = pd.DataFrame(np.zeros((5, len(ML_FEATURES))), columns=ML_FEATURES)
    for days in fc.HORIZONS.values():
        bundle["models"][days] = DummyRegressor(strategy="constant", constant=z).fit(X, np.zeros(5))
        metrics["horizons"][str(days)] = {
            "best_model": "Dummy", "test_mae_pct": 2.0 if beats_naive else 3.0, "naive_mae_pct": 2.5,
            "direction_accuracy": 0.55, "direction_baseline": 0.53, "band_z_low": -1.2, "band_z_high": 1.2,
            "band_coverage": 0.8, "n_rows": 1000, "results": [],
        }
    joblib.dump(bundle, tmp_path / "m.joblib")
    (tmp_path / "m.json").write_text(json.dumps(metrics))
    monkeypatch.setattr(fc, "MODEL_FILE", tmp_path / "m.joblib")
    monkeypatch.setattr(fc, "METRICS_FILE", tmp_path / "m.json")
    monkeypatch.setitem(fc._cache, "mtime", None)


def test_missing_model_is_reported_not_faked(tmp_path, monkeypatch):
    monkeypatch.setattr(fc, "MODEL_FILE", tmp_path / "nope.joblib")
    out = fc.forecast_price(prices(), "1W")
    assert out.available is False and "ml/price_forecast.ipynb" in out.note and out.predicted_price is None


def test_predicted_price_matches_independent_calculation(tmp_path, monkeypatch):
    install_model(tmp_path, monkeypatch, z=0.5)
    df = prices()
    out = fc.forecast_price(df, "2W")
    vol = float(build_ml_features(df)["volatility_20"].iloc[-1])
    r = 0.5 * vol * math.sqrt(10)
    last = float(df["close"].iloc[-1])
    assert out.predicted_price == pytest.approx(last * math.exp(r), abs=0.01)
    assert out.low_price == pytest.approx(last * math.exp(r - 1.2 * vol * math.sqrt(10)), abs=0.01)
    assert out.high_price == pytest.approx(last * math.exp(r + 1.2 * vol * math.sqrt(10)), abs=0.01)
    assert out.low_price < out.predicted_price < out.high_price


def test_path_has_one_point_per_business_day_and_ends_at_the_prediction(tmp_path, monkeypatch):
    install_model(tmp_path, monkeypatch)
    df = prices()
    for key, days in fc.HORIZONS.items():
        out = fc.forecast_price(df, key)
        assert len(out.path) == days == out.horizon_days
        dates = pd.to_datetime([p.date for p in out.path])
        assert dates[0] > df.index[-1] and all(d.weekday() < 5 for d in dates)
        assert out.path[-1].price == pytest.approx(out.predicted_price, abs=0.01)
        widths = [p.high - p.low for p in out.path]
        assert widths == sorted(widths)  # the band only widens with time


@pytest.mark.parametrize("z,level", [(2.0, "growth"), (-2.0, "decline"), (0.0, "flat")])
def test_alert_level_follows_predicted_change(tmp_path, monkeypatch, z, level):
    install_model(tmp_path, monkeypatch, z=z)
    out = fc.forecast_price(prices(vol=0.02), "1M")
    assert out.alert.level == level


def test_alert_always_carries_the_it_can_be_wrong_warning(tmp_path, monkeypatch):
    install_model(tmp_path, monkeypatch)
    out = fc.forecast_price(prices(), "1W")
    assert "can be wrong" in out.alert.disclaimer and "only a prediction" in out.alert.disclaimer
    assert "typical error" in out.alert.message


def test_alert_admits_when_model_does_not_beat_guessing_no_change(tmp_path, monkeypatch):
    install_model(tmp_path, monkeypatch, beats_naive=False)
    out = fc.forecast_price(prices(), "1W")
    assert out.quality.beats_naive is False and "did not beat" in out.alert.message
    install_model(tmp_path, monkeypatch, beats_naive=True)
    assert fc.forecast_price(prices(), "1W").quality.beats_naive is True


def test_forecast_uses_only_past_data(tmp_path, monkeypatch):
    install_model(tmp_path, monkeypatch)
    df = prices(300)
    base = fc.forecast_price(df.iloc[:250], "1W")
    changed = df.copy()
    changed.iloc[250:, changed.columns.get_loc("close")] *= 3
    assert fc.forecast_price(changed.iloc[:250], "1W").predicted_price == base.predicted_price


def test_short_history_and_flat_price_are_unavailable(tmp_path, monkeypatch):
    install_model(tmp_path, monkeypatch)
    assert fc.forecast_price(prices(30), "1W").available is False
    flat = prices(); flat["close"] = 50.0
    assert fc.forecast_price(flat, "1W").available is False


def test_bad_horizon_and_empty_data_raise(tmp_path, monkeypatch):
    install_model(tmp_path, monkeypatch)
    with pytest.raises(ValueError):
        fc.forecast_price(prices(), "5Y")
    with pytest.raises(ValueError):
        fc.forecast_price(pd.DataFrame({"close": [], "volume": []}), "1W")


def test_centre_line_grows_evenly_towards_the_prediction(tmp_path, monkeypatch):
    install_model(tmp_path, monkeypatch, z=1.0)
    df = prices()
    out = fc.forecast_price(df, "1W")
    vol = float(build_ml_features(df)["volatility_20"].iloc[-1])
    r, last = 1.0 * vol * math.sqrt(5), float(df["close"].iloc[-1])
    for t, point in enumerate(out.path, start=1):
        assert point.price == pytest.approx(last * math.exp(r * t / 5), abs=0.01)


def test_forecast_all_gives_four_horizons_in_order(tmp_path, monkeypatch):
    install_model(tmp_path, monkeypatch, z=0.5)
    df = prices()
    out = fc.forecast_all(df)
    assert out.available and [p.horizon for p in out.points] == ["1W", "2W", "3W", "1M"]
    assert [p.days for p in out.points] == [5, 10, 15, 21]
    dates = [p.date for p in out.points]
    assert dates == sorted(dates) and dates[0] > out.as_of
    for p in out.points:
        assert p.low < p.price < p.high
        assert p.change_pct == pytest.approx((p.price / out.last_close - 1) * 100, abs=0.02)
    assert out.points[0].price == pytest.approx(fc.forecast_price(df, "1W").predicted_price)


def test_forecast_all_unavailable_without_model_or_with_short_history(tmp_path, monkeypatch):
    monkeypatch.setattr(fc, "MODEL_FILE", tmp_path / "nope.joblib")
    out = fc.forecast_all(prices())
    assert out.available is False and out.points == [] and out.note
    install_model(tmp_path, monkeypatch)
    assert fc.forecast_all(prices(30)).available is False
