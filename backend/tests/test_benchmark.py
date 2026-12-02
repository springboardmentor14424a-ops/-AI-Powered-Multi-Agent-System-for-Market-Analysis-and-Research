from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.main import app
from app.market_data import build_benchmark_comparison
from app.schemas import DataSourceInfo, MarketDataResponse, OHLCVBar

client = TestClient(app)


def _market_data(ticker: str, closes: list[float]) -> MarketDataResponse:
    start = date(2024, 1, 1)
    return MarketDataResponse(
        ticker=ticker,
        market="US",
        company_name=ticker,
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
            url=f"https://example.test/{ticker}",
            retrieved_at="2025-01-01T00:00:00Z",
        ),
    )


def test_benchmark_comparison_rebases_aligned_series_and_reports_relative_returns():
    stock = _market_data("EXMP", [100.0 + index for index in range(260)])
    benchmark = _market_data("^GSPC", [200.0 + index * 0.5 for index in range(260)])

    result = build_benchmark_comparison(stock, benchmark)

    assert result.benchmark_name == "S&P 500"
    assert result.points[0].stock_rebased == 100
    assert result.points[0].benchmark_rebased == 100
    assert result.returns[0].relative_strength_percent is not None
    assert result.returns[-1].horizon == "1y"
    assert result.returns[-1].relative_strength_percent > 0


def test_benchmark_comparison_explains_unavailable_long_horizon():
    stock = _market_data("EXMP", [100.0 + index for index in range(30)])
    benchmark = _market_data("^GSPC", [200.0 + index for index in range(30)])

    result = build_benchmark_comparison(stock, benchmark)

    assert result.returns[0].stock_return_percent is not None
    assert result.returns[-1].stock_return_percent is None
    assert result.returns[-1].reason
    assert any("1y relative return unavailable" in gap for gap in result.data_gaps)


def test_benchmark_endpoint_requires_authentication():
    response = client.get("/api/stocks/EXMP/benchmark?period=1y&market=US")

    assert response.status_code == 401
