"""
Unit tests for Autonomous Agents:
- Fundamental Analysis Agent
- Technical Analysis Agent
- News & Sentiment Agent
- Risk Analysis Agent
- Master Multi-Agent Aggregator
- FastAPI Endpoints
"""

import pytest
import pandas as pd
import numpy as np
from fastapi.testclient import TestClient
from app.main import app
from app.schemas.agent_schemas import (
    _normalize_symbol,
    FundamentalAnalysisResponse,
    TechnicalAnalysisResponse,
    NewsSentimentResponse,
    RiskAnalysisResponse,
    MultiAgentSummaryResponse,
)
from app.services.agents.news_agent import _classify_sentiment_heuristic
from app.services.agents.risk_agent import calculate_max_drawdown, calculate_beta
from app.services.agents.validation_agent import (
    validate_agent_outputs_and_conflicts,
    detect_conflicting_findings,
)
from app.schemas.agent_schemas import (
    FundamentalRatios,
    TechnicalIndicatorsSummary,
)

client = TestClient(app)


def test_symbol_normalization():
    assert _normalize_symbol("aapl") == "AAPL"
    assert _normalize_symbol("  msft  ") == "MSFT"
    assert _normalize_symbol("brk.b") == "BRK.B"
    with pytest.raises(ValueError):
        _normalize_symbol("")
    with pytest.raises(ValueError):
        _normalize_symbol("$$$INVALID@@")


def test_max_drawdown_calculation():
    # Peak at 120, drops to 90 -> -25.0%
    prices = pd.Series([100.0, 120.0, 90.0, 110.0])
    dd = calculate_max_drawdown(prices)
    assert dd == -25.0

    # No drawdown (monotonic increase)
    up_prices = pd.Series([10.0, 20.0, 30.0, 40.0])
    assert calculate_max_drawdown(up_prices) == 0.0

    # Empty
    assert calculate_max_drawdown(pd.Series(dtype=float)) == 0.0


def test_beta_calculation():
    # Perfect correlation with identical returns -> beta = 1.0
    stock_ret = pd.Series([0.01, -0.02, 0.03, -0.01, 0.02] * 5)
    bench_ret = pd.Series([0.01, -0.02, 0.03, -0.01, 0.02] * 5)
    beta = calculate_beta(stock_ret, bench_ret)
    assert beta is not None
    assert pytest.approx(beta, 0.01) == 1.0

    # Double amplitude -> beta = 2.0
    double_stock = bench_ret * 2.0
    beta_double = calculate_beta(double_stock, bench_ret)
    assert pytest.approx(beta_double, 0.01) == 2.0


def test_news_sentiment_heuristic():
    pos_text = "Tech giant reports record profit surge and revenue beat, stock rallies."
    label, score = _classify_sentiment_heuristic(pos_text)
    assert label == "Positive"
    assert score > 0.0

    neg_text = "Company faces massive loss, layoffs warning, and heavy legal fine as earnings plunge."
    label_neg, score_neg = _classify_sentiment_heuristic(neg_text)
    assert label_neg == "Negative"
    assert score_neg < 0.0

    neutral_text = "Board meeting scheduled for next Thursday to discuss annual shareholder proxy."
    label_neu, score_neu = _classify_sentiment_heuristic(neutral_text)
    assert label_neu == "Neutral"
    assert score_neu == 0.0


