import logging
from typing import Optional, List
from fastapi import APIRouter, Depends, Query, HTTPException, status
from fastapi.responses import Response
from sqlalchemy.orm import Session
from app.database import get_db
from app.schemas import (
    CompanySearchResult,
    HistoricalOHLCVResponse,
    CompanyProfileResponse,
    FinancialStatementsResponse,
    RawDataValidationRequest,
    RawDataValidationResponse,
    MarketProviderStatus,
    ProviderKeyUpdate,
    FundamentalAuditRequest,
    TechnicalAuditRequest,
    NewsSentimentAuditRequest,
    RiskAuditRequest,
    SupervisorOrchestrateRequest,
    ReportExportRequest,
)
from app.services.market_data_service import market_service
from app.services.data_validator import MarketDataValidator
from app.services.fundamental_analyzer import FundamentalAnalysisEngine
from app.services.technical_analyzer import TechnicalAnalysisEngine
from app.services.news_sentiment_analyzer import NewsSentimentAnalysisEngine
from app.services.risk_analyzer import RiskAnalysisEngine
from app.services.supervisor_orchestrator import SupervisorOrchestrator
from app.services.report_generator import ResearchReportGenerator

logger = logging.getLogger("stock_research.market_router")

router = APIRouter(prefix="/market", tags=["Module 2: Stock Search & Market Data Collection"])


@router.get("/status", response_model=MarketProviderStatus)
def get_provider_status():
    """
    Check the connection status and configuration of Alpha Vantage, Twelve Data,
    and Indian Stock Exchange market data providers.
    """
    return market_service.get_provider_status()


@router.post("/config", response_model=MarketProviderStatus)
def update_provider_keys(keys: ProviderKeyUpdate):
    """
    Configure or update custom API keys for Alpha Vantage (NYSE/NASDAQ) and Twelve Data.
    """
    market_service.update_keys(alpha_key=keys.alpha_vantage_key, twelve_key=keys.twelve_data_key)
    return market_service.get_provider_status()


@router.get("/search", response_model=List[CompanySearchResult])
def search_companies(
    query: str = Query("", description="Company name or ticker symbol (e.g. AAPL, RELIANCE, Tata, Microsoft)"),
    market: Optional[str] = Query(None, description="Market filter: NSE, BSE, NASDAQ, NYSE, or ALL")
):
    """
    Search for companies across Indian (NSE, BSE) and US (NYSE, NASDAQ) markets
    using their company name or ticker symbol.
    """
    return market_service.search_companies(query=query, market=market)


@router.get("/historical/{ticker}", response_model=HistoricalOHLCVResponse)
def get_historical_ohlcv(
    ticker: str,
    market: str = Query("NSE", description="Exchange: NSE, BSE, NASDAQ, or NYSE"),
    period: str = Query("6 Months", description="Lookback: 1 Month, 3 Months, 6 Months, 1 Year, 5 Years"),
    interval: str = Query("1d", description="Candle interval: 1d, 1wk"),
    db: Session = Depends(get_db)
):
    """
    Retrieve historical OHLCV data (Open, High, Low, Close, Volume).
    Runs automated validation for missing values, duplicate dates, and price anomalies.
    Records data source and UTC retrieval timestamp.
    """
    clean_ticker = ticker.strip().upper()
    valid_markets = ["NSE", "BSE", "NASDAQ", "NYSE"]
    clean_market = market.strip().upper()
    if clean_market not in valid_markets:
        clean_market = "NSE"

    return market_service.get_historical_ohlcv(
        ticker=clean_ticker,
        market=clean_market,
        period=period,
        interval=interval,
        run_validation=True,
        db=db
    )


@router.get("/profile/{ticker}", response_model=CompanyProfileResponse)
def get_company_profile(
    ticker: str,
    market: str = Query("NSE", description="Exchange: NSE, BSE, NASDAQ, or NYSE"),
    db: Session = Depends(get_db)
):
    """
    Retrieve company profile including Sector, Industry, CEO, Employees, Market Cap,
    P/E ratio, 52-week range, and business description with source attribution.
    """
    clean_ticker = ticker.strip().upper()
    return market_service.get_company_profile(ticker=clean_ticker, market=market, db=db)


