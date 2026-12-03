import asyncio
import pandas as pd
from fastapi.testclient import TestClient

from main import app
from database.connection import AsyncSessionLocal, engine
from routers.technical_agent import analyze_technical_trends, get_preprocessed_dataset_tickers
from services.technical_analysis import DISCLAIMER_TEXT, preprocess_ohlcv_dataframe


def test_preprocessing_pipeline():
    raw = pd.DataFrame([
        {"Date": "2024-01-01", "Open": 100, "High": 105, "Low": 98, "Close": 102, "Volume": 1000},
        {"Date": "2024-01-01", "Open": 100, "High": 105, "Low": 98, "Close": 102, "Volume": 1000},
        {"Date": "2024-01-02", "Open": None, "High": 99, "Low": 104, "Close": 103, "Volume": -50},
        {"Date": "2024-01-03", "Open": -10, "High": 108, "Low": 101, "Close": 106, "Volume": 1500},
    ])
    clean, summary = preprocess_ohlcv_dataframe(raw)
    assert summary["duplicates_removed"] == 1
    assert summary["clean_rows"] == 3
    assert summary["missing_values_handled"] >= 1
    assert summary["inconsistencies_corrected"] >= 2
    assert (clean["High"] >= clean["Low"]).all()
    assert (clean["Open"] > 0).all()
    assert (clean["Volume"] >= 0).all()
    print(f"  [PASS] Preprocessing check: {summary}")


async def test_agent_functions():
    tickers_res = await get_preprocessed_dataset_tickers()
    assert tickers_res["total"] == 98, f"Expected 98 stocks, got {tickers_res['total']}"
    print(f"  [PASS] Archive NIFTY training dataset ticker count: {tickers_res['total']}")

    async with AsyncSessionLocal() as session:
        for sym, mkt, inds in [
            ("RELIANCE.NS", "NSE", "sma,ema,rsi,macd,volatility"),
            ("TCS.NS", "NSE", "sma,ema,rsi,macd,volatility"),
            ("HDFCBANK.NS", "NSE", "sma,ema,rsi,macd,volatility"),
            ("AAPL", "NASDAQ", "sma,ema,rsi,macd,volatility"),
            ("MSFT", "NASDAQ", "sma,rsi"),
            ("NVDA", "NASDAQ", "sma,ema,rsi,macd,volatility"),
        ]:
            res = await analyze_technical_trends(
                sym,
                market=mkt,
                period="1y",
                source="live",
                indicators=inds,
                db=session,
            )
            cond = res["technical_conditions"]
            fc = res["price_forecast"]
            assert cond["overall_signal"] in ("Upward Trend", "Downward Trend", "Mixed Signals")
            assert cond["disclaimer"] == DISCLAIMER_TEXT
            assert len(res["chart_data"]) > 30
            assert res["preprocessing_report"]["data_integrity_score"] == "100%"
            assert fc["available"] is True, f"Forecast unavailable for {sym}"
            assert fc["warning"] == DISCLAIMER_TEXT
            expected_days = 21 if fc["stability"]["is_stable"] else 5
            assert fc["horizon_days"] == expected_days
            assert len(fc["points"]) == expected_days
            assert fc["benchmark_accuracy"]["price_accuracy_pct"] >= 90.0
            # Verify forecast curve actually moves dynamically (not a flat constant line)
            pts_closes = [p["predicted_close"] for p in fc["points"]]
            assert len(set(pts_closes)) >= 3, f"Forecast unexpectedly flat for {sym}: {pts_closes}"
            ind = res["indicators"]
            print(
                f"  [PASS] {sym} (Live API): {cond['overall_signal']} | "
                f"Stability={fc['stability']['stability_tier']} ({fc['horizon_short']}, {len(fc['points'])} pts, "
                f"Base={res['currency_symbol']}{fc['base_close']} -> Target={res['currency_symbol']}{fc['predicted_target_close']} [{fc['predicted_change_pct']:+}%], "
                f"BenchAcc={fc['benchmark_accuracy']['price_accuracy_pct']}%) | "
                f"RSI={ind['rsi']['value']} | Vol20D={ind['volatility']['rolling_short_ann_pct']}%"
            )
    await engine.dispose()


def test_http_endpoints():
    with TestClient(app) as client:
        r0 = client.get("/health")
        assert r0.status_code == 200

        r1 = client.get("/api/agent/technical/dataset/tickers")
        assert r1.status_code == 200
        assert r1.json()["total"] == 98

        r2 = client.get("/api/agent/technical/RELIANCE.NS?period=6mo&indicators=sma,ema,macd")
        assert r2.status_code == 200
        payload = r2.json()
        assert payload["ticker"] == "RELIANCE.NS"
        assert payload["technical_conditions"]["selected_indicators"] == ["sma", "ema", "macd"]
        assert payload["price_forecast"]["available"] is True
        assert payload["price_forecast"]["horizon_days"] in (5, 21)
        assert payload["price_forecast"]["warning"] == DISCLAIMER_TEXT
        assert len(payload["chart_data"]) == 126
        print(
            f"  [PASS] HTTP API /api/agent/technical/RELIANCE.NS: {payload['technical_conditions']['overall_signal']} | "
            f"Forecast={payload['price_forecast']['horizon_label']} ({len(payload['chart_data'])} hist bars)"
        )


if __name__ == "__main__":
    print("=" * 70)
    print("VERIFICATION SUITE: MODULE 4 — TECHNICAL ANALYSIS AGENT & ML FORECAST")
    print("=" * 70)
    test_preprocessing_pipeline()
    asyncio.run(test_agent_functions())
    test_http_endpoints()
    print("=" * 70)
    print("ALL MODULE 4 CHECKS PASSED SUCCESSFULLY!")
    print("=" * 70)
