import unittest

from app.providers.market_provider import (
    _map_yahoo_exchange,
    normalize_ticker_for_exchange,
    search_instruments,
)


class TestMarketProviderSearch(unittest.IsolatedAsyncioTestCase):
    def test_yahoo_exchange_mapping(self):
        cases = [
            ("NSI", "RELIANCE", "NSE"),
            ("NSE", "TCS", "NSE"),
            ("BSE", "TCS", "BSE"),
            ("BOM", "TCS", "BSE"),
            ("NMS", "AAPL", "NASDAQ"),
            ("NGM", "AAPL", "NASDAQ"),
            ("NCM", "AAPL", "NASDAQ"),
            ("NYQ", "JPM", "NYSE"),
            ("NYSE", "V", "NYSE"),
            ("ASE", "XYZ", "NYSE"),
            (None, "INFY.NS", "NSE"),
            (None, "TCS.BO", "BSE"),
            ("UNKNOWN", "XYZ", None),
        ]
        for code, symbol, expected in cases:
            with self.subTest(code=code, symbol=symbol):
                self.assertEqual(_map_yahoo_exchange(code, symbol), expected)

    def test_ticker_normalization_for_all_supported_exchanges(self):
        expected = {
            "NSE": ("RELIANCE", "RELIANCE.NS", "INR"),
            "BSE": ("TCS", "TCS.BO", "INR"),
            "NASDAQ": ("AAPL", "AAPL", "USD"),
            "NYSE": ("JPM", "JPM", "USD"),
        }
        tickers = {"NSE": "RELIANCE.NS", "BSE": "TCS.BO", "NASDAQ": "AAPL", "NYSE": "JPM"}
        for exchange, ticker in tickers.items():
            with self.subTest(exchange=exchange):
                result = normalize_ticker_for_exchange(ticker, exchange)
                self.assertEqual(
                    (result["localTicker"], result["providerSymbol"], result["currency"]),
                    expected[exchange],
                )

    async def test_canonical_search_respects_each_market_filter(self):
        expected = {
            "NSE": "RELIANCE.NS",
            "BSE": "RELIANCE.BO",
            "NASDAQ": "AAPL",
            "NYSE": "JPM",
        }
        for market, symbol in expected.items():
            with self.subTest(market=market):
                result = await search_instruments("", market)
                self.assertTrue(result["results"])
                self.assertTrue(all(row["exchange"] == market for row in result["results"]))
                self.assertIn(symbol, [row["providerSymbol"] for row in result["results"]])


if __name__ == "__main__":
    unittest.main()
