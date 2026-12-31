import math
import unittest

from app.analytics.financial_math import (
    build_technical_analysis,
    compute_ema,
    compute_fundamental_metrics,
    compute_historical_volatility,
    compute_macd,
    compute_max_drawdown,
    compute_rsi,
    compute_sma,
    validate_and_normalize_ohlcv,
)
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    normalize_email,
    verify_password,
)


class TestFinancialMathAndSecurity(unittest.TestCase):
    def test_ohlcv_validation_dedup_sort_and_invalid_drop(self) -> None:
        raw = [
            {"date": "2026-06-03", "open": 102, "high": 105, "low": 100, "close": 104, "volume": 1000},
            {"date": "2026-06-01", "open": 100, "high": 102, "low": 99, "close": 101, "volume": 900},
            {"date": "2026-06-01", "open": 100, "high": 103, "low": 99, "close": 102, "volume": 950},
            {"date": "2026-06-02", "open": -5, "high": 101, "low": 98, "close": 100, "volume": 500},
            {"date": "2026-06-04", "open": 104, "high": 106, "low": 103, "close": 105, "volume": None},
        ]
        res = validate_and_normalize_ohlcv(raw, provider="test", provenance="user_imported")
        self.assertTrue(res["summary"]["isValid"])
        self.assertEqual(res["summary"]["validRows"], 2)
        self.assertEqual(res["summary"]["duplicateDatesRemoved"], 1)
        self.assertEqual(res["summary"]["invalidRowsDropped"], 2)
        self.assertEqual([b["date"] for b in res["bars"]], ["2026-06-01", "2026-06-03"])

    def test_explicit_zero_volume_is_preserved(self) -> None:
        raw = [
            {"date": "2026-06-01", "open": 100, "high": 102, "low": 99, "close": 101, "volume": 0},
            {"date": "2026-06-02", "open": 101, "high": 103, "low": 100, "close": 102, "volume": 0},
        ]
        result = validate_and_normalize_ohlcv(raw, provider="test", provenance="user_imported")
        self.assertTrue(result["summary"]["isValid"])
        self.assertEqual([bar["volume"] for bar in result["bars"]], [0, 0])

    def test_technical_indicators_and_drawdown(self) -> None:
        closes = [100 + i * 0.5 + (2.0 if i % 4 == 0 else -1.0) for i in range(60)]
        bars = [
            {
                "date": f"2026-01-{(i % 28) + 1:02d}",
                "open": c - 0.5,
                "high": c + 1.5,
                "low": c - 1.5,
                "close": c,
                "volume": 100000,
            }
            for i, c in enumerate(closes)
        ]
        sma5 = compute_sma([10, 20, 30, 40, 50], 5)
        self.assertEqual(sma5[-1], 30.0)
        ema5 = compute_ema([10, 20, 30, 40, 50], 5)
        self.assertEqual(ema5[-1], 30.0)
        rsi = compute_rsi(closes, 14)
        self.assertIsNotNone(rsi[-1])
        self.assertTrue(0 <= float(rsi[-1]) <= 100)
        macd = compute_macd(closes)
        self.assertIsNotNone(macd["macd"][-1])
        self.assertIsNotNone(macd["signal"][-1])
        vol = compute_historical_volatility(closes)
        self.assertIsNotNone(vol)
        dd = compute_max_drawdown(bars)
        self.assertLessEqual(float(dd["maxDrawdownPct"]), 0.0)
        tech = build_technical_analysis(bars)
        self.assertIn(tech["trendBias"], {"bullish", "bearish", "mixed", "neutral"})

    def test_rsi_flat_rising_falling_and_insufficient_history(self) -> None:
        flat = compute_rsi([100.0] * 20, 14)
        rising = compute_rsi([float(i) for i in range(1, 21)], 14)
        falling = compute_rsi([float(21 - i) for i in range(1, 21)], 14)
        short = compute_rsi([100.0] * 14, 14)

        self.assertEqual(flat[-1], 50.0)
        self.assertEqual(rising[-1], 100.0)
        self.assertEqual(falling[-1], 0.0)
        self.assertTrue(all(value is None for value in short))

    def test_technical_chart_series_includes_ema_values(self) -> None:
        closes = [100.0 + i for i in range(60)]
        bars = [
            {
                "date": f"2026-01-{(i % 28) + 1:02d}",
                "open": close - 0.5,
                "high": close + 1.0,
                "low": close - 1.0,
                "close": close,
                "volume": 1000,
            }
            for i, close in enumerate(closes)
        ]
        result = build_technical_analysis(bars)
        self.assertEqual(len(result["chartSeries"]), len(bars))
        self.assertIsNotNone(result["chartSeries"][-1]["ema12"])
        self.assertIsNotNone(result["chartSeries"][-1]["ema26"])

    def test_fundamental_guardrails_zero_negative_eps(self) -> None:
        metrics, gaps = compute_fundamental_metrics({
            "currency": "INR",
            "currentPrice": 500.0,
            "eps": -12.0,
            "bookValuePerShare": 0.0,
            "netIncome": 100.0,
            "shareholdersEquity": 1000.0,
            "shareholdersEquityPrior": 1000.0,
            "totalDebt": 250.0,
            "revenue": 2000.0,
            "revenuePrior": 1800.0,
        })
        by_name = {m["name"]: m for m in metrics}
        self.assertEqual(by_name["P/E Ratio"]["status"], "not_meaningful")
        self.assertEqual(by_name["P/B Ratio"]["status"], "not_meaningful")
        self.assertEqual(by_name["Return on Equity (ROE)"]["value"], 10.0)
        self.assertTrue(any("P/E Ratio" in g for g in gaps))

    def test_fundamental_metrics_include_missing_data_gaps(self) -> None:
        metrics, gaps = compute_fundamental_metrics({
            "currency": "INR",
            "currentPrice": 100,
            "eps": 5,
            "bookValuePerShare": 20,
            "netIncome": 100,
            "shareholdersEquity": 500,
            "totalDebt": 100,
            "revenue": 1000,
            "revenuePrior": 800,
            "netIncomePrior": 80,
        })
        by_name = {metric["name"]: metric for metric in metrics}
        self.assertEqual(len(metrics), 8)
        self.assertEqual(by_name["Operating Margin"]["status"], "unavailable")
        self.assertEqual(by_name["Net Profit Margin"]["status"], "computed")
        self.assertEqual(by_name["Revenue Growth (YoY)"]["value"], 25.0)
        self.assertEqual(by_name["Net Income Growth (YoY)"]["value"], 25.0)
        self.assertTrue(any("Operating Margin" in gap for gap in gaps))
        self.assertTrue(all(metric["formulaVersion"] == "fund-v1.1" for metric in metrics))

    def test_fundamental_growth_non_positive_baselines(self) -> None:
        metrics, gaps = compute_fundamental_metrics({
            "currentPrice": 100,
            "eps": 5,
            "bookValuePerShare": 20,
            "netIncome": 50,
            "shareholdersEquity": 500,
            "totalDebt": 100,
            "revenue": 100,
            "revenuePrior": 0,
            "netIncomePrior": -20,
        })
        by_name = {metric["name"]: metric for metric in metrics}
        self.assertEqual(by_name["Revenue Growth (YoY)"]["status"], "not_meaningful")
        self.assertEqual(by_name["Net Income Growth (YoY)"]["status"], "not_meaningful")
        self.assertTrue(any("Revenue Growth" in gap for gap in gaps))
        self.assertTrue(any("Net Income Growth" in gap for gap in gaps))

    def test_fundamental_invalid_numeric_inputs_are_unavailable(self) -> None:
        metrics, gaps = compute_fundamental_metrics({
            "currentPrice": float("nan"),
            "eps": float("inf"),
            "bookValuePerShare": "not-a-number",
            "netIncome": True,
            "shareholdersEquity": 500,
            "totalDebt": 100,
            "revenue": 1000,
            "revenuePrior": 800,
            "netIncomePrior": 80,
        })
        by_name = {metric["name"]: metric for metric in metrics}
        self.assertEqual(by_name["P/E Ratio"]["status"], "unavailable")
        self.assertEqual(by_name["P/B Ratio"]["status"], "unavailable")
        self.assertEqual(by_name["Return on Equity (ROE)"]["status"], "unavailable")
        self.assertTrue(gaps)
        self.assertTrue(all(
            metric["value"] is None or math.isfinite(metric["value"])
            for metric in metrics
        ))

    def test_password_hashing_and_jwt_roundtrip(self) -> None:
        self.assertEqual(normalize_email("  Analyst@Example.COM "), "analyst@example.com")
        pw_hash = hash_password("StrongPass!2026")
        self.assertNotIn("StrongPass!2026", pw_hash)
        self.assertTrue(verify_password("StrongPass!2026", pw_hash))
        self.assertFalse(verify_password("WrongPass!2026", pw_hash))

        token = create_access_token(user_id="usr_123", email="analyst@example.com", session_id="sess_abc")
        claims = decode_access_token(token)
        self.assertIsNotNone(claims)
        assert claims is not None
        self.assertEqual(claims["sub"], "usr_123")
        self.assertEqual(claims["jti"], "sess_abc")


if __name__ == "__main__":
    unittest.main()
