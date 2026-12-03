import os
os.environ["DISABLE_SQLALCHEMY_CEXT"] = "1"
os.environ["ENABLE_LIVE_FINANCE_API"] = "0"

from fastapi.testclient import TestClient
from app.main import app
from app.services.technical_analyzer import TechnicalAnalysisEngine
from app.services.agent_engine import TechnicalAgent


def test_technical_engine_catalog():
    res = TechnicalAnalysisEngine.analyze(ticker="RELIANCE", market="NSE", period="6 Months")
    assert res["ticker"] == "RELIANCE"
    assert res["overall_signal"] in ["Upward Trend", "Downward Trend", "Mixed Signals"]
    assert "should not be treated as guaranteed predictions" in res["disclaimer"]

    inds = res["indicators"]
    assert inds["sma"]["sma_20"] is not None
    assert inds["sma"]["sma_50"] is not None
    assert inds["ema"]["ema_12"] is not None
    assert inds["ema"]["ema_26"] is not None
    assert 0 <= inds["rsi"]["rsi_14"] <= 100
    assert inds["macd"]["macd_line"] is not None
    assert inds["macd"]["signal_line"] is not None
    assert inds["volatility"]["annualized_volatility_pct"] > 0
    assert inds["volatility"]["atr_14"] > 0
    assert len(res["conditions"]) >= 5
    assert len(res["chart_series"]) == res["data_points_count"]

    ai_pred = res["ai_prediction"]
    assert ai_pred["horizon_days"] == 4
    assert len(ai_pred["projected_points"]) == 4
    assert "assumption" in ai_pred["alert_message"].lower()
    assert "not sure" in ai_pred["alert_message"].lower()
    for pt in ai_pred["projected_points"]:
        assert pt["is_prediction"] is True
        assert pt["lower_bound"] <= pt["close"] <= pt["upper_bound"]
        assert pt["rsi_14"] is not None
        assert pt["macd_line"] is not None

    print(
        f"[PASS] Catalog Technical Analysis (RELIANCE): signal={res['overall_signal']}, "
        f"RSI={inds['rsi']['rsi_14']}, Vol={inds['volatility']['annualized_volatility_pct']}%, "
        f"AI 4D={ai_pred['forecast_bias']} ({ai_pred['projected_change_pct']}%)"
    )


def test_custom_uptrend_and_downtrend():
    # Uptrend 40 bars
    up_points = [
        {
            "date": f"2026-01-{(i % 28) + 1:02d}",
            "open": 100 + i * 2.0,
            "high": 102 + i * 2.0,
            "low": 99 + i * 2.0,
            "close": 101 + i * 2.0,
            "volume": 1000000,
        }
        for i in range(40)
    ]
    up_res = TechnicalAnalysisEngine.analyze(
        ticker="TESTUP",
        market="NSE",
        period="3 Months",
        custom_ohlcv={"ticker": "TESTUP", "market": "NSE", "currency": "INR", "points": up_points},
    )
    assert up_res["overall_signal"] == "Upward Trend"
    assert up_res["indicators"]["sma"]["sma_50"] is None  # Gracefully handles <50 bars
    assert up_res["indicators"]["rsi"]["rsi_14"] > 70
    assert up_res["indicators"]["macd"]["macd_line"] > 0
    print(f"[PASS] Custom Uptrend Edge Case (<50 bars): signal={up_res['overall_signal']}, RSI={up_res['indicators']['rsi']['rsi_14']}")

    # Downtrend 40 bars
    down_points = [
        {
            "date": f"2026-01-{(i % 28) + 1:02d}",
            "open": 200 - i * 2.0,
            "high": 201 - i * 2.0,
            "low": 198 - i * 2.0,
            "close": 199 - i * 2.0,
            "volume": 1000000,
        }
        for i in range(40)
    ]
    down_res = TechnicalAnalysisEngine.analyze(
        ticker="TESTDN",
        market="NASDAQ",
        period="3 Months",
        custom_ohlcv={"ticker": "TESTDN", "market": "NASDAQ", "currency": "USD", "points": down_points},
    )
    assert down_res["overall_signal"] == "Downward Trend"
    assert down_res["indicators"]["rsi"]["rsi_14"] < 30
    assert down_res["indicators"]["macd"]["macd_line"] < 0
    print(f"[PASS] Custom Downtrend Edge Case: signal={down_res['overall_signal']}, RSI={down_res['indicators']['rsi']['rsi_14']}")


def test_api_endpoints_and_agent():
    client = TestClient(app)
    r_get = client.get("/api/v1/market/technical-analysis/INFY?market=NSE&period=6%20Months")
    assert r_get.status_code == 200
    data = r_get.json()
    assert data["ticker"] == "INFY"
    assert "chart_series" in data and len(data["chart_series"]) > 0
    print(f"[PASS] GET /api/v1/market/technical-analysis/INFY -> HTTP 200 ({len(data['chart_series'])} bars)")

    r_post = client.post(
        "/api/v1/market/technical-analysis/analyze",
        json={
            "ticker": "CUSTOM",
            "market": "NASDAQ",
            "period": "1 Month",
            "points": [
                {"date": f"2026-02-{i+1:02d}", "open": 100 + i, "high": 102 + i, "low": 99 + i, "close": 101 + i, "volume": 500000}
                for i in range(25)
            ],
        },
    )
    assert r_post.status_code == 200
    assert r_post.json()["ticker"] == "CUSTOM"
    print("[PASS] POST /api/v1/market/technical-analysis/analyze -> HTTP 200")

    agent_out = TechnicalAgent.analyze("TCS", 4120.25, "6 Months", market="NSE")
    assert agent_out["agent_name"] == "Technical Agent"
    assert "sma_20" in agent_out and "macd_signal" in agent_out and "disclaimer" in agent_out
    print(f"[PASS] TechnicalAgent.analyze -> {agent_out['overall_signal']}, MACD={agent_out['macd_signal']}")


if __name__ == "__main__":
    test_technical_engine_catalog()
    test_custom_uptrend_and_downtrend()
    test_api_endpoints_and_agent()
    print("ALL TECHNICAL ANALYSIS AGENT TESTS PASSED!")