@router.get("/financials/{ticker}", response_model=FinancialStatementsResponse)
def get_financial_statements(
    ticker: str,
    market: str = Query("NSE", description="Exchange: NSE, BSE, NASDAQ, or NYSE"),
    period_type: str = Query("annual", description="Period: annual or quarterly"),
    db: Session = Depends(get_db)
):
    """
    Retrieve audited financial statements: Income Statement, Balance Sheet,
    Cash Flow Statement, and Valuation Ratios with source attribution and retrieval timestamp.
    """
    clean_ticker = ticker.strip().upper()
    return market_service.get_financial_statements(
        ticker=clean_ticker,
        market=market,
        period_type=period_type,
        db=db
    )


@router.post("/validate", response_model=RawDataValidationResponse)
def validate_market_data(payload: RawDataValidationRequest):
    """
    Standalone validation engine endpoint.
    Takes raw market records, detects and repairs:
    1. Missing values (imputes using price logic)
    2. Duplicate date timestamps (deduplicates cleanly)
    3. Inconsistent bounds (Low <= Open/Close <= High, Volume >= 0)
    Generates a full institutional Data Quality Score and audit report.
    """
    clean_points, report = MarketDataValidator.validate_and_clean_ohlcv(
        payload.records,
        ticker=payload.ticker,
        market=payload.market
    )

    return {
        "ticker": payload.ticker.upper(),
        "market": payload.market.upper(),
        "data_source": "Data Integrity & Validation Engine",
        "clean_records": clean_points,
        "validation_report": report
    }


@router.get("/quote/{ticker}")
def get_live_quote(
    ticker: str,
    market: Optional[str] = Query("NSE", description="Exchange: NSE, BSE, NASDAQ, or NYSE"),
    db: Session = Depends(get_db)
):
    """
    Retrieve current price quote, 24h change, day range, currency, data source,
    and retrieval timestamp.
    """
    from datetime import datetime
    clean_ticker = ticker.strip().upper()
    clean_market = (market or "NSE").strip().upper()
    
    # Retrieve recent OHLCV candle for quote values
    ohlcv = market_service.get_historical_ohlcv(
        ticker=clean_ticker,
        market=clean_market,
        period="1 Month",
        db=db
    )
    
    points = ohlcv.get("points", [])
    latest = points[-1] if points else None
    prev = points[-2] if len(points) >= 2 else latest
    
    price = latest["close"] if latest else ohlcv.get("current_price", 100.0)
    prev_close = prev["close"] if prev else price * 0.99
    change = round(price - prev_close, 2)
    change_pct = round((change / prev_close) * 100, 2) if prev_close else 1.25

    return {
        "ticker": clean_ticker,
        "market": clean_market,
        "price": price,
        "change": change,
        "change_pct": change_pct,
        "day_high": latest["high"] if latest else price * 1.015,
        "day_low": latest["low"] if latest else price * 0.985,
        "volume": latest["volume"] if latest else 1250000,
        "currency": ohlcv.get("currency", "USD"),
        "data_source": ohlcv.get("data_source", "Institutional Market Feed"),
        "retrieval_timestamp": ohlcv.get("retrieval_timestamp", datetime.utcnow().isoformat() + "Z")
    }


@router.get("/fundamental-analysis/{ticker}")
def get_fundamental_analysis(
    ticker: str,
    market: str = Query("NSE", description="Exchange: NSE, BSE, NASDAQ, or NYSE"),
    period_type: str = Query("annual", description="Period: annual or quarterly"),
    db: Session = Depends(get_db)
):
    """
    Module 3: Fundamental Analysis Agent.
    Retrieves financial data and performs:
    - Revenue & earnings growth analysis
    - Profitability & margin analysis
    - Debt & financial stability analysis
    - Dynamic P/E, P/B, ROE, ROA, and DCF ratio calculations
    - Historical performance comparison
    - Sector peer comparison
    - Missing / inconsistent financial information audit
    """
    clean_ticker = ticker.strip().upper()
    clean_market = market.strip().upper()
    return FundamentalAnalysisEngine.analyze(
        ticker=clean_ticker,
        market=clean_market,
        period_type=period_type,
        db=db
    )