def test_agent_endpoints_fastapi():
    # Test valid ticker AAPL
    symbol = "AAPL"

    # 1. Fundamental Agent Endpoint
    resp_fund = client.get(f"/api/agents/{symbol}/fundamental")
    assert resp_fund.status_code == 200
    fund_data = resp_fund.json()
    assert fund_data["symbol"] == "AAPL"
    assert "ratios" in fund_data
    assert fund_data["ratios"]["eps"] is not None
    assert fund_data["revenue"] is not None
    assert "strengths" in fund_data
    assert "weaknesses" in fund_data
    assert len(fund_data["strengths"]) > 0
    assert len(fund_data["weaknesses"]) > 0
    assert 0 <= fund_data["financial_health_score"] <= 100
    assert "ai_generated_report" in fund_data

    # 2. Technical Agent Endpoint
    resp_tech = client.get(f"/api/agents/{symbol}/technical")
    assert resp_tech.status_code == 200
    tech_data = resp_tech.json()
    assert tech_data["symbol"] == "AAPL"
    assert tech_data["overall_signal"] in ["Strong Buy", "Buy", "Neutral", "Sell", "Strong Sell"]
    assert "indicators" in tech_data
    assert "chart_json" in tech_data
    assert tech_data["chart_json"] is not None

    # 3. News & Sentiment Endpoint (+ /sentiment alias)
    resp_news = client.get(f"/api/agents/{symbol}/news-sentiment")
    assert resp_news.status_code == 200
    resp_sent = client.get(f"/api/agents/{symbol}/sentiment")
    assert resp_sent.status_code == 200
    news_data = resp_news.json()
    assert news_data["symbol"] == "AAPL"
    assert news_data["overall_sentiment"] in ["Positive", "Negative", "Neutral"]
    assert -1.0 <= news_data["overall_score"] <= 1.0
    assert "articles" in news_data
    assert len(news_data["articles"]) > 0
    first = news_data["articles"][0]
    assert "headline" in first
    assert "source" in first
    assert "url" in first
    assert "published_at" in first
    assert "sentiment" in first

    # 4. Risk Agent Endpoint
    resp_risk = client.get(f"/api/agents/{symbol}/risk")
    assert resp_risk.status_code == 200
    risk_data = resp_risk.json()
    assert risk_data["symbol"] == "AAPL"
    assert risk_data["risk_level"] in ["Low", "Moderate", "High"]
    assert 0 <= risk_data["risk_score"] <= 100
    assert "volatility_annualized" in risk_data
    assert "max_drawdown" in risk_data
    assert len(risk_data["market_risks"]) > 0

    # 5. Full Multi-Agent Synthesis & LangGraph Supervisor Endpoints
    resp_all = client.get(f"/api/agents/{symbol}/all")
    assert resp_all.status_code == 200
    all_data = resp_all.json()
    assert all_data["symbol"] == "AAPL"
    assert "fundamental" in all_data
    assert "technical" in all_data
    assert "news_sentiment" in all_data
    assert "risk" in all_data
    assert "composite_verdict" in all_data
    assert "executive_summary" in all_data
    assert all_data["supervisor_engine"] == "LangGraph StateGraph Supervisor"
    assert len(all_data["execution_trace"]) >= 9
    assert 0 <= all_data["risk_adjusted_conviction"] <= 100
    assert len(all_data["detected_conflicts"]) > 0
    assert len(all_data["conflict_resolutions"]) > 0
    assert len(all_data["investment_memo"]) > 50

    resp_sup = client.get(f"/api/agents/{symbol}/supervisor")
    assert resp_sup.status_code == 200
    sup_data = resp_sup.json()
    assert sup_data["symbol"] == "AAPL"
    assert sup_data["supervisor_engine"] == "LangGraph StateGraph Supervisor"
    nodes_run = [step["node"] for step in sup_data["execution_trace"]]
    assert "supervisor" in nodes_run
    assert "fundamental_agent" in nodes_run
    assert "technical_agent" in nodes_run
    assert "news_agent" in nodes_run
    assert "risk_agent" in nodes_run
    assert "consensus_synthesizer" in nodes_run
    assert "report_generator" in nodes_run

    # Verify Validation Report & Conflicting Findings attached to supervisor
    vr = sup_data["validation_report"]
    assert vr is not None
    assert vr["overall_valid"] is True
    assert 0 <= vr["validation_score"] <= 100
    assert len(vr["checks"]) == 4

    # Verify Report Generation Agent attached & standalone endpoints
    gr = sup_data["generated_report"]
    assert gr is not None
    assert gr["symbol"] == "AAPL"
    assert len(gr["sections"]) == 9
    assert gr["sections"][0]["section_key"] == "company_overview"
    assert "Company Overview" in gr["sections"][0]["title"]
    assert len(gr["sections"][0]["factual_data"]) >= 3
    assert len(gr["sections"][1]["calculated_metrics"]) >= 2
    assert len(gr["sections"][1]["ai_interpretations"]) >= 2
    assert "Report Generation Agent" in gr["agent_timestamps"]
    assert len(gr["source_links"]) >= 3
    assert len(gr["data_limitations"]) >= 3
    assert "# Institutional Equity Research Report:" in gr["markdown_report"]
    assert "### Factual Data" in gr["markdown_report"]
    assert "### Calculated Metrics" in gr["markdown_report"]
    assert "### AI-Generated Interpretation" in gr["markdown_report"]
    assert "Source Links & Data References" in gr["markdown_report"]
    assert "Data Limitations & Methodology Caveats" in gr["markdown_report"]
    assert "<!DOCTYPE html>" in gr["html_report"]
    assert "Source Links &amp; Timestamps" in gr["html_report"]

    # Export binary PDF via POST /api/agents/report/export directly from generated report
    resp_post_pdf = client.post(
        "/api/agents/report/export",
        json={"report": gr, "format": "pdf"},
    )
    assert resp_post_pdf.status_code == 200
    assert resp_post_pdf.headers["content-type"] == "application/pdf"
    assert resp_post_pdf.content.startswith(b"%PDF-")

    # Instant binary PDF download via history_id on GET /{symbol}/report/download
    resp_dl_pdf = client.get(f"/api/agents/{symbol}/report/download?format=pdf&history_id={sup_data['history_id']}")
    assert resp_dl_pdf.status_code == 200
    assert resp_dl_pdf.headers["content-type"] == "application/pdf"
    assert resp_dl_pdf.content.startswith(b"%PDF-")

    # Verify PostgreSQL Research History persistence
    hist_id = sup_data["history_id"]
    assert hist_id is not None

    resp_hist_list = client.get("/api/agents/history")
    assert resp_hist_list.status_code == 200
    hist_items = resp_hist_list.json()
    assert any(item["id"] == hist_id and item["symbol"] == "AAPL" for item in hist_items)

    resp_hist_detail = client.get(f"/api/agents/history/{hist_id}")
    assert resp_hist_detail.status_code == 200
    assert resp_hist_detail.json()["symbol"] == "AAPL"
    assert resp_hist_detail.json()["history_id"] == hist_id

    resp_hist_del = client.delete(f"/api/agents/history/{hist_id}")
    assert resp_hist_del.status_code == 200

    resp_val = client.get(f"/api/agents/{symbol}/validate")
    assert resp_val.status_code == 200
    assert resp_val.json()["symbol"] == "AAPL"

    resp_rep = client.get(f"/api/agents/{symbol}/report")
    assert resp_rep.status_code == 200
    assert resp_rep.json()["symbol"] == "AAPL"

    resp_dl_md = client.get(f"/api/agents/{symbol}/report/download?format=md")
    assert resp_dl_md.status_code == 200
    assert "Institutional Equity Research Report" in resp_dl_md.text

    resp_dl_html = client.get(f"/api/agents/{symbol}/report/download?format=html")
    assert resp_dl_html.status_code == 200
    assert "<!DOCTYPE html>" in resp_dl_html.text

    # Verify 1-week future prediction series
    wp = sup_data["weekly_prediction"]
    assert wp is not None
    assert wp["current_price"] > 0
    assert wp["predicted_price_1w"] > 0
    assert wp["expected_range_low"] <= wp["predicted_price_1w"] <= wp["expected_range_high"]
    forecast_points = [pt for pt in wp["forecast_series"] if pt["type"] == "forecast"]
    hist_points = [pt for pt in wp["forecast_series"] if pt["type"] == "historical"]
    assert len(forecast_points) == 5
    assert len(hist_points) >= 5


