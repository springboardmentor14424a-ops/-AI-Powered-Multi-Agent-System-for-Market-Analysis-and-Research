from app.services.report_export import (
    format_report_markdown,
    format_report_pdf_bytes,
)


def sample_report():
    agent = {
        "status": "complete",
        "summary": "Analysis summary",
        "metrics": [],
        "findings": [
            {
                "claimType": "fact",
                "statement": "A verified finding",
                "evidenceRef": "source-001",
                "sourceUrl": "https://example.com/evidence",
                "timestamp": "2027-01-01T10:00:00Z",
                "confidence": 0.95,
            }
        ],
        "positiveFactors": [],
        "negativeFactors": [],
        "warnings": [],
        "dataGaps": [],
        "limitations": [],
        "newsItems": [],
    }
    return {
        "title": "StockPilot Regression Report",
        "taskId": "task-test-001",
        "version": 1,
        "status": "complete",
        "generatedAt": "2027-01-01T10:00:00Z",
        "period": "1Y",
        "dataSourceMode": "demo",
        "instrument": {
            "exchange": "NSE",
            "ticker": "TEST",
            "currency": "INR",
        },
        "executiveSummary": "Regression test summary",
        "companyOverview": {
            "summary": "Company overview",
            "sector": "Technology",
            "industry": "Software",
            "marketCapFormatted": "100 Cr",
        },
        "historicalPriceSummary": {
            "latestClose": None,
            "periodReturnPct": 2.5,
            "periodHigh": 120,
            "periodLow": 90,
            "avgDailyVolume": 1000,
            "observations": 250,
        },
        "fundamentalSection": agent,
        "technicalSection": agent,
        "newsSection": agent,
        "riskSection": agent,
        "conflicts": [],
        "scenarios": {
            "bull": "Positive",
            "base": "Neutral",
            "bear": "Negative",
        },
        "sources": [
            {
                "title": "Primary source",
                "provider": "Example Provider",
                "sourceType": "market_data",
                "sourceId": "persisted-source-001",
                "publishedAt": "2027-01-01T09:00:00Z",
                "retrievedAt": "2027-01-01T10:00:00Z",
                "url": "https://example.com/" + "a" * 300,
            }
        ],
        "missingInformation": ["Insufficient historical coverage"],
        "uncertaintyAndLimitations": ["Demo data limitation"],
        "methodologyNotes": ["Calculations use normalized OHLCV data"],
        "disclaimer": "For informational purposes only.",
    }


def test_markdown_export_contains_complete_report_and_traceability():
    report = sample_report()
    output = format_report_markdown(report)

    for expected in (
        "Executive Summary",
        "Company Overview",
        "Historical Price Overview",
        "Fundamental Analysis Agent",
        "Technical Analysis Agent",
        "News & Sentiment Agent",
        "Risk Analysis Agent",
        "Cross-Agent Disagreements",
        "Analytical Scenarios",
        "Evidence Sources & Timestamps",
        "persisted-source-001",
        "Missing Information",
        "Insufficient historical coverage",
        "Uncertainty & Limitations",
        "Methodology",
        "Disclaimer",
        "https://example.com/evidence",
    ):
        assert expected in output


def test_markdown_export_handles_null_numbers_and_table_characters():
    report = sample_report()
    report["companyOverview"]["summary"] = "Research | test\nsecond line"
    report["historicalPriceSummary"]["latestClose"] = None

    output = format_report_markdown(report)

    assert "Unavailable" in output
    assert r"Research \| test second line" in output


def test_pdf_export_generates_valid_nonempty_document_with_all_sources():
    report = sample_report()
    report["sources"].extend(
        {
            "title": f"Additional source {i}",
            "provider": "Regression Provider",
            "sourceType": "news",
            "sourceId": f"source-{i}",
            "publishedAt": "2027-01-01T09:00:00Z",
            "retrievedAt": "2027-01-01T10:00:00Z",
            "url": f"https://example.com/source-{i}",
        }
        for i in range(12)
    )

    output = format_report_pdf_bytes(report)

    assert output.startswith(b"%PDF-")
    assert b"%%EOF" in output[-2048:]
    assert len(output) > 1000
