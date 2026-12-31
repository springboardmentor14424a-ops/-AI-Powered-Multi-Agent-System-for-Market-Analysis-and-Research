from __future__ import annotations

from io import BytesIO
from typing import Any


def format_report_markdown(report: dict[str, Any]) -> str:
    inst = report["instrument"]
    hps = report["historicalPriceSummary"]
    lines: list[str] = [
        f"# {report['title']}",
        "",
        f"- **Task ID:** `{report['taskId']}`",
        f"- **Report Version:** `v{report['version']}` ({str(report['status']).upper()})",
        f"- **Generated At:** {report['generatedAt']}",
        f"- **Exchange & Symbol:** {inst['exchange']}:{inst['ticker']} ({inst.get('providerSymbol', inst['ticker'])}) · Currency: {inst['currency']}",
        f"- **Analysis Window:** {report['period']} ({hps['dateFrom']} to {hps['dateTo']}, {hps['observations']} sessions)",
        f"- **Data Source Mode:** {report['dataSourceMode']}",
        "",
        "## 1. Executive Summary",
        report["executiveSummary"],
        "",
        "## 2. Historical Price Overview",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Latest Close | {hps['latestClose']} {inst['currency']} |",
        f"| Period Cumulative Return | {hps['periodReturnPct']}% |",
        f"| Period High / Low | {hps['periodHigh']} / {hps['periodLow']} |",
        f"| Average Daily Volume | {hps['avgDailyVolume']:,} |",
        "",
    ]

    for heading, section in (
        ("3. Fundamental Analysis Agent", report["fundamentalSection"]),
        ("4. Technical Analysis Agent", report["technicalSection"]),
        ("5. News & Sentiment Agent", report["newsSection"]),
        ("6. Risk & Cross-Agent Conflicts", report["riskSection"]),
    ):
        lines.extend([
            f"## {heading}",
            f"- **Agent Status:** {str(section['status']).upper()}",
            f"- **Summary:** {section['summary']}",
            "",
        ])
        if section.get("metrics"):
            lines.append("| Metric | Value | Status | Formula / Reason |")
            lines.append("| --- | --- | --- | --- |")
            for m in section["metrics"]:
                reason = f" — {m['reason']}" if m.get("reason") else ""
                lines.append(f"| {m['name']} | {m['formatted']} | {m['status']} | `{m['formula']}`{reason} |")
            lines.append("")
        if section.get("findings"):
            lines.append("**Claim Provenance & Citations:**")
            for f in section["findings"]:
                url_part = f" ([Source]({f['sourceUrl']}))" if f.get("sourceUrl") else ""
                ts_part = f" · {f['timestamp']}" if f.get("timestamp") else ""
                lines.append(f"- `[{f['claimType']}]` {f['statement']} — *{f['evidenceRef']}{ts_part}*{url_part}")
            lines.append("")

    if report.get("conflicts"):
        lines.append("## 7. Cross-Agent Disagreements")
        for c in report["conflicts"]:
            lines.append(f"- **{c['title']} ({c['severity']} severity):** {c['description']}")
        lines.append("")

    sc = report.get("scenarios") or {}
    lines.extend([
        "## 8. Analytical Scenarios",
        f"- **Constructive:** {sc.get('bull', 'Unavailable')}",
        f"- **Baseline:** {sc.get('base', 'Unavailable')}",
        f"- **Downside:** {sc.get('bear', 'Unavailable')}",
        "",
        "## 9. Evidence Sources & Timestamps",
    ])
    for s in report.get("sources") or []:
        url_part = f" — {s['url']}" if s.get("url") else ""
        lines.append(f"- **{s['title']}** ({s['provider']} · {s['sourceType']} · Retrieved {s['retrievedAt']}){url_part}")
    lines.append("")

    lines.append("## 10. Missing Data, Limitations & Disclaimer")
    for m in report.get("missingInformation") or []:
        lines.append(f"- Missing: {m}")
    for l in report.get("uncertaintyAndLimitations") or []:
        lines.append(f"- Limitation: {l}")
    lines.extend(["", f"> {report['disclaimer']}"])

    return "\n".join(lines)


def format_report_pdf_bytes(report: dict[str, Any]) -> bytes:
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas

    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    width, height = letter
    margin_x = 46
    max_chars = 92
    y = height - 48

    def write_wrapped(text: str, font_name: str = "Helvetica", size: int = 9, leading: int = 13) -> None:
        nonlocal y
        c.setFont(font_name, size)
        words = (text or "").split()
        line = ""
        lines_out: list[str] = []
        for w in words:
            if len(line) + len(w) + 1 <= max_chars:
                line = f"{line} {w}".strip()
            else:
                lines_out.append(line)
                line = w
        if line:
            lines_out.append(line)
        if not lines_out:
            lines_out = [""]
        for ln in lines_out:
            if y < 52:
                c.showPage()
                y = height - 48
                c.setFont(font_name, size)
            c.drawString(margin_x, y, ln)
            y -= leading

    inst = report["instrument"]
    write_wrapped(report["title"], "Helvetica-Bold", 13, 18)
    write_wrapped(
        f"Task: {report['taskId']} | Version: v{report['version']} ({str(report['status']).upper()}) | "
        f"Exchange: {inst['exchange']}:{inst['ticker']} ({inst['currency']}) | Generated: {report['generatedAt']}",
        "Helvetica",
        8,
        12,
    )
    y -= 6

    write_wrapped("Executive Summary", "Helvetica-Bold", 11, 16)
    write_wrapped(report["executiveSummary"], "Helvetica", 9, 13)
    y -= 6

    for heading, sec in (
        ("Fundamental Analysis", report["fundamentalSection"]),
        ("Technical Analysis", report["technicalSection"]),
        ("News & Sentiment", report["newsSection"]),
        ("Risk & Conflicts", report["riskSection"]),
    ):
        write_wrapped(f"{heading} [{str(sec['status']).upper()}]", "Helvetica-Bold", 11, 16)
        write_wrapped(sec["summary"], "Helvetica", 9, 13)
        for m in sec.get("metrics") or []:
            reason = f" ({m['reason']})" if m.get("reason") else ""
            write_wrapped(f"  - {m['name']}: {m['formatted']} [{m['status']}]{reason}", "Helvetica", 8, 12)
        for f in (sec.get("findings") or [])[:5]:
            write_wrapped(f"  * [{f['claimType']}] {f['statement']} ({f['evidenceRef']})", "Helvetica", 8, 12)
        y -= 4

    if report.get("sources"):
        write_wrapped("Evidence Sources", "Helvetica-Bold", 11, 16)
        for s in report["sources"][:12]:
            write_wrapped(
                f"  - {s['title']} | {s['provider']} | Retrieved {s['retrievedAt']} {s.get('url', '')}",
                "Helvetica",
                8,
                12,
            )
        y -= 4

    write_wrapped("Disclaimer & Limitations", "Helvetica-Bold", 10, 14)
    for l in (report.get("uncertaintyAndLimitations") or [])[:6]:
        write_wrapped(f"  - {l}", "Helvetica", 8, 12)
    write_wrapped(report["disclaimer"], "Helvetica-Oblique", 8, 12)

    c.save()
    return buf.getvalue()