def test_agent_endpoints_invalid_symbol():
    resp = client.get("/api/agents/$$$BAD/fundamental")
    assert resp.status_code == 400


def test_validation_and_conflicting_findings_detection():
    # Construct contradictory synthetic agent outputs to verify validator & conflict rules
    fund = FundamentalAnalysisResponse(
        symbol="TEST",
        company_name="Test Corp",
        current_price=100.0,
        revenue=1e9,
        net_income=1e8,
        eps=2.5,
        total_debt=1e8,
        ratios=FundamentalRatios(
            pe_ratio=40.0,
            eps=2.5,
            roe=25.0,
            debt_to_equity=0.3,
            current_ratio=2.0,
            net_profit_margin=18.0,
            roa=12.0,
        ),
        strengths=["High ROE"],
        weaknesses=["High P/E"],
        financial_health_score=80.0,
        financial_health_summary="Strong",
        ai_generated_report="Report",
    )
    tech = TechnicalAnalysisResponse(
        symbol="TEST",
        current_price=100.0,
        indicators=TechnicalIndicatorsSummary(sma_20=105.0, rsi_14=38.0),
        bullish_signals=[],
        bearish_signals=["Below SMA20"],
        neutral_signals=[],
        overall_signal="Sell",
        signal_score=-30.0,
        summary="Bearish",
    )
    news = NewsSentimentResponse(
        symbol="TEST",
        articles=[],
        overall_sentiment="Negative",
        overall_score=-0.4,
        positive_count=0,
        negative_count=0,
        neutral_count=0,
        executive_summary="Negative sentiment",
    )
    risk = RiskAnalysisResponse(
        symbol="TEST",
        volatility_annualized=55.0,
        beta=1.8,
        max_drawdown=-40.0,
        standard_deviation_daily=3.5,
        standard_deviation_annualized=55.0,
        risk_score=80.0,
        risk_level="High",
        market_risks=["High volatility"],
        summary="High risk",
    )

    conflicts = detect_conflicting_findings(fund, tech, news, risk)
    ids = {c.conflict_id for c in conflicts}
    assert "CONF-FUND-TECH-BEAR" in ids
    assert "CONF-QUAL-VALUATION" in ids
    assert "CONF-FUND-NEWS-NEG" in ids

    val_report = validate_agent_outputs_and_conflicts("TEST", fund, tech, news, risk)
    assert val_report.overall_valid is True
    assert val_report.conflict_count >= 3
    assert len(val_report.checks) == 4
