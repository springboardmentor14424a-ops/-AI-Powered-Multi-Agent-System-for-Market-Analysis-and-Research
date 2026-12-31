import pandas as pd

from ..analysis.risk import RiskAnalysis, analyze_risk
from ..analysis.trend import analyze_trend
from . import market_data
from .fundamental_agent import analyze_fundamentals
from .news_agent import analyze_company_news


def analyze_company_risk(ticker: str, market: str) -> RiskAnalysis:
    history = market_data.fetch_history(ticker, market, "5Y")
    symbol = history["symbol"]

    df = pd.DataFrame(history["prices"])
    if not df.empty:
        df["date"] = pd.to_datetime(df["date"])
        df = df.sort_values("date").set_index("date")

    technical_dict = None
    try:
        trend_out, df = analyze_trend(history, ticker.strip().upper(), symbol, market)
        technical_dict = trend_out.model_dump()
    except Exception:
        pass

    fundamental_dict = None
    try:
        fundamental_dict = analyze_fundamentals(ticker, market)
    except Exception:
        pass

    news_dict = None
    try:
        news_dict = analyze_company_news(ticker, market).model_dump()
    except Exception:
        pass

    return analyze_risk(
        close_df=df,
        ticker=ticker,
        symbol=symbol,
        market=market,
        fundamental=fundamental_dict,
        technical=technical_dict,
        news=news_dict,
    )
