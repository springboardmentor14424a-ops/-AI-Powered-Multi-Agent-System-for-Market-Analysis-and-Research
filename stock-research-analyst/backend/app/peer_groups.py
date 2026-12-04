"""Curated peer groups (companies in the same industry on the same market) for peer comparison."""

PEER_GROUPS: dict[str, dict[str, list[str]]] = {
    "IT services (India)": {"NSE": ["TCS", "INFY", "WIPRO"], "BSE": ["TCS", "INFY", "WIPRO"]},
    "Banks (India)": {"NSE": ["HDFCBANK", "ICICIBANK", "SBIN"], "BSE": ["HDFCBANK", "ICICIBANK", "SBIN"]},
    "FMCG (India)": {"NSE": ["ITC", "HINDUNILVR"]},
    "Large-cap technology (US)": {"NASDAQ": ["AAPL", "MSFT", "GOOGL", "META", "NVDA", "AMD", "INTC"]},
    "Consumer staples and retail (US)": {"NYSE": ["KO", "PG", "WMT"]},
    "Banks and payments (US)": {"NYSE": ["JPM", "V"]},
}


def default_peers(ticker: str, market: str, limit: int = 4) -> tuple[str | None, list[str]]:
    """(group name, peer tickers on the same market). Empty list when no group fits."""
    for name, markets in PEER_GROUPS.items():
        members = markets.get(market, [])
        if ticker in members:
            return name, [t for t in members if t != ticker][:limit]
    return None, []
