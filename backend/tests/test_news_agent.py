import unittest
from unittest.mock import patch

from app.providers.market_provider import _news_title_relevance
from app.agents.specialist_agents import run_news_agent


class TestNewsRelevance(unittest.TestCase):
    def setUp(self):
        self.instrument = {
            "ticker": "TCS",
            "companyName": "Tata Consultancy Services Limited",
            "exchange": "NSE",
        }

    def test_company_name_match_is_high_relevance(self):
        self.assertEqual(
            _news_title_relevance(
                "Tata Consultancy Services wins major contract",
                self.instrument,
            ),
            "high",
        )

    def test_unrelated_company_is_rejected(self):
        self.assertIsNone(
            _news_title_relevance("Tecsys reports quarterly growth", self.instrument)
        )

    def test_foreign_ticker_context_is_rejected(self):
        self.assertIsNone(
            _news_title_relevance(
                "Axon Enterprise shares rise after earnings",
                self.instrument,
            )
        )

    def test_short_ticker_substring_is_rejected(self):
        self.assertIsNone(
            _news_title_relevance("New contexts drive market growth", self.instrument)
        )


class TestNewsAgent(unittest.TestCase):
    def setUp(self):
        self.instrument = {
            "ticker": "TCS",
            "companyName": "Tata Consultancy Services Limited",
            "exchange": "NSE",
        }
        self.items = [{
            "id": "rss-123",
            "headline": "Tata Consultancy Services reports strong growth",
            "publisher": "Example News",
            "url": "https://example.com/article",
            "publishedAt": None,
            "retrievedAt": "2026-12-31T00:00:00+00:00",
            "summary": "Company reports growth.",
            "sentiment": "neutral",
            "rationale": "Awaiting classification.",
            "relevance": "high",
        }]

    def test_empty_news_is_unavailable(self):
        result = run_news_agent(
            instrument=self.instrument,
            news_items=[],
            provider="google-news-rss",
            provider_warnings=[],
            data_source_mode="live",
        )
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["newsItems"], [])

    def test_ai_output_is_bounded_and_unknown_ids_ignored(self):
        ai_result = {
            "summary": "S" * 2000,
            "overallSentiment": "bullish",
            "classifications": [
                {
                    "id": "rss-123",
                    "sentiment": "positive",
                    "rationale": "R" * 500,
                },
                {
                    "id": "unknown-id",
                    "sentiment": "negative",
                    "rationale": "Injected unrelated classification",
                },
            ],
            "contradictions": ["C" * 500] * 8,
        }
        with patch("app.agents.specialist_agents._is_gemini_enabled", return_value=True), patch(
            "app.agents.specialist_agents._generate_gemini_json",
            return_value=ai_result,
        ):
            result = run_news_agent(
                instrument=self.instrument,
                news_items=self.items,
                provider="google-news-rss",
                provider_warnings=[],
                data_source_mode="live",
            )

        self.assertEqual(result["newsItems"][0]["sentiment"], "positive")
        self.assertEqual(len(result["newsItems"][0]["rationale"]), 300)
        self.assertEqual(len(result["summary"]), 1200)
        self.assertEqual(len(result["warnings"]), 5)
        self.assertTrue(all(len(w) <= 300 for w in result["warnings"]))

    def test_ai_failure_uses_deterministic_fallback(self):
        with patch("app.agents.specialist_agents._is_gemini_enabled", return_value=True), patch(
            "app.agents.specialist_agents._generate_gemini_json",
            side_effect=RuntimeError("provider unavailable"),
        ):
            result = run_news_agent(
                instrument=self.instrument,
                news_items=self.items,
                provider="google-news-rss",
                provider_warnings=[],
                data_source_mode="live",
            )

        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["newsItems"][0]["sentiment"], "positive")
        self.assertTrue(any("degraded" in w for w in result["warnings"]))


if __name__ == "__main__":
    unittest.main()