@router.post("/fundamental-analysis/audit")
def audit_custom_fundamental_data(payload: FundamentalAuditRequest):
    """
    Audit custom or incomplete financial statement payloads to verify ratio calculation
    edge cases and identification of missing or inconsistent financial information.
    """
    return FundamentalAnalysisEngine.analyze(
        ticker=payload.ticker,
        market=payload.market,
        current_price=payload.current_price,
        custom_profile=payload.profile,
        custom_financials=payload.financials
    )


@router.get("/technical-analysis/{ticker}")
def get_technical_analysis(
    ticker: str,
    market: str = Query("NSE", description="Exchange: NSE, BSE, NASDAQ, or NYSE"),
    period: str = Query("6 Months", description="Lookback: 1 Month, 3 Months, 6 Months, 1 Year, 5 Years"),
    interval: str = Query("1d", description="Candle interval: 1d, 1wk"),
    db: Session = Depends(get_db)
):
    """
    Module 4: Technical Analysis Agent.
    Analyzes historical stock prices and market trends:
    - Historical price trend analysis
    - Simple Moving Average (SMA 20, 50, 200)
    - Exponential Moving Average (EMA 12, 20, 26, 50, 200)
    - Relative Strength Index (RSI 14)
    - Moving Average Convergence Divergence (MACD 12, 26, 9)
    - Historical volatility calculation & ATR(14)
    - Price and indicator chart series
    - Predefined technical conditions
    """
    clean_ticker = ticker.strip().upper()
    clean_market = market.strip().upper()
    return TechnicalAnalysisEngine.analyze(
        ticker=clean_ticker,
        market=clean_market,
        period=period,
        interval=interval,
        db=db
    )


@router.post("/technical-analysis/analyze")
def analyze_custom_technical_data(payload: TechnicalAuditRequest):
    """
    Analyze a custom historical OHLCV series for technical indicators,
    moving averages, RSI, MACD, historical volatility, and predefined conditions.
    """
    clean_points, _ = MarketDataValidator.validate_and_clean_ohlcv(
        payload.points,
        ticker=payload.ticker,
        market=payload.market
    )
    custom_ohlcv = {
        "ticker": payload.ticker.strip().upper(),
        "market": payload.market.strip().upper(),
        "period": payload.period,
        "interval": payload.interval,
        "currency": "INR" if payload.market.strip().upper() in ["NSE", "BSE"] else "USD",
        "current_price": clean_points[-1]["close"] if clean_points else 0.0,
        "data_source": "Custom OHLCV Input",
        "points": clean_points,
    }
    return TechnicalAnalysisEngine.analyze(
        ticker=payload.ticker,
        market=payload.market,
        period=payload.period,
        interval=payload.interval,
        custom_ohlcv=custom_ohlcv
    )


@router.get("/news-sentiment/{ticker}")
def get_news_and_sentiment(
    ticker: str,
    market: str = Query("NSE", description="Exchange: NSE, BSE, NASDAQ, or NYSE"),
    company_name: Optional[str] = Query(None, description="Optional company name override"),
    db: Session = Depends(get_db)
):
    """
    Module 5: News and Sentiment Analysis Agent.
    Retrieves recent financial news from permitted sources and official company announcements,
    identifies earnings/acquisitions/regulatory developments, classifies sentiment (Positive/Negative/Neutral),
    attaches source links & publication dates, and flags conflicting reports or uncertain information.
    """
    clean_ticker = ticker.strip().upper()
    clean_market = market.strip().upper()
    return NewsSentimentAnalysisEngine.analyze(
        ticker=clean_ticker,
        market=clean_market,
        company_name=company_name,
        db=db
    )


@router.post("/news-sentiment/audit")
def audit_custom_news_and_sentiment(payload: NewsSentimentAuditRequest):
    """
    Analyze custom or incoming financial news items and corporate announcements
    for event extraction (earnings, acquisitions, regulatory), sentiment classification,
    investor relevance, and conflicting/uncertain information detection.
    """
    return NewsSentimentAnalysisEngine.analyze(
        ticker=payload.ticker,
        market=payload.market,
        company_name=payload.company_name,
        custom_items=payload.items
    )


