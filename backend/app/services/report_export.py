from __future__ import annotations

from html import escape
from io import BytesIO
from typing import Any
from urllib.parse import quote


def _md(value: Any) -> str:
    return str(value if value is not None else "Unavailable").replace("\\", "\\\\").replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def _url(value: Any) -> str:
    raw = str(value or "").strip()
    if raw.startswith(("https://", "http://")):
        return raw.replace(" ", "%20").replace(")", "%29")
    return ""


def _number(value: Any, suffix: str = "") -> str:
    if value is None:
        return "Unavailable"
    try:
        return f"{float(value):,.4f}".rstrip("0").rstrip(".") + suffix
    except (TypeError, ValueError, OverflowError):
        return _md(value)


def format_report_markdown(report: dict[str, Any]) -> str:
    inst = report.get("instrument") or {}
    hps = report.get("historicalPriceSummary") or {}
    lines = [
        f"# {_md(report.get('title', 'StockPilot Research Report'))}", "",
        f"- **Task ID:** `{_md(report.get('taskId'))}`",
        f"- **Report Version:** `v{_md(report.get('version'))}` ({_md(report.get('status', 'partial')).upper()})",
        f"- **Generated At:** {_md(report.get('generatedAt'))}",
        f"- **Exchange & Symbol:** {_md(inst.get('exchange'))}:{_md(inst.get('ticker'))} ({_md(inst.get('providerSymbol', inst.get('ticker')))}) · Currency: {_md(inst.get('currency'))}",
        f"- **Analysis Window:** {_md(report.get('period'))} ({_md(hps.get('dateFrom'))} to {_md(hps.get('dateTo'))}, {_md(hps.get('observations'))} sessions)",
        f"- **Data Source Mode:** {_md(report.get('dataSourceMode'))}", "",
        "## 1. Executive Summary", _md(report.get('executiveSummary')), "",
        "## 2. Company Overview",
        _md((report.get('companyOverview') or {}).get('summary')),
    ]
    co = report.get("companyOverview") or {}
    lines += [
        f"- Sector: {_md(co.get('sector'))}",
        f"- Industry: {_md(co.get('industry'))}",
        f"- Market capitalization: {_md(co.get('marketCapFormatted'))} {_md(co.get('currency', inst.get('currency')))}",
        f"- Data provenance: {_md(co.get('provenanceNote'))}", "",
        "## 3. Historical Price Overview", "| Metric | Value |", "| --- | --- |",
        f"| Latest Close | {_number(hps.get('latestClose'))} {_md(inst.get('currency'))} |",
        f"| Period Cumulative Return | {_number(hps.get('periodReturnPct'), '%')} |",
        f"| Period High / Low | {_number(hps.get('periodHigh'))} / {_number(hps.get('periodLow'))} |",
        f"| Average Daily Volume | {_number(hps.get('avgDailyVolume'))} |",
        f"| Observations | {_md(hps.get('observations'))} |", "",
    ]
    sections = (
        ("4. Fundamental Analysis Agent", "fundamentalSection"),
        ("5. Technical Analysis Agent", "technicalSection"),
        ("6. News & Sentiment Agent", "newsSection"),
        ("7. Risk Analysis Agent", "riskSection"),
    )
    for heading, key in sections:
        section = report.get(key) or {}
        lines += [f"## {heading}", f"- **Agent Status:** {_md(section.get('status', 'unavailable')).upper()}",
                  f"- **Summary:** {_md(section.get('summary'))}", ""]
        metrics = section.get("metrics") or []
        if metrics:
            lines += ["| Metric | Value | Status | Formula / Reason |", "| --- | --- | --- | --- |"]
            for m in metrics:
                lines.append("| " + " | ".join(_md(m.get(k)) for k in ("name", "formatted", "status", "formula")) +
                             (" — " + _md(m.get("reason")) if m.get("reason") else "") + " |")
            lines.append("")
        for label in ("positiveFactors", "negativeFactors", "warnings", "dataGaps", "limitations"):
            values = section.get(label) or []
            if values:
                lines.append(f"**{label}:**")
                lines.extend(f"- {_md(v)}" for v in values)
                lines.append("")
        if section.get("findings"):
            lines += ["**Claim Provenance & Citations:**"]
            for finding in section["findings"]:
                link = _url(finding.get("sourceUrl"))
                suffix = f" — [{_md(link)}]({link})" if link else ""
                lines.append(f"- `[{_md(finding.get('claimType'))}]` {_md(finding.get('statement'))} — *{_md(finding.get('evidenceRef'))} · {_md(finding.get('timestamp'))}*{suffix}")
            lines.append("")
        for article in section.get("newsItems") or []:
            link = _url(article.get("url"))
            lines.append(f"- **{_md(article.get('headline'))}** — {_md(article.get('publisher'))}; published {_md(article.get('publishedAt'))}; retrieved {_md(article.get('retrievedAt'))}; sentiment {_md(article.get('sentiment'))}" + (f" ([article]({link}))" if link else ""))
            if article.get("summary"):
                lines.append(f"  - {_md(article.get('summary'))}")
        if section.get("newsItems"):
            lines.append("")
        ml = section.get("mlBaseline")
        if ml:
            lines += ["**ML Baseline (non-predictive):**", f"- Status: {_md(ml.get('status'))}; model: {_md(ml.get('modelName'))}",
                      f"- Target: {_md(ml.get('targetDefinition'))}; train/test samples: {_md(ml.get('trainSamples'))}/{_md(ml.get('testSamples'))}",
                      f"- Accuracy: {_number(ml.get('accuracy'))}; baseline up-rate: {_number(ml.get('baselineUpRate'))}",
                      f"- Notice: {_md(ml.get('nonPredictiveNotice'))}", ""]
    lines += ["## 8. Cross-Agent Disagreements"]
    for c in report.get("conflicts") or []:
        lines.append(f"- **{_md(c.get('title'))} ({_md(c.get('severity'))} severity):** {_md(c.get('description'))} Evidence A: {_md(c.get('evidenceA'))}. Evidence B: {_md(c.get('evidenceB'))}.")
    if not report.get("conflicts"):
        lines.append("- No recorded cross-agent conflicts.")
    lines += ["", "## 9. Analytical Scenarios"]
    scenarios = report.get("scenarios") or {}
    lines += [f"- **Constructive:** {_md(scenarios.get('bull'))}", f"- **Baseline:** {_md(scenarios.get('base'))}", f"- **Downside:** {_md(scenarios.get('bear'))}", "",
              "## 10. Evidence Sources & Timestamps"]
    for src in report.get("sources") or []:
        link = _url(src.get("url"))
        lines.append(f"- **{_md(src.get('title'))}** ({_md(src.get('provider'))} · {_md(src.get('sourceType'))}; published {_md(src.get('publishedAt'))}; retrieved {_md(src.get('retrievedAt'))}; source ID {_md(src.get('sourceId'))})" + (f" — [{_md(link)}]({link})" if link else ""))
    lines += ["", "## 11. Missing Information"]
    lines.extend(f"- {_md(v)}" for v in report.get("missingInformation") or [])
    if not report.get("missingInformation"):
        lines.append("- None recorded.")
    lines += ["", "## 12. Uncertainty & Limitations"]
    lines.extend(f"- {_md(v)}" for v in report.get("uncertaintyAndLimitations") or [])
    lines += ["", "## 13. Methodology"]
    lines.extend(f"- {_md(v)}" for v in report.get("methodologyNotes") or [])
    lines += ["", "## 14. Disclaimer", f"> {_md(report.get('disclaimer'))}"]
    return "\n".join(lines)


