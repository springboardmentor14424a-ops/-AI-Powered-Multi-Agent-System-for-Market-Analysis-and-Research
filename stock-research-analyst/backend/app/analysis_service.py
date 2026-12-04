"""Loads the data an analysis needs: annual fundamentals plus the latest share price."""
from . import fundamentals, market_data


def load_snapshot(symbol: str) -> dict:
    """Fundamentals are required (raises NoDataError/MarketDataError); the price is best-effort."""
    fund, f_at, f_fresh = fundamentals.get_fundamentals(symbol, "annual")
    snap = {
        "fund": fund, "fund_retrieved_at": f_at, "fund_fresh": f_fresh,
        "price": None, "price_date": None, "price_rows": 0, "price_retrieved_at": None, "price_fresh": False,
    }
    try:
        rows, p_at, p_fresh = market_data.get_history_with_meta(symbol, "1M")
        snap.update(price=rows[-1]["close"], price_date=rows[-1]["date"], price_rows=len(rows),
                    price_retrieved_at=p_at, price_fresh=p_fresh)
    except market_data.MarketDataError:
        pass  # ratios that need a price are reported as unavailable
    return snap
