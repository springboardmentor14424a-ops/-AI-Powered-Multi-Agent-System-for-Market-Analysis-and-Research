import os

os.environ["DISABLE_SQLALCHEMY_CEXT"] = "1"
os.environ["ENABLE_LIVE_FINANCE_API"] = "0"

from fastapi.testclient import TestClient
from app.main import app
from app.services.report_generator import (
    ResearchReportGenerator,
    FACT,
    CALC,
    AI,
)


def test_structured_report_and_epistemic_labels():
    report = ResearchReportGenerator.generate(
        ticker="RELIANCE",
        market="NSE",
        period="6 Months",
        research_goal="Full equity research report on RELIANCE",
    )
    assert report["ticker"] == "RELIANCE"
    assert report["market"] == "NSE"
    assert report["generated_at"].endswith("Z")

    # All 8 sections present
    sections = report["sections"]
    for key in [
        "company_overview",
        "fundamental_analysis",
        "technical_analysis",
        "news_and_sentiment",
        "risk_assessment",
    ]:
        assert key in sections and len(sections[key]["items"]) >= 3
    assert "conflicting_findings" in report
    assert len(report["supporting_sources"]) >= 2
    assert len(report["data_limitations_and_uncertainty"]) >= 1

    # Verify all 3 epistemic labels appear across report items
    cats_seen = set()
    for sec in sections.values():
        for it in sec["items"]:
            assert it["category"] in (FACT, CALC, AI)
            cats_seen.add(it["category"])
    assert cats_seen == {FACT, CALC, AI}, f"Missing epistemic category: {cats_seen}"

    # Verify source URLs & timestamps
    for src in report["supporting_sources"]:
        assert src.get("url")
        assert src.get("timestamp")

    print(
        f"[PASS] Structured Report (RELIANCE): sections={len(sections)}, "
        f"sources={len(report['supporting_sources'])}, categories={sorted(cats_seen)}"
    )


def test_markdown_and_pdf_rendering():
    report = ResearchReportGenerator.generate(ticker="TCS", market="NSE", period="6 Months")

    md = ResearchReportGenerator.render_markdown(report)
    for heading in [
        "## 1. Company Overview",
        "## 2. Fundamental Analysis",
        "## 3. Technical Analysis",
        "## 4. News and Sentiment Summary",
        "## 5. Risk Assessment",
        "## 6. Conflicting Findings",
        "## 7. Supporting Source Links and Timestamps",
        "## 8. Data Limitations and Uncertainty",
    ]:
        assert heading in md, f"Missing heading in Markdown: {heading}"
    assert "[FACTUAL DATA]" in md
    assert "[CALCULATED METRIC]" in md
    assert "[AI INTERPRETATION]" in md

    pdf_bytes = ResearchReportGenerator.render_pdf(report)
    assert pdf_bytes.startswith(b"%PDF-"), "PDF does not start with %PDF- header"
    assert b"%%EOF" in pdf_bytes[-1024:], "PDF missing %%EOF trailer"
    assert len(pdf_bytes) > 2500, f"PDF unexpectedly small ({len(pdf_bytes)} bytes)"

    print(f"[PASS] Renderers: Markdown={len(md)} chars, PDF={len(pdf_bytes)} bytes (valid %PDF-)")