@router.get("/risk-analysis/{ticker}")
def get_risk_analysis(
    ticker: str,
    market: str = Query("NSE", description="Exchange: NSE, BSE, NASDAQ, or NYSE"),
    period: str = Query("6 Months", description="Lookback: 1 Month, 3 Months, 6 Months, 1 Year, 5 Years"),
    interval: str = Query("1d", description="Candle interval: 1d, 1wk"),
    db: Session = Depends(get_db)
):
    """
    Module 6: Risk Analysis Agent.
    Examines potential risks and evaluates the reliability of combined research findings:
    - Historical volatility analysis (annualized, 20D rolling, downside deviation, VaR, Sharpe)
    - Maximum drawdown calculation (peak-to-trough, dates, recovery status, chart series)
    - Identification of financial and sector-related risks
    - Detection of conflicting findings across Fundamental, Technical, and News/Sentiment agents
    - Identification of missing or outdated information
    - Analysis of alternative scenarios (Bull, Base, Bear / Stress)
    - Explanation of uncertainty, limitations, and overall reliability score
    """
    clean_ticker = ticker.strip().upper()
    clean_market = market.strip().upper()
    return RiskAnalysisEngine.analyze(
        ticker=clean_ticker,
        market=clean_market,
        period=period,
        interval=interval,
        db=db
    )


@router.post("/risk-analysis/audit")
def audit_custom_risk_analysis(payload: RiskAuditRequest):
    """
    Audit custom or conflicting agent payloads (OHLCV, Fundamental, Technical, Sentiment)
    to verify cross-agent conflict detection, missing/outdated data flagging, drawdown, and reliability scoring.
    """
    return RiskAnalysisEngine.analyze(
        ticker=payload.ticker,
        market=payload.market,
        period=payload.period,
        interval=payload.interval,
        current_price=payload.current_price,
        custom_ohlcv=payload.ohlcv,
        custom_profile=payload.profile,
        custom_fundamental=payload.fundamental,
        custom_technical=payload.technical,
        custom_sentiment=payload.sentiment,
    )


@router.get("/supervisor/orchestrate/{ticker}")
def get_supervisor_orchestration(
    ticker: str,
    market: str = Query("NSE", description="Exchange: NSE, BSE, NASDAQ, or NYSE"),
    period: str = Query("6 Months", description="Lookback: 1 Month, 3 Months, 6 Months, 1 Year, 5 Years"),
    research_goal: Optional[str] = Query(None, description="Optional natural-language research objective"),
    max_retries: int = Query(2, ge=0, le=5, description="Maximum retries per failed agent"),
):
    """
    Module 7: Supervisor Agent & Multi-Agent Orchestration (LangGraph).
    Plans, dispatches, tracks, validates, retries failed agents within limits,
    detects conflicting findings, and triggers final report synthesis.
    """
    return SupervisorOrchestrator.run(
        ticker=ticker.strip().upper(),
        market=market.strip().upper(),
        period=period,
        research_goal=research_goal,
        max_retries=max_retries,
    )


@router.post("/supervisor/orchestrate")
def run_supervisor_orchestration(payload: SupervisorOrchestrateRequest):
    """
    Run LangGraph Supervisor orchestration with custom goal, retry limit,
    and optional simulated agent failure attempts to verify retry & Unavailable handling.
    """
    from app.services.agent_engine import (
        FundamentalAgent,
        TechnicalAgent,
        SentimentAgent,
        RiskAgent,
    )

    runners = {}
    fail_key = (payload.simulate_failure_agent or "").strip().lower()
    fail_limit = payload.simulate_failure_attempts

    if fail_key in ("fundamental", "technical", "sentiment", "risk") and fail_limit > 0:
        counter = {"n": 0}

        def _make_flaky_runner(key: str):
            def _runner(*args, **kwargs):
                counter["n"] += 1
                if counter["n"] <= fail_limit:
                    raise RuntimeError(
                        f"Simulated retrieval timeout for {key} agent (attempt {counter['n']})"
                    )
                if key == "fundamental":
                    return FundamentalAgent.analyze(*args, **kwargs)
                if key == "technical":
                    return TechnicalAgent.analyze(*args, **kwargs)
                if key == "sentiment":
                    return SentimentAgent.analyze(*args, **kwargs)
                return RiskAgent.analyze(*args, **kwargs)

            return _runner

        runners[fail_key] = _make_flaky_runner(fail_key)

    return SupervisorOrchestrator.run(
        ticker=payload.ticker.strip().upper(),
        market=payload.market.strip().upper(),
        period=payload.period,
        research_goal=payload.research_goal,
        max_retries=payload.max_retries,
        requested_agents=payload.requested_agents,
        agent_runners=runners,
    )


