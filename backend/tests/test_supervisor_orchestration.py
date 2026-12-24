"""
Tests for Section 7: LangGraph Supervisor Agent & Multi-Agent Orchestration:
1. Natural-language research request understanding & step planning
2. Retry logic within configured max_retries limits
3. Unavailable fallback (no fabricated news/data when retrieval fails or returns empty)
4. Transient failure recovery on retry
5. Focused scope planning & report triggering
6. FastAPI POST /api/agents/research endpoint & PostgreSQL history persistence
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.schemas.agent_schemas import (
    FundamentalAnalysisResponse,
    FundamentalRatios,
    TechnicalAnalysisResponse,
    TechnicalIndicatorsSummary,
    NewsSentimentResponse,
    NewsArticle,
    RiskAnalysisResponse,
)
from app.services.agents import supervisor_agent
from app.services.agents.supervisor_agent import (
    parse_research_request,
    run_langgraph_supervisor,
)


def _mock_fundamental(symbol: str = "AAPL") -> FundamentalAnalysisResponse:
    return FundamentalAnalysisResponse(
        symbol=symbol,
        company_name=f"{symbol} Inc.",
        current_price=210.0,
        revenue=390_000_000_000.0,
        net_income=95_000_000_000.0,
        eps=6.4,
        total_debt=105_000_000_000.0,
        ratios=FundamentalRatios(
            pe_ratio=32.8,
            eps=6.4,
            roe=145.0,
            debt_to_equity=1.4,
            current_ratio=1.05,
            net_profit_margin=24.3,
            roa=27.5,
        ),
        strengths=["High ROE (145%)", "Strong net margin (24.3%)"],
        weaknesses=["Elevated P/E multiple"],
        financial_health_score=78.0,
        financial_health_summary="Solid balance sheet and profitability.",
        ai_generated_report=f"Fundamental report for {symbol}.",
        availability_status="Available",
    )


def _mock_technical(symbol: str = "AAPL") -> TechnicalAnalysisResponse:
    return TechnicalAnalysisResponse(
        symbol=symbol,
        current_price=210.0,
        indicators=TechnicalIndicatorsSummary(
            sma_20=206.0,
            sma_50=198.0,
            sma_200=185.0,
            ema_12=207.5,
            ema_26=202.0,
            ema_50=197.0,
            rsi_14=58.0,
            macd=3.1,
            macd_signal=2.4,
            macd_histogram=0.7,
        ),
        bullish_signals=["Price above SMA-50 and SMA-200", "Positive MACD crossover"],
        bearish_signals=[],
        neutral_signals=["RSI in neutral momentum zone"],
        overall_signal="Bullish",
        signal_score=72.0,
        summary="Uptrend intact across moving averages.",
        chart_json=None,
        availability_status="Available",
    )


def _mock_risk(symbol: str = "AAPL") -> RiskAnalysisResponse:
    return RiskAnalysisResponse(
        symbol=symbol,
        volatility_annualized=24.5,
        beta=1.18,
        max_drawdown=-16.4,
        standard_deviation_daily=1.54,
        standard_deviation_annualized=24.5,
        risk_score=44.0,
        risk_level="Moderate",
        market_risks=["Market beta slightly above 1.0"],
        summary="Moderate volatility profile.",
        availability_status="Available",
    )


def _patch_fast_core_agents(monkeypatch):
    """Patches Fundamental, Technical, Risk, and forecast dependencies for deterministic tests."""
    monkeypatch.setattr(supervisor_agent, "run_fundamental_analysis", lambda sym: _mock_fundamental(sym))
    monkeypatch.setattr(supervisor_agent, "run_technical_analysis", lambda sym: _mock_technical(sym))
    monkeypatch.setattr(supervisor_agent, "run_risk_analysis", lambda sym: _mock_risk(sym))
    monkeypatch.setattr(
        supervisor_agent,
        "get_stock_history",
        lambda sym, period="3mo", interval="1d": [
            {"date": "2026-12-18", "close": 205.0},
            {"date": "2026-12-21", "close": 207.0},
            {"date": "2026-12-22", "close": 208.5},
            {"date": "2026-12-23", "close": 209.2},
            {"date": "2026-12-24", "close": 210.0},
        ],
    )
    monkeypatch.setattr(
        supervisor_agent.ml_service,
        "analyze_technical",
        lambda sym, hist: {
            "expected_forward_5d_return": 1.8,
            "up_probability": 0.64,
        },
    )


def test_parse_research_request_understanding():
    parsed_alias = parse_research_request("Analyze Apple fundamentals and risk")
    assert parsed_alias.resolved_symbol == "AAPL"
    assert "fundamental" in parsed_alias.focus_areas
    assert "risk" in parsed_alias.focus_areas
    assert parsed_alias.research_scope == "comprehensive"

    parsed_focused = parse_research_request("Check Microsoft technical and risk only")
    assert parsed_focused.resolved_symbol == "MSFT"
    assert parsed_focused.research_scope == "focused"
    assert parsed_focused.focus_areas == ["technical", "risk"]

    parsed_bare = parse_research_request("NVDA")
    assert parsed_bare.resolved_symbol == "NVDA"
    assert parsed_bare.research_scope == "comprehensive"

    with pytest.raises(ValueError):
        parse_research_request("please analyze full stock research report")


def test_supervisor_retries_empty_news_and_marks_unavailable_without_fabrication(monkeypatch):
    """
    Prompt requirement check:
    If the News Agent fails to retrieve relevant information (0 articles),
    the supervisor retries within configured max_retries limits and marks
    news analysis as Unavailable without inventing synthetic news.
    """
    _patch_fast_core_agents(monkeypatch)
    call_counter = {"count": 0}

    def empty_news(sym: str) -> NewsSentimentResponse:
        call_counter["count"] += 1
        return NewsSentimentResponse(
            symbol=sym,
            articles=[],
            overall_sentiment="Neutral",
            overall_score=0.0,
            positive_count=0,
            negative_count=0,
            neutral_count=0,
            executive_summary="No articles returned by provider.",
        )

    monkeypatch.setattr(supervisor_agent, "run_news_sentiment_analysis", empty_news)

    result = run_langgraph_supervisor(
        symbol="AAPL",
        research_request="Run complete research on AAPL including news and risk",
        max_retries=2,
    )

    # Initial attempt + 2 retries = 3 total attempts
    assert call_counter["count"] == 3
    news_step = next(s for s in result.research_plan if s.task_id == "news_agent")
    assert news_step.status == "unavailable"
    assert news_step.attempts == 3
    assert news_step.max_retries == 2
    assert news_step.error_message is not None

    # Strictly marked Unavailable and zero fabricated articles
    assert "News & Sentiment Agent" in result.unavailable_agents
    assert result.news_sentiment.availability_status == "Unavailable"
    assert result.news_sentiment.overall_sentiment == "Unavailable"
    assert len(result.news_sentiment.articles) == 0

    # Validation & Final report triggered and clearly discloses unavailability
    assert result.validation_report is not None
    assert result.generated_report is not None
    assert any("News & Sentiment Agent" in item or "News" in item for item in result.generated_report.data_limitations)
    news_section = next(sec for sec in result.generated_report.sections if "News" in sec.title)
    assert "Unavailable" in news_section.content


def test_supervisor_recovers_after_transient_news_failure(monkeypatch):
    """
    If News Agent throws a transient error on attempt 1 and succeeds on attempt 2,
    Supervisor retries and marks the step completed without marking it Unavailable.
    """
    _patch_fast_core_agents(monkeypatch)
    call_counter = {"count": 0}

    def flaky_news(sym: str) -> NewsSentimentResponse:
        call_counter["count"] += 1
        if call_counter["count"] == 1:
            raise RuntimeError("Transient upstream timeout")
        return NewsSentimentResponse(
            symbol=sym,
            articles=[
                NewsArticle(
                    headline=f"{sym} posts record services revenue",
                    description="Services revenue beat consensus.",
                    source="Reuters",
                    published_at="2026-12-23",
                    url="https://example.com/news/1",
                    sentiment="Positive",
                    sentiment_score=0.65,
                )
            ],
            overall_sentiment="Positive",
            overall_score=0.65,
            positive_count=1,
            negative_count=0,
            neutral_count=0,
            executive_summary="Positive headline momentum.",
        )

    monkeypatch.setattr(supervisor_agent, "run_news_sentiment_analysis", flaky_news)

    result = run_langgraph_supervisor(symbol="AAPL", max_retries=2)

    assert call_counter["count"] == 2
    news_step = next(s for s in result.research_plan if s.task_id == "news_agent")
    assert news_step.status == "completed"
    assert news_step.attempts == 2
    assert "News & Sentiment Agent" not in result.unavailable_agents
    assert result.news_sentiment.availability_status == "Available"
    assert len(result.news_sentiment.articles) == 1
    assert result.generated_report is not None


def test_supervisor_focused_plan_only_executes_requested_agents(monkeypatch):
    """
    Focused requests like 'Analyze AAPL fundamentals and risk only' should only invoke
    fundamental_agent and risk_agent while skipping unrequested agents cleanly.
    """
    _patch_fast_core_agents(monkeypatch)
    news_called = {"called": False}

    def spy_news(sym: str):
        news_called["called"] = True
        return _mock_fundamental(sym)

    monkeypatch.setattr(supervisor_agent, "run_news_sentiment_analysis", spy_news)

    result = run_langgraph_supervisor(
        research_request="Analyze AAPL fundamentals and risk only",
        max_retries=1,
    )

    assert result.symbol == "AAPL"
    assert result.parsed_request.research_scope == "focused"
    assert news_called["called"] is False

    fund_step = next(s for s in result.research_plan if s.task_id == "fundamental_agent")
    risk_step = next(s for s in result.research_plan if s.task_id == "risk_agent")
    tech_step = next(s for s in result.research_plan if s.task_id == "technical_agent")
    assert fund_step.status == "completed"
    assert risk_step.status == "completed"
    assert tech_step.required is False
    assert tech_step.attempts == 0


def test_post_research_endpoint_and_history_persistence(monkeypatch):
    _patch_fast_core_agents(monkeypatch)
    monkeypatch.setattr(
        supervisor_agent,
        "run_news_sentiment_analysis",
        lambda sym: NewsSentimentResponse(
            symbol=sym,
            articles=[
                NewsArticle(
                    headline=f"{sym} AI demand accelerates",
                    description="Strong institutional buying.",
                    source="Bloomberg",
                    published_at="2026-12-23",
                    url="https://example.com/nvda",
                    sentiment="Positive",
                    sentiment_score=0.55,
                )
            ],
            overall_sentiment="Positive",
            overall_score=0.55,
            positive_count=1,
            negative_count=0,
            neutral_count=0,
            executive_summary="Positive coverage.",
        ),
    )

    client = TestClient(app)
    resp = client.post(
        "/api/agents/research",
        json={"query": "Evaluate Nvidia risk and fundamentals", "max_retries": 2},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["symbol"] == "NVDA"
    assert data["parsed_request"]["resolved_symbol"] == "NVDA"
    assert len(data["research_plan"]) == 6
    assert data["history_id"] is not None
    assert data["generated_report"] is not None