def test_unavailable_agent_no_fabrication():
    mock_orch = {
        "ticker": "AAPL",
        "company_name": "Apple Inc.",
        "market": "NASDAQ",
        "period": "6 Months",
        "current_price": 228.5,
        "recommendation": "Buy",
        "confidence_score": "78%",
        "target_price": "255.92 (+12.0% upside)",
        "executive_summary": "News unavailable; synthesized from available agents.",
        "limitations": ["News & Sentiment Agent was unavailable; no synthetic data was fabricated."],
        "conflicting_findings": [
            {
                "title": "Test Conflict",
                "severity": "Medium",
                "agents_involved": ["Technical Agent", "Fundamental Agent"],
                "description": "Divergence for test verification.",
            }
        ],
        "orchestration": {
            "engine": "LangGraph StateGraph Supervisor",
            "completed_agents_count": 3,
            "total_planned_agents": 4,
            "unavailable_agents": ["News & Sentiment Agent"],
            "total_retries_performed": 2,
        },
        "agents": {
            "FundamentalAgent": {"agent_name": "Fundamental Agent", "health": "Stable", "valuation_status": "Fairly Valued", "pe_ratio": "34.2x", "summary": "Solid."},
            "TechnicalAgent": {"agent_name": "Technical Agent", "overall_signal": "Upward Trend", "trend": "Bullish Uptrend", "summary": "Above SMA20."},
            "SentimentAgent": {"agent_name": "News & Sentiment Agent", "status": "Unavailable", "available": False, "error_reason": "RSS timeout", "sources": []},
            "RiskAgent": {"agent_name": "Risk Management Agent", "risk_rating": "Low", "beta": "1.08", "max_expected_drawdown": "-5.0%", "summary": "Low risk."},
        },
    }

    report = ResearchReportGenerator.generate(
        ticker="AAPL",
        market="NASDAQ",
        period="6 Months",
        orchestration_report=mock_orch,
    )
    assert report["sections"]["news_and_sentiment"]["available"] is False
    assert any("no synthetic data was fabricated" in lim.lower() for lim in report["data_limitations_and_uncertainty"])
    assert len(report["conflicting_findings"]) == 1

    md = ResearchReportGenerator.render_markdown(report)
    assert "No news was fabricated" in md
    pdf_bytes = ResearchReportGenerator.render_pdf(report)
    assert pdf_bytes.startswith(b"%PDF-")
    print("[PASS] Unavailable Agent Edge Case: handled honestly in JSON, MD, and PDF")


def test_api_download_endpoints():
    client = TestClient(app)

    r_json = client.get("/api/v1/market/report/INFY?market=NSE&period=6%20Months")
    assert r_json.status_code == 200
    assert r_json.json()["ticker"] == "INFY"
    print("[PASS] GET /api/v1/market/report/INFY -> HTTP 200")

    r_md = client.get("/api/v1/market/report/INFY/markdown?market=NSE&period=6%20Months")
    assert r_md.status_code == 200
    assert "text/markdown" in r_md.headers.get("content-type", "")
    assert "INFY_research_report.md" in r_md.headers.get("content-disposition", "")
    assert "# AI-Powered Equity Research Report" in r_md.text
    print("[PASS] GET /api/v1/market/report/INFY/markdown -> HTTP 200")

    r_pdf = client.get("/api/v1/market/report/INFY/pdf?market=NSE&period=6%20Months")
    assert r_pdf.status_code == 200
    assert r_pdf.headers.get("content-type", "").startswith("application/pdf")
    assert "INFY_research_report.pdf" in r_pdf.headers.get("content-disposition", "")
    assert r_pdf.content.startswith(b"%PDF-")
    print(f"[PASS] GET /api/v1/market/report/INFY/pdf -> HTTP 200 ({len(r_pdf.content)} bytes)")

    r_exp = client.post(
        "/api/v1/market/report/export",
        json={"ticker": "AAPL", "market": "NASDAQ", "period": "6 Months", "format": "pdf"},
    )
    assert r_exp.status_code == 200
    assert r_exp.content.startswith(b"%PDF-")
    print(f"[PASS] POST /api/v1/market/report/export (pdf) -> HTTP 200 ({len(r_exp.content)} bytes)")


if __name__ == "__main__":
    test_structured_report_and_epistemic_labels()
    test_markdown_and_pdf_rendering()
    test_unavailable_agent_no_fabrication()
    test_api_download_endpoints()
    print("ALL MODULE 8 RESEARCH REPORT GENERATION TESTS PASSED!")
