from pathlib import Path
from uuid import uuid4
from datetime import datetime, timezone
from io import BytesIO
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.lib import colors
from reportlab.lib.units import mm
from xml.sax.saxutils import escape

REPORT_DIR = Path(__file__).resolve().parent.parent / "generated_reports"
REPORT_DIR.mkdir(parents=True, exist_ok=True)

# Demo registry. For production, store report_id, owner_id and path in your database.
REPORT_OWNERS = {}

def create_pdf_report(report: dict) -> tuple[str, str]:
    report_id = uuid4().hex
    ticker = "".join(c for c in report.get("ticker", "stock") if c.isalnum())[:15]
    filename = f"{ticker}_research_report_{report_id[:8]}.pdf"
    path = REPORT_DIR / filename

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="ReportTitle", parent=styles["Title"], alignment=TA_CENTER,
                              textColor=colors.HexColor("#17365D"), spaceAfter=14))
    styles.add(ParagraphStyle(name="SectionHeading", parent=styles["Heading2"],
                              textColor=colors.HexColor("#174A7E"), spaceBefore=12, spaceAfter=6))
    styles.add(ParagraphStyle(name="BodySmall", parent=styles["BodyText"], fontSize=8,
                              leading=11, spaceAfter=4, wordWrap="CJK"))
    story = [Paragraph(escape(report.get("title", "Research Report")), styles["ReportTitle"])]
    for label, key in [("Ticker","ticker"),("Company","company_name"),("Market","market"),
                       ("Analysis Period","analysis_period"),("Generated At","generated_at"),
                       ("Status","status")]:
        story.append(Paragraph(f"<b>{label}:</b> {escape(str(report.get(key) or 'Unavailable'))}", styles["BodyText"]))
    story.append(Spacer(1, 8))
    story.append(Paragraph("Supervisor Execution Plan", styles["SectionHeading"]))
    for i, item in enumerate(report.get("execution_plan", []), 1):
        story.append(Paragraph(f"{i}. {escape(str(item))}", styles["BodyText"]))
    story.append(Paragraph("Execution Progress", styles["SectionHeading"]))
    for item in report.get("progress", []):
        line = f"{item.get('task')} — {item.get('status')}: {item.get('detail')}"
        story.append(Paragraph(escape(line), styles["BodySmall"]))
    story.append(Paragraph("Structured Agent Validation", styles["SectionHeading"]))
    for name, item in report.get("validation", {}).items():
        story.append(Paragraph(f"{escape(name)}: {escape(item.get('status','unknown'))}", styles["BodyText"]))
    story.append(Paragraph("Agent Findings", styles["SectionHeading"]))
    for name, output in report.get("agent_outputs", {}).items():
        story.append(Paragraph(escape(name.replace("_", " ").title()), styles["Heading3"]))
        if output is None:
            story.append(Paragraph("UNAVAILABLE — no validated result after configured retries.", styles["BodyText"]))
        else:
            # JSON is escaped before it is passed to ReportLab's paragraph parser.
            import json
            serialized = json.dumps(output, ensure_ascii=False, indent=2, default=str)
            for line in serialized.splitlines():
                story.append(Paragraph(escape(line) or "&#160;", styles["BodySmall"]))
    story.append(Paragraph("Agent Failures and Data Gaps", styles["SectionHeading"]))
    if report.get("agent_errors"):
        for name, error in report["agent_errors"].items():
            story.append(Paragraph(escape(f"{name}: {error}"), styles["BodySmall"]))
    else:
        story.append(Paragraph("No agent failures were recorded.", styles["BodyText"]))
    story.append(Paragraph("Conclusion", styles["SectionHeading"]))
    story.append(Paragraph(escape(report.get("conclusion", "")), styles["BodyText"]))
    story.append(Spacer(1, 8))
    story.append(Paragraph(escape(report.get("disclaimer", "")), styles["Italic"]))
    doc = SimpleDocTemplate(str(path), pagesize=A4, rightMargin=17*mm, leftMargin=17*mm,
                            topMargin=16*mm, bottomMargin=16*mm, title=report.get("title","Research Report"))
    doc.build(story)
    return report_id, filename

def register_report(report_id: str, owner_id: int, filename: str):
    REPORT_OWNERS[report_id] = {"owner_id": owner_id, "filename": filename}

def get_owned_report(report_id: str, owner_id: int) -> Path | None:
    item = REPORT_OWNERS.get(report_id)
    if not item or item["owner_id"] != owner_id:
        return None
    path = REPORT_DIR / item["filename"]
    return path if path.is_file() else None
