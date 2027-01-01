import math
import unittest
from unittest.mock import patch

from app.agents.specialist_agents import run_risk_agent
from app.analytics.financial_math import (
    compute_historical_volatility,
    compute_max_drawdown,
)


class TestRiskAgent(unittest.TestCase):
    def setUp(self):
        self.instrument = {
            "ticker": "RELIANCE",
            "companyName": "Reliance Industries Limited",
            "exchange": "NSE",
        }
        self.validation = {
            "dateFrom": "2026-01-01",
            "dateTo": "2026-02-15",
            "validRows": 30,
            "provider": "test-provider",
            "retrievedAt": "2026-02-15T12:00:00Z",
        }
        self.fundamental = {
            "status": "completed",
            "summary": "Fundamental assessment available.",
            "trendBias": "neutral",
            "dataGaps": [],
        }
        self.technical = {
            "status": "completed",
            "summary": "Technical assessment available.",
            "trendBias": "neutral",
            "dataGaps": [],
        }
        self.news = {
            "status": "completed",
            "summary": "News assessment available.",
            "trendBias": "neutral",
            "dataGaps": [],
        }
        self.bars = [
            {
                "date": f"2026-01-{i:02d}",
                "open": 100 + i,
                "high": 102 + i,
                "low": 99 + i,
                "close": 100 + i,
                "volume": 1000,
            }
            for i in range(1, 31)
        ]

    def run_agent(self, bars=None):
        return run_risk_agent(
            instrument=self.instrument,
            bars=self.bars if bars is None else bars,
            validation=self.validation,
            fundamental_output=self.fundamental,
            technical_output=self.technical,
            news_output=self.news,
            data_source_mode="demo",
        )

    def test_var_uses_interpolated_fifth_percentile(self):
        closes = [100.0]
        for i in range(1, 30):
            closes.append(closes[-1] * (1 + ((i % 7) - 3) / 100.0))

        bars = [
            {"date": f"2026-01-{i:02d}", "close": close}
            for i, close in enumerate(closes, start=1)
        ]

        result = self.run_agent(bars)
        metric = next(
            m for m in result["output"]["metrics"]
            if m["name"] == "Historical 1-Day VaR (95%)"
        )

        returns = [
            (closes[i] - closes[i - 1]) / closes[i - 1] * 100
            for i in range(1, len(closes))
        ]
        ordered = sorted(returns)
        position = 0.05 * (len(ordered) - 1)
        lower = int(position)
        fraction = position - lower
        expected = ordered[lower] + (
            ordered[min(lower + 1, len(ordered) - 1)] - ordered[lower]
        ) * fraction

        self.assertEqual(metric["status"], "computed")
        self.assertAlmostEqual(metric["value"], round(expected, 2))
        self.assertEqual(metric["formulaVersion"], "risk-v1.0")

    def test_var_unavailable_with_insufficient_history(self):
        result = self.run_agent(self.bars[:10])
        metric = next(
            m for m in result["output"]["metrics"]
            if m["name"] == "Historical 1-Day VaR (95%)"
        )
        self.assertEqual(metric["status"], "unavailable")
        self.assertIsNone(metric["value"])

    def test_invalid_prices_do_not_crash_risk_agent(self):
        invalid_bars = [
            {"date": "2026-01-01", "close": float("nan")},
            {"date": "2026-01-02", "close": float("inf")},
            {"date": "2026-01-03", "close": -10},
            {"date": "2026-01-04", "close": True},
        ]
        result = self.run_agent(invalid_bars)
        self.assertEqual(result["output"]["status"], "completed")
        self.assertTrue(all(
            metric["value"] is None or math.isfinite(metric["value"])
            for metric in result["output"]["metrics"]
        ))

    def test_malformed_gemini_output_is_safely_ignored(self):
        malformed = {
            "summary": ["not", "a", "string"],
            "sectorAndFinancialRisks": "not-a-list",
            "scenarios": {
                "bull": ["invalid"],
                "base": "Valid base scenario",
                "bear": None,
            },
            "limitations": [None, 123, " Valid limitation "],
        }

        with (
            patch(
                "app.agents.specialist_agents._is_gemini_enabled",
                return_value=True,
            ),
            patch(
                "app.agents.specialist_agents._generate_gemini_json",
                return_value=malformed,
            ),
        ):
            result = run_risk_agent(
                instrument=self.instrument,
                bars=self.bars,
                validation=self.validation,
                fundamental_output=self.fundamental,
                technical_output=self.technical,
                news_output=self.news,
                data_source_mode="live",
            )

        output = result["output"]
        self.assertEqual(output["status"], "completed")
        self.assertTrue(isinstance(output["summary"], str))
        self.assertLessEqual(len(output["summary"]), 1200)
        self.assertEqual(result["scenarios"]["base"], "Range-bound consolidation reflecting mixed fundamental, technical, and news signals over the observed 30-session window.")
        self.assertTrue(all(isinstance(x, str) for x in output["limitations"]))


if __name__ == "__main__":
    unittest.main()