def format_report_pdf_bytes(report: dict[str, Any]) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether

    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, rightMargin=42, leftMargin=42, topMargin=42, bottomMargin=42,
                            title=str(report.get("title") or "StockPilot Research Report"))
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="SPTitle", parent=styles["Title"], fontSize=16, leading=20, alignment=TA_LEFT))
    styles.add(ParagraphStyle(name="SPH1", parent=styles["Heading2"], fontSize=11, leading=14, spaceBefore=10, spaceAfter=5))
    styles.add(ParagraphStyle(name="SPBody", parent=styles["BodyText"], fontSize=8, leading=10, spaceAfter=3, wordWrap="CJK"))
    styles.add(ParagraphStyle(name="SPSmall", parent=styles["BodyText"], fontSize=7, leading=9, wordWrap="CJK"))
    story = []
    def para(value: Any, style="SPBody"):
        raw = str(value if value is not None else "Unavailable")
        safe = escape(raw).replace("\n", "<br/>")
        story.append(Paragraph(safe, styles[style]))
    def heading(value: str):
        para(value, "SPH1")
    def link_para(prefix: str, url: Any):
        safe_url = _url(url)
        if safe_url:
            story.append(Paragraph(f"{escape(prefix)} <link href=\"{escape(safe_url, quote=True)}\" color=\"blue\">{escape(safe_url)}</link>", styles["SPSmall"]))
        else:
            para(prefix, "SPSmall")
    def table(rows):
        t = Table(rows, colWidths=[1.55*inch, 4.85*inch], repeatRows=1, hAlign="LEFT")
        t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#e8edf3")),
                               ("GRID",(0,0),(-1,-1),0.35,colors.HexColor("#b8c1cc")),
                               ("VALIGN",(0,0),(-1,-1),"TOP"),("FONTSIZE",(0,0),(-1,-1),7),
                               ("LEFTPADDING",(0,0),(-1,-1),4),("RIGHTPADDING",(0,0),(-1,-1),4),
                               ("TOPPADDING",(0,0),(-1,-1),3),("BOTTOMPADDING",(0,0),(-1,-1),3)]))
        story.append(t); story.append(Spacer(1,5))
    inst = report.get("instrument") or {}; hps = report.get("historicalPriceSummary") or {}; co = report.get("companyOverview") or {}
    para(report.get("title", "StockPilot Research Report"), "SPTitle")
    para(f"Task {report.get('taskId')} | Version {report.get('version')} | Status {report.get('status')} | Generated {report.get('generatedAt')}")
    para(f"Instrument: {inst.get('exchange')}:{inst.get('ticker')} ({inst.get('providerSymbol', inst.get('ticker'))}) | Currency: {inst.get('currency')} | Period: {report.get('period')} | Data mode: {report.get('dataSourceMode')}")
    heading("1. Executive Summary"); para(report.get("executiveSummary"))
    heading("2. Company Overview"); para(co.get("summary"))
    table([["Company attribute", "Value"], ["Sector", str(co.get("sector") or "Unavailable")],
           ["Industry", str(co.get("industry") or "Unavailable")], ["Market capitalization", f"{co.get('marketCapFormatted', 'Unavailable')} {co.get('currency', inst.get('currency', ''))}"],
           ["Provenance", str(co.get("provenanceNote") or "Unavailable")]])
    heading("3. Historical Price Overview")
    table([["Metric", "Value"], ["Latest close", f"{_number(hps.get('latestClose'))} {inst.get('currency','')}"],
           ["Period return", _number(hps.get("periodReturnPct"), "%")], ["Period high / low", f"{_number(hps.get('periodHigh'))} / {_number(hps.get('periodLow'))}"],
           ["Average daily volume", _number(hps.get("avgDailyVolume"))], ["Observations", str(hps.get("observations", "Unavailable"))],
           ["Date range", f"{hps.get('dateFrom')} to {hps.get('dateTo')}"]])
    for title, key in [("4. Fundamental Analysis", "fundamentalSection"), ("5. Technical Analysis", "technicalSection"),
                       ("6. News & Sentiment", "newsSection"), ("7. Risk Analysis", "riskSection")]:
        sec = report.get(key) or {}
        heading(f"{title} [{str(sec.get('status','unavailable')).upper()}]")
        para(sec.get("summary"))
        for label in ("positiveFactors", "negativeFactors", "warnings", "dataGaps", "limitations"):
            for item in sec.get(label) or []:
                para(f"{label}: {item}")
        for metric in sec.get("metrics") or []:
            para(f"Metric — {metric.get('name')}: {metric.get('formatted')} | status: {metric.get('status')} | formula: {metric.get('formula')} | reason: {metric.get('reason')}", "SPSmall")
        for finding in sec.get("findings") or []:
            para(f"[{finding.get('claimType')}] {finding.get('statement')} | Evidence: {finding.get('evidenceRef')} | Timestamp: {finding.get('timestamp')} | Confidence: {finding.get('confidence')}")
            link_para("Source", finding.get("sourceUrl"))
        for article in sec.get("newsItems") or []:
            para(f"News: {article.get('headline')} | {article.get('publisher')} | Published: {article.get('publishedAt')} | Retrieved: {article.get('retrievedAt')} | Sentiment: {article.get('sentiment')}")
            para(article.get("summary"))
            link_para("Article", article.get("url"))
        ml = sec.get("mlBaseline")
        if ml:
            para(f"ML baseline: {ml}")
    heading("8. Cross-Agent Disagreements")
    for conflict in report.get("conflicts") or []:
        para(f"{conflict.get('title')} [{conflict.get('severity')}] — {conflict.get('description')} | Agents: {conflict.get('agentsInvolved')} | Evidence A: {conflict.get('evidenceA')} | Evidence B: {conflict.get('evidenceB')}")
    heading("9. Analytical Scenarios")
    sc = report.get("scenarios") or {}
    for label in ("bull", "base", "bear"):
        para(f"{label.title()}: {sc.get(label, 'Unavailable')}")
    heading("10. Evidence Sources & Timestamps")
    for src in report.get("sources") or []:
        para(f"{src.get('title')} | Provider: {src.get('provider')} | Type: {src.get('sourceType')} | Source ID: {src.get('sourceId')} | Published: {src.get('publishedAt')} | Retrieved: {src.get('retrievedAt')}")
        link_para("Source URL", src.get("url"))
    heading("11. Missing Information")
    for item in report.get("missingInformation") or []: para(item)
    heading("12. Uncertainty & Limitations")
    for item in report.get("uncertaintyAndLimitations") or []: para(item)
    heading("13. Methodology")
    for item in report.get("methodologyNotes") or []: para(item)
    heading("14. Disclaimer"); para(report.get("disclaimer"))
    doc.build(story)
    return buf.getvalue()