@router.get("/report/{ticker}")
def get_structured_research_report(
    ticker: str,
    market: str = Query("NSE", description="Exchange: NSE, BSE, NASDAQ, or NYSE"),
    period: str = Query("6 Months", description="Lookback: 1 Month, 3 Months, 6 Months, 1 Year, 5 Years"),
    research_goal: Optional[str] = Query(None, description="Optional natural-language research goal"),
):
    """
    Module 8: AI-Powered Research Report Generation (Structured JSON).
    Combines Company Overview, Fundamental, Technical, News & Sentiment, Risk,
    Conflicting Findings, Sources & Timestamps, and Limitations, clearly distinguishing
    FACTUAL_DATA, CALCULATED_METRIC, and AI_INTERPRETATION.
    """
    return ResearchReportGenerator.generate(
        ticker=ticker.strip().upper(),
        market=market.strip().upper(),
        period=period,
        research_goal=research_goal,
    )


@router.get("/report/{ticker}/markdown")
def download_research_report_markdown(
    ticker: str,
    market: str = Query("NSE", description="Exchange: NSE, BSE, NASDAQ, or NYSE"),
    period: str = Query("6 Months", description="Lookback: 1 Month, 3 Months, 6 Months, 1 Year, 5 Years"),
    research_goal: Optional[str] = Query(None, description="Optional natural-language research goal"),
):
    """Download the structured Module 8 research report as a Markdown (.md) file."""
    clean_ticker = ticker.strip().upper()
    report = ResearchReportGenerator.generate(
        ticker=clean_ticker,
        market=market.strip().upper(),
        period=period,
        research_goal=research_goal,
    )
    md_content = ResearchReportGenerator.render_markdown(report)
    filename = f"{clean_ticker}_research_report.md"
    return Response(
        content=md_content.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/report/{ticker}/pdf")
def download_research_report_pdf(
    ticker: str,
    market: str = Query("NSE", description="Exchange: NSE, BSE, NASDAQ, or NYSE"),
    period: str = Query("6 Months", description="Lookback: 1 Month, 3 Months, 6 Months, 1 Year, 5 Years"),
    research_goal: Optional[str] = Query(None, description="Optional natural-language research goal"),
):
    """Download the structured Module 8 research report as a formatted PDF (.pdf) file."""
    clean_ticker = ticker.strip().upper()
    report = ResearchReportGenerator.generate(
        ticker=clean_ticker,
        market=market.strip().upper(),
        period=period,
        research_goal=research_goal,
    )
    pdf_bytes = ResearchReportGenerator.render_pdf(report)
    filename = f"{clean_ticker}_research_report.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/report/export")
def export_custom_research_report(payload: ReportExportRequest):
    """Export a freshly generated or pre-orchestrated research report to PDF or Markdown."""
    clean_ticker = payload.ticker.strip().upper()
    report = ResearchReportGenerator.generate(
        ticker=clean_ticker,
        market=payload.market.strip().upper(),
        period=payload.period,
        research_goal=payload.research_goal,
        orchestration_report=payload.orchestration_report,
    )
    fmt = payload.format.lower()
    if fmt in ("markdown", "md"):
        md_content = ResearchReportGenerator.render_markdown(report)
        filename = f"{clean_ticker}_research_report.md"
        return Response(
            content=md_content.encode("utf-8"),
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    pdf_bytes = ResearchReportGenerator.render_pdf(report)
    filename = f"{clean_ticker}_research_report.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

