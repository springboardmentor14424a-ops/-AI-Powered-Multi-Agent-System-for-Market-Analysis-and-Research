from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from hypothesis import given, settings, strategies as st

from app import main
from app.market_data import YFinanceError
from app.main import app
from app.schemas import DataSourceInfo, MarketDataResponse, OHLCVBar
from app.technical_analysis import build_technical_analysis

client = TestClient(app)


def _market_data(closes: list[float]) -> MarketDataResponse:
    start = date(2025, 1, 1)
    return MarketDataResponse(
        ticker="EXMP",
        market="US",
        company_name="Example Corp",
        currency="USD",
        period="1y",
        prices=[
            OHLCVBar(
                date=start + timedelta(days=index),
                open=close,
                high=close * 1.01,
                low=close * 0.99,
                close=close,
                volume=100,
            )
            for index, close in enumerate(closes)
        ],
        warnings=[],
        source=DataSourceInfo(
            provider="Test provider",
            url="https://example.test/EXMP/",
            retrieved_at="2025-01-01T00:00:00Z",
        ),
    )


def test_technical_analysis_calculates_trend_indicators_and_series():
    result = build_technical_analysis(_market_data([float(value) for value in range(1, 201)]))

    assert result.trend == "upward"
    assert result.indicators.sma_20 == 190.5
    assert result.indicators.sma_50 == 175.5
    assert result.indicators.sma_200 == 100.5
    assert result.indicators.rsi_14 == 100
    assert result.indicators.macd is not None
    assert result.indicators.macd_signal is not None
    assert result.series[0].sma_20 is None
    assert result.series[-1].volatility_20d_percent is not None
    assert "Price is above SMA 200." in result.conditions
    assert "annualized" in result.methodology


def test_technical_analysis_handles_flat_prices_and_reports_insufficient_history():
    result = build_technical_analysis(_market_data([10.0] * 15))

    assert result.indicators.rsi_14 == 50
    assert result.indicators.sma_20 is None
    assert result.indicators.volatility_20d_percent is None
    assert result.trend == "mixed"
    assert any("SMA 20 requires 20 closing prices" in gap for gap in result.data_gaps)
    assert not any("RSI 14 requires at least 15 closing prices" in gap for gap in result.data_gaps)


def test_technical_analysis_reports_flat_market_volatility_as_zero():
    result = build_technical_analysis(_market_data([25.0] * 21))

    assert result.indicators.volatility_20d_percent == 0


def test_technical_analysis_returns_aligned_extended_chart_and_weighted_rules():
    result = build_technical_analysis(_market_data([float(value) for value in range(1, 41)]))

    assert len(result.chart_data) == len(result.series) == 40
    assert result.chart_data == result.series
    assert result.series[-1].open is not None
    assert result.series[-1].high is not None
    assert result.series[-1].low is not None
    assert result.indicators.atr_14 is not None
    assert result.indicators.bollinger_upper >= result.indicators.bollinger_middle
    assert result.indicators.bollinger_middle >= result.indicators.bollinger_lower
    assert result.score_breakdown
    assert all(rule.weight == 1.0 and rule.triggered for rule in result.score_breakdown)
    assert result.confidence_percent is not None
    assert result.indicators.volatility_1y_percent is None


@given(
    st.lists(
        st.floats(min_value=0.1, max_value=10_000, allow_nan=False, allow_infinity=False),
        min_size=1,
        max_size=260,
    )
)
@settings(max_examples=30, deadline=None)
def test_indicator_lengths_warmups_bounds_and_bollinger_order(closes):
    result = build_technical_analysis(_market_data(closes))

    assert len(result.series) == len(closes)
    assert len(result.chart_data) == len(closes)
    assert all(point.sma_20 is None for point in result.series[:19])
    assert all(point.sma_20 is not None for point in result.series[19:])
    assert all(point.rsi_14 is None for point in result.series[:14])
    assert all(
        point.rsi_14 is None or 0 <= point.rsi_14 <= 100
        for point in result.series
    )
    for point in result.series:
        if point.bollinger_middle is not None:
            assert point.bollinger_upper >= point.bollinger_middle >= point.bollinger_lower


def test_technical_analysis_rejects_nonpositive_closing_prices():
    with pytest.raises(YFinanceError, match="nonpositive closing prices"):
        build_technical_analysis(_market_data([10.0, 0.0, 11.0]))


def test_technical_analysis_endpoint_requires_authentication():
    response = client.post(
        "/api/research/technical",
        json={"ticker": "EXMP", "market": "US", "period": "1y"},
    )

    assert response.status_code == 401


def test_technical_analysis_endpoint_returns_indicator_series(monkeypatch):
    expected = build_technical_analysis(_market_data([float(value) for value in range(1, 41)]))
    monkeypatch.setitem(app.dependency_overrides, main.current_user, lambda: object())
    monkeypatch.setattr(main, "run_technical_analysis", lambda _payload: expected)

    response = client.post(
        "/api/research/technical",
        json={"ticker": "EXMP", "market": "US", "period": "1y"},
    )

    assert response.status_code == 200
    assert response.json()["trend"] == "upward"
    assert len(response.json()["series"]) == 40
    assert response.json()["indicators"]["rsi_14"] == 100
