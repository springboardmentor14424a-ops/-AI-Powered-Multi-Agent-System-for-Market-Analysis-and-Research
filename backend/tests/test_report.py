from app.models import ResearchReport
from app.services import supervisor
from app.services.market_data import NoDataError
from tests.test_supervisor import (  # noqa: F401
    _fake_fundamental,
    _fake_history,
    _fake_news,
    client_and_db,
)


def test_report_generated_and_exported_markdown_and_pdf(client_and_db, monkeypatch):
    tc = client_and_db
    monkeypatch.setattr(supervisor, "analyze_fundamentals", _fake_fundamental)
    monkeypatch.setattr(supervisor.market_data, "fetch_history", lambda t, m, p: _fake_history(t, m))
    monkeypatch.setattr(
        supervisor, "analyze_company_news", lambda t, m, db=None, user_id=None: _fake_news(t, m)
    )

    r = tc.post("/research", json={"ticker": "AAPL", "market": "NASDAQ", "requested_period": "1Y"})
    assert r.status_code == 201
    task_id = r.json()["task_id"]

    # Report persisted automatically
    rep = tc.get(f"/research/{task_id}/report")
    assert rep.status_code == 200
    body = rep.json()
    md = body["report_content"]
    for section in [
        "## 1. Company Overview",
        "## 2. Executive Summary",
        "## 3. Fundamental Analysis",
        "## 4. Technical Analysis",
        "## 5. News & Sentiment Summary",
        "## 6. Risk Assessment",
        "## 7. Conflicting Findings",
        "## 8. Data Limitations & Uncertainty",
        "## 9. Sources & Timestamps",
    ]:
        assert section in md
    assert "[FACT]" in md
    assert "[CALCULATED]" in md
    assert "[MODEL/AI]" in md
    assert "Technical uptrend vs. declining earnings" in md

    # Export Markdown
    md_res = tc.get(f"/research/{task_id}/report/export?format=markdown")
    assert md_res.status_code == 200
    assert "text/markdown" in md_res.headers["content-type"]
    assert 'filename="AAPL_research_report.md"' in md_res.headers["content-disposition"]
    assert "## 1. Company Overview" in md_res.text

    # Export PDF
    pdf_res = tc.get(f"/research/{task_id}/report/export?format=pdf")
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert 'filename="AAPL_research_report.pdf"' in pdf_res.headers["content-disposition"]
    assert pdf_res.content.startswith(b"%PDF-")

    # Regenerate updates existing report without creating duplicate row
    regen = tc.post(f"/research/{task_id}/report/regenerate")
    assert regen.status_code == 200
    db = tc.Session()
    assert db.query(ResearchReport).filter(ResearchReport.task_id == task_id).count() == 1
    db.close()

    # Privacy check
    tc.active["id"] = tc.u2_id
    assert tc.get(f"/research/{task_id}/report").status_code == 404
    assert tc.get(f"/research/{task_id}/report/export?format=pdf").status_code == 404


def test_report_marks_unavailable_agents_without_inventing(client_and_db, monkeypatch):
    tc = client_and_db
    monkeypatch.setattr(
        supervisor,
        "analyze_fundamentals",
        lambda t, m: (_ for _ in ()).throw(NoDataError("No financials")),
    )
    monkeypatch.setattr(supervisor.market_data, "fetch_history", lambda t, m, p: _fake_history(t, m))
    monkeypatch.setattr(
        supervisor, "analyze_company_news", lambda t, m, db=None, user_id=None: _fake_news(t, m)
    )

    task_id = tc.post("/research", json={"ticker": "TEST", "market": "NASDAQ"}).json()["task_id"]
    md = tc.get(f"/research/{task_id}/report").json()["report_content"]
    assert "Fundamental analysis is unavailable" in md


def test_report_custom_sections_filtering(client_and_db, monkeypatch):
    tc = client_and_db
    monkeypatch.setattr(supervisor, "analyze_fundamentals", _fake_fundamental)
    monkeypatch.setattr(supervisor.market_data, "fetch_history", lambda t, m, p: _fake_history(t, m))
    monkeypatch.setattr(
        supervisor, "analyze_company_news", lambda t, m, db=None, user_id=None: _fake_news(t, m)
    )

    task_id = tc.post("/research", json={"ticker": "AAPL", "market": "NASDAQ"}).json()["task_id"]

    res = tc.get(f"/research/{task_id}/report?sections=overview,risk")
    assert res.status_code == 200
    md = res.json()["report_content"]
    assert "## 1. Company Overview" in md
    assert "## 6. Risk Assessment" in md
    assert "## 3. Fundamental Analysis" not in md
    assert "## 4. Technical Analysis" not in md

    exp = tc.get(f"/research/{task_id}/report/export?format=markdown&sections=summary,sources")
    assert exp.status_code == 200
    assert "## 2. Executive Summary" in exp.text
    assert "## 9. Sources & Timestamps" in exp.text
    assert "## 6. Risk Assessment" not in exp.text

    # Invalid sections only -> 422
    bad = tc.get(f"/research/{task_id}/report?sections=nonexistent")
    assert bad.status_code == 422

    # Evaluation metrics endpoint
    m = tc.get("/research/metrics")
    assert m.status_code == 200
    mdata = m.json()
    assert mdata["total_tasks"] == 1
    assert mdata["completed_tasks"] == 1
    assert mdata["completion_rate_pct"] == 100.0
    assert mdata["agent_completion_rate_pct"] == 100.0
    assert mdata["citation_validity_pct"] == 100.0
    assert mdata["report_completeness_pct"] == 100.0
    assert mdata["avg_cost_per_report_usd"] == 0.0
