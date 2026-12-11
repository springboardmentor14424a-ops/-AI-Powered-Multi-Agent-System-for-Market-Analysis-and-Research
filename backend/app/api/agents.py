from fastapi import APIRouter
from app.services.fundamental_agent import analyze_fundamentals
from app.services.news_agent import analyze_stock_news
from app.services.technical_agent import analyze_technicals
from app.services.supervisor_agent import generate_full_research_report

router = APIRouter(prefix="/api/agents", tags=["AI Research Agents"])


@router.get("/fundamental/{ticker}")
def get_fundamental(ticker: str, market: str = "NSE"):
    return analyze_fundamentals(ticker.upper(), market=market)


@router.get("/technical/{ticker}")
def get_technical(ticker: str, period: str = "6mo", market: str = "NSE"):
    return analyze_technicals(ticker.upper(), period=period, market=market)


@router.get("/news/{ticker}")
def get_news_sentiment(ticker: str, market: str = "NSE"):
    normalized_ticker = ticker.upper()
    if market.upper() == "NSE" and not normalized_ticker.endswith((".NS", ".BO")):
        normalized_ticker = f"{normalized_ticker}.NS"
    return analyze_stock_news(normalized_ticker, market=market.upper())


@router.get("/report/{ticker}")
def get_full_report(ticker: str, period: str = "6mo", market: str = "NSE"):
    return generate_full_research_report(ticker.upper(), period=period, market=market)