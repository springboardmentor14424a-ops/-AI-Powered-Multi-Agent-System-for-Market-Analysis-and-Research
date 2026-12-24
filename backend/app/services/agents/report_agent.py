"""
Report Generation Agent.
Synthesizes validated outputs from Fundamental, Technical, News & Sentiment, Risk,
Cross-Agent Validation, and 1-Week Price Forecast into a comprehensive,
institutional-grade research report with explicit separation between:
- [FACTUAL DATA]
- [CALCULATED METRICS]
- [AI-GENERATED INTERPRETATION]

Supports export to structured JSON, Markdown (.md), printable HTML (.html), and genuine binary PDF (.pdf).
"""

from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
import os
import html
import logging

import yfinance as yf
from fpdf import FPDF

from app.config import get_settings
from app.schemas.agent_schemas import (
    FundamentalAnalysisResponse,
    TechnicalAnalysisResponse,
    NewsSentimentResponse,
    RiskAnalysisResponse,
    WeeklyPredictionSummary,
    AgentOutputValidationReport,
    InvestmentReportSection,
    ReportSourceLink,
    ReportGenerationResponse,
)
from app.services.gemini_service import generate_gemini_content

logger = logging.getLogger(__name__)


def _fmt_currency_large(val: Optional[float]) -> str:
    if val is None:
        return "N/A"
    abs_v = abs(val)
    sign = "-" if val < 0 else ""
    if abs_v >= 1e12:
        return f"{sign}${abs_v / 1e12:.2f}T"
    if abs_v >= 1e9:
        return f"{sign}${abs_v / 1e9:.2f}B"
    if abs_v >= 1e6:
        return f"{sign}${abs_v / 1e6:.2f}M"
    return f"{sign}${abs_v:,.0f}"


def _fetch_company_overview(
    symbol: str,
    company_name: str,
    current_price: Optional[float],
) -> Dict[str, Any]:
    """
    Retrieves factual company metadata (sector, industry, exchange, market cap, 52W range, summary)
    with graceful fallback when offline or mocked.
    """
    overview: Dict[str, Any] = {
        "symbol": symbol,
        "company_name": company_name or symbol,
        "sector": "Unavailable",
        "industry": "Unavailable",
        "exchange": "Unavailable",
        "currency": "USD",
        "country": "Unavailable",
        "market_cap": None,
        "market_cap_formatted": "N/A",
        "fifty_two_week_low": None,
        "fifty_two_week_high": None,
        "website": "",
        "current_price": current_price,
        "business_summary": "",
    }
    try:
        info = yf.Ticker(symbol).info or {}
        if not isinstance(info, dict):
            return overview
        resolved_name = info.get("longName") or info.get("shortName") or company_name or symbol
        mkt_cap = info.get("marketCap")
        summary_raw = str(info.get("longBusinessSummary") or "").strip()
        if len(summary_raw) > 420:
            cut = summary_raw[:420].rsplit(".", 1)[0]
            summary_raw = f"{cut}." if cut else summary_raw[:420] + "..."
        overview.update({
            "company_name": resolved_name,
            "sector": info.get("sector") or "Unavailable",
            "industry": info.get("industry") or "Unavailable",
            "exchange": info.get("exchange") or info.get("fullExchangeName") or "Unavailable",
            "currency": info.get("currency") or "USD",
            "country": info.get("country") or "Unavailable",
            "market_cap": mkt_cap,
            "market_cap_formatted": _fmt_currency_large(mkt_cap),
            "fifty_two_week_low": info.get("fiftyTwoWeekLow"),
            "fifty_two_week_high": info.get("fiftyTwoWeekHigh"),
            "website": info.get("website") or "",
            "business_summary": summary_raw,
        })
    except Exception as exc:
        logger.debug(f"Company overview fallback for {symbol}: {exc}")
    return overview


def _format_epistemic_content(
    factual_data: List[str],
    calculated_metrics: List[str],
    ai_interpretations: List[str],
) -> str:
    blocks: List[str] = []
    if factual_data:
        blocks.append("[FACTUAL DATA]\n" + "\n".join(f"- {item}" for item in factual_data))
    if calculated_metrics:
        blocks.append("[CALCULATED METRICS]\n" + "\n".join(f"- {item}" for item in calculated_metrics))
    if ai_interpretations:
        blocks.append("[AI-GENERATED INTERPRETATION]\n" + "\n".join(f"- {item}" for item in ai_interpretations))
    return "\n\n".join(blocks)


def _pdf_safe(text: Any) -> str:
    """Normalizes Unicode symbols so FPDF built-in fonts encode cleanly without errors."""
    s = str(text or "")
    replacements = {
        "—": "-",
        "–": "-",
        "−": "-",
        "•": "-",
        "✔": "[OK]",
        "✓": "[OK]",
        "⚠": "[!]",
        "→": "->",
        "’": "'",
        "‘": "'",
        "“": '"',
        "”": '"',
        "…": "...",
        "\u00a0": " ",
    }
    for src, dst in replacements.items():
        s = s.replace(src, dst)
    return s.encode("latin-1", "replace").decode("latin-1")


class _InstitutionalReportPDF(FPDF):
    def __init__(self, symbol: str, generated_at: str):
        super().__init__()
        self._symbol = _pdf_safe(symbol)
        self._generated_at = _pdf_safe(generated_at)

    def header(self):
        if self.page_no() == 1:
            return
    def header(self):
        if self.page_no() == 1:
            return
        self.set_x(self.l_margin)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(100, 116, 139)
        self.cell(self.epw, 6, f"StockMind Institutional Research Report | {self._symbol} | Generated {self._generated_at[:19]} UTC", align="R")
        self.ln(7)

    def footer(self):
        self.set_xy(self.l_margin, -13)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(100, 116, 139)
        self.cell(self.epw, 8, f"Page {self.page_no()} / {{nb}}  |  Informational Research Only - Not Financial Advice", align="C")


def _pdf_write_heading(pdf: FPDF, title: str, color: tuple[int, int, int] = (3, 105, 161), size: float = 10.5) -> None:
    pdf.set_x(pdf.l_margin)
    pdf.set_font("Helvetica", "B", size)
    pdf.set_text_color(*color)
    pdf.cell(pdf.epw, 6, _pdf_safe(title))
    pdf.ln(6)


def _pdf_write_para(pdf: FPDF, text: str, h: float = 4.3, size: float = 8.5, style: str = "", color: tuple[int, int, int] = (30, 41, 59)) -> None:
    pdf.set_x(pdf.l_margin)
    pdf.set_font("Helvetica", style, size)
    pdf.set_text_color(*color)
    pdf.multi_cell(pdf.epw, h, _pdf_safe(text), wrapmode="CHAR")


def render_report_pdf_bytes(report: ReportGenerationResponse) -> bytes:
    """
    Renders a multi-page institutional binary PDF (.pdf) with explicit distinction between
    Factual Data, Calculated Metrics, and AI-Generated Interpretations.
    """
    pdf = _InstitutionalReportPDF(report.symbol, report.generated_at)
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    # Cover banner
    pdf.set_fill_color(15, 23, 42)
    pdf.rect(10, 10, 190, 30, style="F")
    pdf.set_xy(14, 13)
    pdf.set_font("Helvetica", "B", 13.5)
    pdf.set_text_color(248, 250, 252)
    pdf.multi_cell(182, 5.5, _pdf_safe(report.report_title), wrapmode="CHAR")
    pdf.set_xy(14, 29)
    pdf.set_font("Helvetica", "", 8.5)
    pdf.set_text_color(148, 163, 184)
    pdf.cell(
        182,
        5,
        _pdf_safe(
            f"Generated: {report.generated_at[:19]} UTC  |  Rating: {report.rating} ({report.composite_score:.1f}/100)  |  "
            f"Conviction: {report.risk_adjusted_conviction:.1f}/100  |  Risk: {report.risk_level}"
        ),
    )
    pdf.set_xy(pdf.l_margin, 44)

    # KPI summary strip
    price_str = f"${report.current_price:.2f}" if report.current_price is not None else "N/A"
    target_str = (
        f"${report.target_price_1w:.2f} ({report.expected_change_1w_pct:+.2f}%)"
        if report.target_price_1w is not None and report.expected_change_1w_pct is not None
        else "N/A"
    )
    kpis = [
        ("Current Price", price_str),
        ("1-Week Target", target_str),
        ("Conviction", f"{report.risk_adjusted_conviction:.1f} / 100"),
        ("Risk Tier", _pdf_safe(report.risk_level)),
    ]
    x0 = 10
    y0 = pdf.get_y()
    box_w = 45.5
    for idx, (label, val) in enumerate(kpis):
        bx = x0 + idx * (box_w + 2.6)
        pdf.set_fill_color(241, 245, 249)
        pdf.set_draw_color(203, 213, 225)
        pdf.rect(bx, y0, box_w, 16, style="DF")
        pdf.set_xy(bx + 2.5, y0 + 2.5)
        pdf.set_font("Helvetica", "B", 7)
        pdf.set_text_color(100, 116, 139)
        pdf.cell(box_w - 5, 4, _pdf_safe(label.upper()))
        pdf.set_xy(bx + 2.5, y0 + 7.5)
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(box_w - 5, 6, _pdf_safe(val))
    pdf.set_xy(pdf.l_margin, y0 + 20)

    # Epistemic Evidence Legend
    pdf.set_fill_color(240, 249, 255)
    pdf.set_draw_color(186, 230, 253)
    ly = pdf.get_y()
    pdf.rect(10, ly, 190, 18, style="DF")
    pdf.set_xy(13, ly + 2)
    pdf.set_font("Helvetica", "B", 8)
    pdf.set_text_color(3, 105, 161)
    pdf.cell(184, 4, "EPISTEMIC EVIDENCE SEPARATION STANDARD")
    pdf.set_xy(13, ly + 6.5)
    pdf.set_font("Helvetica", "", 7.5)
    pdf.set_text_color(30, 41, 59)
    pdf.multi_cell(
        184,
        3.6,
        _pdf_safe(
            "[FACTUAL DATA]: Verified market prices, corporate filings, dates & URLs.  |  "
            "[CALCULATED METRICS]: Deterministic financial ratios, SMA/EMA/RSI/MACD, volatility, beta & scores.  |  "
            "[AI INTERPRETATION]: LLM-generated qualitative thesis, strengths/weaknesses, conflict resolutions & outlook."
        ),
        wrapmode="CHAR",
    )
    pdf.set_xy(pdf.l_margin, ly + 21)

    # Executive Summary
    _pdf_write_heading(pdf, "EXECUTIVE SUMMARY (AI INTERPRETATION)")
    _pdf_write_para(pdf, report.executive_summary, h=4.6, size=9.0, color=(15, 23, 42))
    pdf.ln(3)

    # Agent Timestamps Audit Strip
    if report.agent_timestamps:
        _pdf_write_heading(pdf, "AGENT EXECUTION TIMESTAMPS", size=9.5)
        ts_summary = "  |  ".join(f"{k}: {v}" for k, v in report.agent_timestamps.items())
        _pdf_write_para(pdf, ts_summary, h=4.2, size=8.0, color=(51, 65, 85))
        pdf.ln(3)

    # Highlights & Key Risks
    if report.key_highlights or report.key_risks:
        _pdf_write_heading(pdf, "KEY INVESTMENT HIGHLIGHTS", color=(5, 150, 105), size=9.5)
        for h in report.key_highlights:
            _pdf_write_para(pdf, f"- {h}", h=4.3, size=8.5)
        pdf.ln(2)
        _pdf_write_heading(pdf, "KEY RISKS & WATCHPOINTS", color=(190, 18, 60), size=9.5)
        for rk in report.key_risks:
            _pdf_write_para(pdf, f"- {rk}", h=4.3, size=8.5)
        pdf.ln(3)

    # Structured Epistemic Sections
    for sec in report.sections:
        if sec.section_key in {"sources", "limitations"}:
            continue
        _pdf_write_heading(pdf, sec.title, color=(15, 23, 42), size=10.5)
        pdf.set_draw_color(226, 232, 240)
        pdf.line(10, pdf.get_y(), 200, pdf.get_y())
        pdf.ln(2)

        has_tiers = bool(sec.factual_data or sec.calculated_metrics or sec.ai_interpretations)
        if has_tiers:
            if sec.factual_data:
                _pdf_write_heading(pdf, "[FACTUAL DATA]", color=(2, 132, 199), size=8.0)
                for item in sec.factual_data:
                    _pdf_write_para(pdf, f"- {item}", h=4.2, size=8.5)
                pdf.ln(1)

            if sec.calculated_metrics:
                _pdf_write_heading(pdf, "[CALCULATED METRICS]", color=(109, 40, 217), size=8.0)
                for item in sec.calculated_metrics:
                    _pdf_write_para(pdf, f"- {item}", h=4.2, size=8.5)
                pdf.ln(1)

            if sec.ai_interpretations:
                _pdf_write_heading(pdf, "[AI-GENERATED INTERPRETATION]", color=(180, 83, 9), size=8.0)
                for item in sec.ai_interpretations:
                    _pdf_write_para(pdf, f"- {item}", h=4.2, size=8.5)
                pdf.ln(1)
        else:
            _pdf_write_para(pdf, sec.content, h=4.3, size=8.5)
        pdf.ln(3)

    # Supporting Source Links & Timestamps
    _pdf_write_heading(pdf, f"SUPPORTING SOURCE LINKS & TIMESTAMPS ({len(report.source_links)})", color=(3, 105, 161), size=10.5)
    for sl in report.source_links:
        ts_bits = []
        if sl.published_at:
            ts_bits.append(f"Published: {sl.published_at}")
        if sl.retrieved_at:
            ts_bits.append(f"Retrieved: {sl.retrieved_at}")
        ts_label = f" ({', '.join(ts_bits)})" if ts_bits else ""
        _pdf_write_para(pdf, f"- [{sl.category}] {sl.title} - {sl.source}{ts_label}", h=4.1, size=8.0, style="B")
        pdf.set_x(pdf.l_margin)
        pdf.set_font("Helvetica", "U", 7.8)
        pdf.set_text_color(2, 132, 199)
        pdf.multi_cell(pdf.epw, 4.0, _pdf_safe(sl.url), link=sl.url, wrapmode="CHAR")
        pdf.ln(1.5)
    pdf.ln(2)

    # Data Limitations & Uncertainty
    _pdf_write_heading(pdf, f"DATA LIMITATIONS & UNCERTAINTY ({len(report.data_limitations)})", color=(180, 83, 9), size=10.5)
    for lim in report.data_limitations:
        _pdf_write_para(pdf, f"- {lim}", h=4.3, size=8.5, color=(51, 65, 85))
    pdf.ln(3)

    # Disclaimer
    _pdf_write_para(pdf, report.disclaimer, h=4.0, size=8.0, style="I", color=(100, 116, 139))

    raw = pdf.output()
    return bytes(raw)


def _render_html_tier_list(label: str, color_bg: str, color_border: str, color_txt: str, items: List[str]) -> str:
    if not items:
        return ""
    lis = "".join(f"<li>{html.escape(i)}</li>" for i in items)
    return f"""
    <div style="background:{color_bg};border-left:3px solid {color_border};padding:10px 14px;border-radius:6px;margin-top:8px;">
      <div style="font-size:10.5px;font-weight:800;letter-spacing:0.05em;color:{color_txt};margin-bottom:4px;">{html.escape(label)}</div>
      <ul style="margin:0;padding-left:18px;font-size:12.5px;color:#1e293b;">{lis}</ul>
    </div>
    """


def _build_html_report(
    symbol: str,
    company_name: str,
    report_title: str,
    generated_at: str,
    rating: str,
    composite_score: float,
    conviction: float,
    risk_level: str,
    current_price: Optional[float],
    target_price_1w: Optional[float],
    expected_change_1w_pct: Optional[float],
    agent_timestamps: Dict[str, str],
    executive_summary: str,
    sections: List[InvestmentReportSection],
    validation_report: AgentOutputValidationReport,
    source_links: List[ReportSourceLink],
    data_limitations: List[str],
    disclaimer: str,
) -> str:
    sec_html_parts = []
    for s in sections:
        if s.section_key in {"sources", "limitations"}:
            continue
        has_tiers = bool(s.factual_data or s.calculated_metrics or s.ai_interpretations)
        if has_tiers:
            body_html = (
                _render_html_tier_list("FACTUAL DATA", "#f0f9ff", "#0284c7", "#0369a1", s.factual_data)
                + _render_html_tier_list("CALCULATED METRICS", "#f5f3ff", "#7c3aed", "#5b21b6", s.calculated_metrics)
                + _render_html_tier_list("AI-GENERATED INTERPRETATION", "#fffbeb", "#d97706", "#b45309", s.ai_interpretations)
            )
        else:
            body_html = f'<div class="content">{html.escape(s.content).replace(chr(10), "<br/>")}</div>'
        sec_html_parts.append(
            f"""
            <section class="section">
                <h2>{html.escape(s.title)}</h2>
                {body_html}
            </section>
            """
        )
    sec_html = "".join(sec_html_parts)

    val_rows = "".join(
        f"""
        <tr>
            <td>{html.escape(c.agent_name)}</td>
            <td>{'VALID' if c.is_valid else 'WARNING'}</td>
            <td>{c.completeness_score:.1f}%</td>
            <td>{c.validated_metrics_count}</td>
            <td>{html.escape('; '.join(c.warnings) if c.warnings else 'None')}</td>
        </tr>
        """
        for c in validation_report.checks
    )

    conf_rows = "".join(
        f"""
        <tr>
            <td><strong>{html.escape(cf.severity)}</strong></td>
            <td>{html.escape(cf.title)}</td>
            <td>{html.escape(', '.join(cf.agents_involved))}</td>
            <td>{html.escape(cf.description)}</td>
            <td>{html.escape(cf.resolution)}</td>
        </tr>
        """
        for cf in validation_report.conflicting_findings
    ) or "<tr><td colspan='5'>No cross-agent conflicting findings detected.</td></tr>"

    ts_rows = "".join(
        f"<tr><td><strong>{html.escape(k)}</strong></td><td><code>{html.escape(v)}</code></td></tr>"
        for k, v in agent_timestamps.items()
    )

    source_items_html = "".join(
        f'<li><span style="color:#0369a1;font-weight:700;">[{html.escape(sl.category)}]</span> '
        f'<a href="{html.escape(sl.url)}" target="_blank" rel="noopener noreferrer" style="color:#0284c7;">{html.escape(sl.title)}</a> '
        f'<span style="color:#64748b;">({html.escape(sl.source)}'
        f'{f", Published: {html.escape(sl.published_at)}" if sl.published_at else ""}'
        f'{f", Retrieved: {html.escape(sl.retrieved_at)}" if sl.retrieved_at else ""})</span></li>'
        for sl in source_links
    ) or "<li>No external source links recorded.</li>"

    limitation_items_html = "".join(
        f"<li>{html.escape(lim)}</li>"
        for lim in data_limitations
    ) or "<li>No material data limitations flagged.</li>"

    price_str = f"${current_price:.2f}" if current_price is not None else "N/A"
    target_str = (
        f"${target_price_1w:.2f} ({expected_change_1w_pct:+.2f}%)"
        if target_price_1w is not None and expected_change_1w_pct is not None
        else "N/A"
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<title>{html.escape(report_title)}</title>
<style>
  body {{ font-family: 'Segoe UI', Arial, sans-serif; background: #f8fafc; color: #0f172a; margin: 0; padding: 32px; line-height: 1.6; }}
  .container {{ max-width: 980px; margin: 0 auto; background: #ffffff; padding: 36px 42px; border-radius: 12px; box-shadow: 0 4px 20px rgba(15, 23, 42, 0.08); }}
  .header {{ border-bottom: 2px solid #0ea5e9; padding-bottom: 18px; margin-bottom: 20px; display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; }}
  .title {{ font-size: 24px; font-weight: 800; color: #0f172a; margin: 0; }}
  .subtitle {{ color: #475569; font-size: 13px; margin-top: 4px; }}
  .badge {{ display: inline-block; padding: 6px 14px; border-radius: 999px; background: #e0f2fe; color: #0369a1; font-weight: 700; font-size: 13px; }}
  .legend {{ display: flex; flex-wrap: wrap; gap: 10px; background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 10px 14px; margin-bottom: 20px; font-size: 12px; }}
  .pill {{ padding: 2px 8px; border-radius: 4px; font-weight: 700; font-size: 11px; }}
  .kpi-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 24px; }}
  .kpi {{ background: #f1f5f9; padding: 12px 14px; border-radius: 8px; border-left: 3px solid #0ea5e9; }}
  .kpi-label {{ font-size: 11px; text-transform: uppercase; color: #64748b; font-weight: 700; }}
  .kpi-val {{ font-size: 16px; font-weight: 800; color: #0f172a; margin-top: 4px; }}
  .exec {{ background: #f0f9ff; border: 1px solid #bae6fd; padding: 16px; border-radius: 8px; margin-bottom: 24px; }}
  .section {{ margin-bottom: 22px; }}
  h2 {{ font-size: 16px; color: #0369a1; border-bottom: 1px solid #e2e8f0; padding-bottom: 6px; margin-bottom: 10px; }}
  .content {{ font-size: 13.5px; color: #1e293b; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 10px; font-size: 12px; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; vertical-align: top; }}
  th {{ background: #f1f5f9; font-weight: 700; color: #334155; }}
  .disclaimer {{ margin-top: 28px; padding-top: 14px; border-top: 1px solid #e2e8f0; font-size: 11.5px; color: #64748b; }}
  @media print {{ body {{ background: #fff; padding: 0; }} .container {{ box-shadow: none; padding: 12px; }} }}
</style>
</head>
<body>
  <div class="container">
    <div class="header">
      <div>
        <h1 class="title">{html.escape(report_title)}</h1>
        <div class="subtitle">Generated: {html.escape(generated_at)} | StockMind Multi-Agent Research Platform</div>
      </div>
      <div class="badge">{html.escape(rating)} ({composite_score:.1f}/100)</div>
    </div>

    <div class="legend">
      <span><span class="pill" style="background:#e0f2fe;color:#0369a1;">FACTUAL DATA</span> Verified quotes, filings &amp; news citations</span>
      <span><span class="pill" style="background:#ede9fe;color:#5b21b6;">CALCULATED METRICS</span> Deterministic ratios, indicators &amp; risk math</span>
      <span><span class="pill" style="background:#fef3c7;color:#b45309;">AI INTERPRETATION</span> Synthesized thesis, resolutions &amp; outlook</span>
    </div>

    <div class="kpi-grid">
      <div class="kpi"><div class="kpi-label">Current Price</div><div class="kpi-val">{price_str}</div></div>
      <div class="kpi"><div class="kpi-label">1-Week Target</div><div class="kpi-val">{target_str}</div></div>
      <div class="kpi"><div class="kpi-label">Conviction Score</div><div class="kpi-val">{conviction:.1f} / 100</div></div>
      <div class="kpi"><div class="kpi-label">Risk Tier</div><div class="kpi-val">{html.escape(risk_level)}</div></div>
    </div>

    <div class="exec">
      <strong>[AI-GENERATED INTERPRETATION] Executive Summary:</strong><br/>{html.escape(executive_summary)}
    </div>

    {sec_html}

    <section class="section">
      <h2>Agent Output Validation Audit ({validation_report.validation_score:.1f}/100)</h2>
      <table>
        <thead><tr><th>Agent</th><th>Status</th><th>Completeness</th><th>Metrics Validated</th><th>Warnings</th></tr></thead>
        <tbody>{val_rows}</tbody>
      </table>
    </section>

    <section class="section">
      <h2>Cross-Agent Conflicting Findings &amp; Resolutions ({validation_report.conflict_count})</h2>
      <table>
        <thead><tr><th>Severity</th><th>Conflict</th><th>Agents Involved</th><th>Finding</th><th>Resolution</th></tr></thead>
        <tbody>{conf_rows}</tbody>
      </table>
    </section>

    <section class="section">
      <h2>Source Links &amp; Timestamps ({len(source_links)})</h2>
      <table>
        <thead><tr><th>Pipeline Stage</th><th>Execution Timestamp (UTC)</th></tr></thead>
        <tbody>{ts_rows}</tbody>
      </table>
      <ul style="font-size:12.5px;padding-left:20px;margin-top:12px;">{source_items_html}</ul>
    </section>

    <section class="section">
      <h2>Data Limitations &amp; Uncertainty ({len(data_limitations)})</h2>
      <ul style="font-size:12.5px;padding-left:20px;color:#475569;">{limitation_items_html}</ul>
    </section>

    <div class="disclaimer">{html.escape(disclaimer)}</div>
  </div>
</body>
</html>"""


def generate_investment_report(
    symbol: str,
    fundamental: FundamentalAnalysisResponse,
    technical: TechnicalAnalysisResponse,
    news_sentiment: NewsSentimentResponse,
    risk: RiskAnalysisResponse,
    validation_report: AgentOutputValidationReport,
    composite_verdict: str,
    composite_score: float,
    risk_adjusted_conviction: float,
    weekly_prediction: Optional[WeeklyPredictionSummary] = None,
) -> ReportGenerationResponse:
    """
    Produces a structured, multi-format institutional equity research report separating
    Factual Data, Calculated Metrics, and AI-Generated Interpretations across all 9 report domains.
    """
    clean_symbol = symbol.strip().upper()
    now_iso = datetime.now(timezone.utc).isoformat()
    current_price = fundamental.current_price if fundamental.current_price is not None else technical.current_price
    overview = _fetch_company_overview(clean_symbol, fundamental.company_name or clean_symbol, current_price)
    company_name = overview["company_name"]
    report_title = f"Institutional Equity Research Report: {company_name} ({clean_symbol})"

    target_1w = weekly_prediction.predicted_price_1w if weekly_prediction else None
    change_1w = weekly_prediction.expected_change_pct if weekly_prediction else None

    r = fundamental.ratios
    ind = technical.indicators

    agent_timestamps = {
        "Fundamental Agent": fundamental.timestamp,
        "Technical Agent": technical.timestamp,
        "News & Sentiment Agent": news_sentiment.timestamp,
        "Risk Agent": risk.timestamp,
        "Validation Agent": validation_report.timestamp,
        "Report Generation Agent": now_iso,
    }

    # Key highlights & risks
    key_highlights = (
        list(fundamental.strengths[:3])
        + list(technical.bullish_signals[:2])
    )
    if news_sentiment.availability_status == "Available" and news_sentiment.overall_sentiment == "Positive":
        key_highlights.append(
            f"Positive market sentiment ({news_sentiment.overall_score:+.2f}) across {news_sentiment.positive_count} supportive articles."
        )
    if not key_highlights:
        key_highlights.append(f"Balanced quantitative profile with composite score {composite_score:.1f}/100.")

    key_risks = (
        list(fundamental.weaknesses[:2])
        + list(risk.market_risks[:2])
        + [f"[{cf.severity}] {cf.title}: {cf.description}" for cf in validation_report.conflicting_findings[:2]]
    )
    if not key_risks:
        key_risks.append("Standard equity market and sector cyclical risks apply.")

    # Executive Narrative (Gemini AI with deterministic structured fallback)
    exec_prompt = f"""
Author a crisp 4-sentence institutional equity research executive summary for {company_name} ({clean_symbol}).
Facts:
- Composite Rating: {composite_verdict} ({composite_score:.1f}/100), Conviction: {risk_adjusted_conviction:.1f}/100
- Current Price: {f'${current_price:.2f}' if current_price is not None else 'N/A'} | 1-Week Target: {f'${target_1w:.2f} ({change_1w:+.2f}%)' if target_1w else 'N/A'}
- Fundamental Health: {fundamental.financial_health_score:.1f}/100 | Revenue: {_fmt_currency_large(fundamental.revenue)} | Net Income: {_fmt_currency_large(fundamental.net_income)} | P/E: {r.pe_ratio} | ROE: {r.roe}%
- Technical Signal: {technical.overall_signal} ({technical.signal_score:+.0f}) | RSI(14): {ind.rsi_14}
- News Sentiment: {news_sentiment.overall_sentiment} ({news_sentiment.overall_score:+.2f}) across {len(news_sentiment.articles)} articles
- Risk Profile: {risk.risk_level} ({risk.volatility_annualized:.1f}% ann. volatility, Max Drawdown {risk.max_drawdown:.1f}%)
- Validation & Conflicts: {validation_report.summary}
Keep strictly grounded in these metrics.
"""
    ai_exec = generate_gemini_content(
        prompt=exec_prompt,
        system_instruction="You are a Senior Equity Research Analyst authoring an institutional research report.",
    )
    executive_summary = ai_exec or (
        f"{company_name} ({clean_symbol}) earns a '{composite_verdict}' rating with a composite score of {composite_score:.1f}/100 "
        f"and risk-adjusted conviction of {risk_adjusted_conviction:.1f}/100. "
        f"Fundamental health stands at {fundamental.financial_health_score:.1f}/100 (ROE: {f'{r.roe:.1f}%' if r.roe is not None else 'N/A'}, "
        f"Net Margin: {f'{r.net_profit_margin:.1f}%' if r.net_profit_margin is not None else 'N/A'}), paired with a '{technical.overall_signal}' "
        f"technical posture and {news_sentiment.overall_sentiment.lower()} media sentiment ({news_sentiment.overall_score:+.2f}). "
        f"Market risk is classified as {risk.risk_level} ({risk.volatility_annualized:.1f}% annualized volatility)"
        + (
            f", while our LangGraph 1-week forecast targets ${target_1w:.2f} ({change_1w:+.2f}%)."
            if target_1w is not None and change_1w is not None
            else "."
        )
    )

    # 1. Company Overview Section
    w52_str = (
        f"${overview['fifty_two_week_low']:.2f} - ${overview['fifty_two_week_high']:.2f}"
        if overview.get("fifty_two_week_low") is not None and overview.get("fifty_two_week_high") is not None
        else "N/A"
    )
    overview_factual = [
        f"Issuer: {company_name} (Ticker: {clean_symbol}) | Exchange: {overview['exchange']} | Currency: {overview['currency']}",
        f"Sector & Industry: {overview['sector']} / {overview['industry']} | Headquarters: {overview['country']}",
        f"Observed Price: {f'${current_price:.2f}' if current_price is not None else 'N/A'} | Market Cap: {overview['market_cap_formatted']} | 52-Week Range: {w52_str}",
        f"Report Timestamp (UTC): {now_iso}",
    ]
    if overview.get("business_summary"):
        overview_factual.append(f"Business Description: {overview['business_summary']}")
    overview_calc = [
        f"Composite Multi-Agent Score: {composite_score:.1f}/100 | Risk-Adjusted Conviction: {risk_adjusted_conviction:.1f}/100",
        f"Assigned Composite Rating: {composite_verdict} | Volatility Risk Tier: {risk.risk_level}",
    ]
    overview_ai = [
        f"Institutional Positioning Thesis: {executive_summary}",
    ]
    overview_section = InvestmentReportSection(
        section_key="company_overview",
        title="1. Company Overview",
        content=_format_epistemic_content(overview_factual, overview_calc, overview_ai),
        factual_data=overview_factual,
        calculated_metrics=overview_calc,
        ai_interpretations=overview_ai,
        availability_status="Available",
    )

    # 2. Fundamental Analysis Section
    if fundamental.availability_status == "Unavailable":
        fund_factual = [f"Retrieval Status: Unavailable ({fundamental.unavailable_reason or 'Financial statements could not be retrieved.'})"]
        fund_calc = ["Calculated Financial Ratios: Not computed (missing verified income/balance sheet inputs)."]
        fund_ai = ["Interpretation withheld: No synthetic financial ratios or health assessments were fabricated."]
    else:
        fund_factual = [
            f"Reported Revenue: {_fmt_currency_large(fundamental.revenue)} | Net Income: {_fmt_currency_large(fundamental.net_income)} | Total Debt: {_fmt_currency_large(fundamental.total_debt)}",
            f"Observed Share Price: {f'${fundamental.current_price:.2f}' if fundamental.current_price is not None else 'N/A'} | EPS: {f'${r.eps:.2f}' if r.eps is not None else 'N/A'}",
            f"Source Timestamp (UTC): {fundamental.timestamp}",
        ]
        fund_calc = [
            f"Valuation & Leverage: P/E = {f'{r.pe_ratio:.2f}x' if r.pe_ratio is not None else 'N/A'}, Debt-to-Equity = {f'{r.debt_to_equity:.2f}x' if r.debt_to_equity is not None else 'N/A'}, Current Ratio = {f'{r.current_ratio:.2f}x' if r.current_ratio is not None else 'N/A'}",
            f"Profitability & Efficiency: ROE = {f'{r.roe:.1f}%' if r.roe is not None else 'N/A'}, Net Profit Margin = {f'{r.net_profit_margin:.1f}%' if r.net_profit_margin is not None else 'N/A'}, ROA = {f'{r.roa:.1f}%' if r.roa is not None else 'N/A'}",
            f"Financial Health Score: {fundamental.financial_health_score:.1f}/100",
        ]
        fund_ai = [
            f"Health Assessment: {fundamental.financial_health_summary}",
            f"Identified Strengths: {'; '.join(fundamental.strengths) if fundamental.strengths else 'None flagged.'}",
            f"Identified Weaknesses: {'; '.join(fundamental.weaknesses) if fundamental.weaknesses else 'None flagged.'}",
        ]
    fund_section = InvestmentReportSection(
        section_key="fundamental",
        title="2. Fundamental Analysis",
        content=_format_epistemic_content(fund_factual, fund_calc, fund_ai),
        factual_data=fund_factual,
        calculated_metrics=fund_calc,
        ai_interpretations=fund_ai,
        availability_status=fundamental.availability_status,
    )

    # 3. Technical Analysis Section
    if technical.availability_status == "Unavailable":
        tech_factual = [f"Retrieval Status: Unavailable ({technical.unavailable_reason or 'Historical price data could not be retrieved.'})"]
        tech_calc = ["Technical Indicators: Not computed (missing historical OHLCV bars)."]
        tech_ai = ["Interpretation withheld: No synthetic trend signals or price targets were fabricated."]
    else:
        tech_factual = [
            f"Observed Latest Close: ${technical.current_price:.2f} (1-Year Daily OHLCV Lookback)",
            f"Source Timestamp (UTC): {technical.timestamp}",
        ]
        tech_calc = [
            f"Moving Averages: SMA20 = {f'${ind.sma_20:.2f}' if ind.sma_20 else 'N/A'}, SMA50 = {f'${ind.sma_50:.2f}' if ind.sma_50 else 'N/A'}, SMA200 = {f'${ind.sma_200:.2f}' if ind.sma_200 else 'N/A'}",
            f"Exponential Moving Averages: EMA12 = {f'${ind.ema_12:.2f}' if ind.ema_12 else 'N/A'}, EMA26 = {f'${ind.ema_26:.2f}' if ind.ema_26 else 'N/A'}, EMA50 = {f'${ind.ema_50:.2f}' if ind.ema_50 else 'N/A'}",
            f"Momentum Oscillators: RSI(14) = {f'{ind.rsi_14:.1f}' if ind.rsi_14 else 'N/A'}, MACD = {f'{ind.macd:.3f}' if ind.macd is not None else 'N/A'} (Signal = {f'{ind.macd_signal:.3f}' if ind.macd_signal is not None else 'N/A'}), Technical Score = {technical.signal_score:+.0f}/100",
        ]
        tech_ai = [
            f"Trend Posture ({technical.overall_signal}): {technical.summary}",
            f"Bullish Signals ({len(technical.bullish_signals)}): {'; '.join(technical.bullish_signals) if technical.bullish_signals else 'None.'}",
            f"Bearish Signals ({len(technical.bearish_signals)}): {'; '.join(technical.bearish_signals) if technical.bearish_signals else 'None.'}",
        ]
    tech_section = InvestmentReportSection(
        section_key="technical",
        title="3. Technical Analysis",
        content=_format_epistemic_content(tech_factual, tech_calc, tech_ai),
        factual_data=tech_factual,
        calculated_metrics=tech_calc,
        ai_interpretations=tech_ai,
        availability_status=technical.availability_status,
    )

    # 4. News & Sentiment Summary Section
    if news_sentiment.availability_status == "Unavailable":
        news_factual = [f"Retrieval Status: Unavailable ({news_sentiment.unavailable_reason or 'Relevant financial news could not be retrieved after retries.'})"]
        news_calc = ["Sentiment Polarity Metrics: Not computed (0 verified news articles available)."]
        news_ai = ["Interpretation withheld: No synthetic news headlines or sentiment scores were fabricated."]
    else:
        news_factual = [
            f"Verified Articles Retrieved: {len(news_sentiment.articles)} (Source Timestamp UTC: {news_sentiment.timestamp})",
        ] + [
            f"[{a.source} | {a.published_at}] {a.headline} ({a.url})"
            for a in news_sentiment.articles[:3]
        ]
        news_calc = [
            f"Sentiment Distribution: {news_sentiment.positive_count} Positive / {news_sentiment.negative_count} Negative / {news_sentiment.neutral_count} Neutral",
            f"Aggregate Sentiment Score: {news_sentiment.overall_score:+.2f} (Scale: -1.00 Bearish to +1.00 Bullish) -> Label: {news_sentiment.overall_sentiment}",
        ]
        news_ai = [
            f"AI Sentiment Synthesis: {news_sentiment.executive_summary}",
        ]
    news_section = InvestmentReportSection(
        section_key="news_sentiment",
        title="4. News & Sentiment Summary",
        content=_format_epistemic_content(news_factual, news_calc, news_ai),
        factual_data=news_factual,
        calculated_metrics=news_calc,
        ai_interpretations=news_ai,
        availability_status=news_sentiment.availability_status,
    )

    # 5. Risk Assessment Section
    if risk.availability_status == "Unavailable":
        risk_factual = [f"Retrieval Status: Unavailable ({risk.unavailable_reason or 'Volatility and benchmark return data could not be retrieved.'})"]
        risk_calc = ["Quantitative Risk Metrics: Not computed (missing return series)."]
        risk_ai = ["Interpretation withheld: No synthetic volatility or drawdown figures were fabricated."]
    else:
        risk_factual = [
            f"Benchmark Reference: S&P 500 ETF Trust (SPY) 1-Year Daily Return Series",
            f"Source Timestamp (UTC): {risk.timestamp}",
        ]
        risk_calc = [
            f"Volatility Metrics: Annualized Volatility = {risk.volatility_annualized:.2f}%, Daily Std Dev = {risk.standard_deviation_daily:.2f}%, Annualized Std Dev = {risk.standard_deviation_annualized:.2f}%",
            f"Market Sensitivity & Tail Loss: Beta (vs SPY) = {f'{risk.beta:.2f}x' if risk.beta is not None else 'N/A'}, 1-Year Max Drawdown = {risk.max_drawdown:.2f}%",
            f"Composite Risk Score: {risk.risk_score:.0f}/100 ({risk.risk_level} Risk)",
        ]
        risk_ai = [
            f"Risk Narrative: {risk.summary}",
            f"Primary Risk Drivers: {'; '.join(risk.market_risks) if risk.market_risks else 'Baseline equity volatility.'}",
        ]
    risk_section = InvestmentReportSection(
        section_key="risk",
        title="5. Risk Assessment",
        content=_format_epistemic_content(risk_factual, risk_calc, risk_ai),
        factual_data=risk_factual,
        calculated_metrics=risk_calc,
        ai_interpretations=risk_ai,
        availability_status=risk.availability_status,
    )

    # 6. Conflicting Findings & Output Validation Section
    val_factual = [
        f"Validation Audit Timestamp (UTC): {validation_report.timestamp}",
        f"Agents Audited: {len(validation_report.checks)} ({', '.join(c.agent_name for c in validation_report.checks)})",
    ]
    val_calc = [
        f"Validation Completeness Score: {validation_report.validation_score:.1f}/100 (Overall Valid: {validation_report.overall_valid})",
        f"Detected Cross-Agent Conflicts: {validation_report.conflict_count}",
    ] + [
        f"{c.agent_name}: {'VALID' if c.is_valid else 'WARNING'} | Completeness {c.completeness_score:.1f}% | {c.validated_metrics_count} metrics checked"
        for c in validation_report.checks
    ]
    val_ai = (
        [
            f"[{cf.severity}] {cf.title} ({', '.join(cf.agents_involved)}): {cf.description} -> Resolution: {cf.resolution}"
            for cf in validation_report.conflicting_findings
        ]
        if validation_report.conflicting_findings
        else ["No material contradictions detected across available specialist agents; consensus maintained."]
    )
    validation_section = InvestmentReportSection(
        section_key="conflicting_findings",
        title="6. Conflicting Findings & Output Validation",
        content=_format_epistemic_content(val_factual, val_calc, val_ai),
        factual_data=val_factual,
        calculated_metrics=val_calc,
        ai_interpretations=val_ai,
        availability_status="Available",
    )

    # 7. 1-Week Forecast & Portfolio Thesis
    if weekly_prediction:
        forecast_factual = [
            f"Anchor Closing Price: ${weekly_prediction.current_price:.2f} (Forecast Generated UTC: {now_iso})",
        ]
        forecast_calc = [
            f"5-Trading-Day Point Target: ${weekly_prediction.predicted_price_1w:.2f} ({weekly_prediction.expected_change_pct:+.2f}%)",
            f"80% Confidence Band: ${weekly_prediction.expected_range_low:.2f} - ${weekly_prediction.expected_range_high:.2f} | Model Confidence: {weekly_prediction.confidence_pct:.1f}%",
        ]
        forecast_ai = [
            f"Directional Bias ({weekly_prediction.direction}): {weekly_prediction.methodology}",
        ]
    else:
        forecast_factual = ["Historical bar anchor unavailable."]
        forecast_calc = ["1-Week point target & confidence bounds could not be computed."]
        forecast_ai = ["Forecast guidance withheld due to insufficient market history."]

    forecast_section = InvestmentReportSection(
        section_key="forecast",
        title="7. 1-Week Forecast & Strategic Thesis",
        content=_format_epistemic_content(forecast_factual, forecast_calc, forecast_ai),
        factual_data=forecast_factual,
        calculated_metrics=forecast_calc,
        ai_interpretations=forecast_ai,
        availability_status="Available" if weekly_prediction else "Unavailable",
    )

    # 8. Supporting Source Links & Timestamps
    source_links: List[ReportSourceLink] = [
        ReportSourceLink(
            title=f"{company_name} ({clean_symbol}) Quote & Company Overview",
            source="Yahoo Finance",
            url=f"https://finance.yahoo.com/quote/{clean_symbol}",
            published_at=now_iso[:10],
            retrieved_at=fundamental.timestamp,
            category="Financial Data",
        ),
        ReportSourceLink(
            title=f"{company_name} ({clean_symbol}) Income Statement & Balance Sheet",
            source="Yahoo Finance Financials",
            url=f"https://finance.yahoo.com/quote/{clean_symbol}/financials",
            published_at=now_iso[:10],
            retrieved_at=fundamental.timestamp,
            category="Financial Data",
        ),
        ReportSourceLink(
            title="S&P 500 ETF Trust (SPY) Beta & Volatility Benchmark",
            source="Yahoo Finance",
            url="https://finance.yahoo.com/quote/SPY",
            published_at=now_iso[:10],
            retrieved_at=risk.timestamp,
            category="Market Benchmark",
        ),
    ]
    for art in news_sentiment.articles[:10]:
        if art.url:
            source_links.append(
                ReportSourceLink(
                    title=art.headline,
                    source=art.source,
                    url=art.url,
                    published_at=art.published_at,
                    retrieved_at=news_sentiment.timestamp,
                    category="Market News",
                )
            )

    source_lines_txt = "\n".join(
        f"- [{sl.category}] {sl.title} ({sl.source}{f', Published: {sl.published_at}' if sl.published_at else ''}"
        f"{f', Retrieved: {sl.retrieved_at}' if sl.retrieved_at else ''}): {sl.url}"
        for sl in source_links
    )

    # 9. Explicit Data Limitations & Uncertainty
    settings = get_settings()
    has_gemini = bool((settings.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY") or "").strip())
    has_finnhub = bool((settings.FINNHUB_API_KEY or os.getenv("FINNHUB_API_KEY") or "").strip())

    data_limitations: List[str] = [
        "Historical Window Scope: Technical indicators (SMA 20/50/200, EMA 12/26/50, RSI 14, MACD) and risk metrics (volatility, beta, max drawdown) use a 1-year daily OHLCV window and omit intraday tick microstructure.",
        "1-Week Forecast Uncertainty: The 5-trading-day price trajectory and 80% confidence band combine ML regression and empirical daily volatility; macroeconomic shocks, Fed decisions, or unscheduled corporate events may exceed projected bounds.",
        "Filing Lag & Restatements: Fundamental balance sheet and income statement items depend on latest periodic Yahoo Finance / SEC reporting and may lag mid-quarter guidance or subsequent restatements.",
    ]
    if not has_finnhub:
        data_limitations.append(
            "News Source Mode: FINNHUB_API_KEY is not configured; news headlines and URLs were retrieved via the live Yahoo Finance market feed fallback."
        )
    if not has_gemini:
        data_limitations.append(
            "Narrative Synthesis Mode: GEMINI_API_KEY is not configured; AI interpretation summaries and sentiment scoring used deterministic financial rules and domain lexicons."
        )
    for chk in validation_report.checks:
        for warn in chk.warnings:
            data_limitations.append(f"{chk.agent_name}: {warn}")

    limitation_lines_txt = "\n".join(f"- {lim}" for lim in data_limitations)

    sections = [
        overview_section,
        fund_section,
        tech_section,
        news_section,
        risk_section,
        validation_section,
        forecast_section,
        InvestmentReportSection(
            section_key="sources",
            title="8. Source Links & Data References",
            content=source_lines_txt,
            factual_data=[
                f"[{sl.category}] {sl.title} ({sl.source}) — {sl.url} | Published: {sl.published_at or 'N/A'} | Retrieved: {sl.retrieved_at or now_iso}"
                for sl in source_links
            ],
        ),
        InvestmentReportSection(
            section_key="limitations",
            title="9. Data Limitations & Methodology Caveats",
            content=limitation_lines_txt,
            factual_data=list(data_limitations),
        ),
    ]

    # Full Markdown Document with clear epistemic sub-headers
    md_sections_list = []
    for s in sections:
        if s.section_key == "sources":
            md_links = "\n".join(
                f"- **[{sl.category}]** [{sl.title}]({sl.url}) — *{sl.source}*"
                f"{f' (Published: {sl.published_at})' if sl.published_at else ''}"
                f"{f' (Retrieved: {sl.retrieved_at})' if sl.retrieved_at else ''}"
                for sl in source_links
            )
            md_sections_list.append(f"## {s.title}\n{md_links}")
        elif s.factual_data or s.calculated_metrics or s.ai_interpretations:
            parts = [f"## {s.title}"]
            if s.factual_data:
                parts.append("### Factual Data\n" + "\n".join(f"- {x}" for x in s.factual_data))
            if s.calculated_metrics:
                parts.append("### Calculated Metrics\n" + "\n".join(f"- {x}" for x in s.calculated_metrics))
            if s.ai_interpretations:
                parts.append("### AI-Generated Interpretation\n" + "\n".join(f"- {x}" for x in s.ai_interpretations))
            md_sections_list.append("\n\n".join(parts))
        else:
            md_sections_list.append(f"## {s.title}\n{s.content}")

    md_sections = "\n\n".join(md_sections_list)
    highlights_md = "\n".join(f"- {h}" for h in key_highlights)
    risks_md = "\n".join(f"- {rk}" for rk in key_risks)
    ts_md = "\n".join(f"| {k} | `{v}` |" for k, v in agent_timestamps.items())

    disclaimer = (
        "Disclaimer: This report is generated autonomously for informational and educational research purposes "
        "using historical and live market data. It does not constitute personalized financial or investment advice."
    )

    markdown_report = f"""# {report_title}
**Generated (UTC):** {now_iso}  
**Rating:** {composite_verdict} ({composite_score:.1f}/100) | **Risk-Adjusted Conviction:** {risk_adjusted_conviction:.1f}/100 | **Risk Level:** {risk.risk_level}  
**Current Price:** {f'${current_price:.2f}' if current_price is not None else 'N/A'} | **1-Week Target:** {f'${target_1w:.2f} ({change_1w:+.2f}%)' if target_1w is not None and change_1w is not None else 'N/A'}

> **Epistemic Evidence Standard:** Every section below strictly separates verified **Factual Data**, deterministic **Calculated Metrics**, and **AI-Generated Interpretation**.

---

## Executive Summary (AI-Generated Interpretation)
{executive_summary}

### Key Highlights
{highlights_md}

### Key Risks & Watchpoints
{risks_md}

### Agent Execution Timestamps
| Pipeline Stage | Timestamp (UTC) |
|---|---|
{ts_md}

---

{md_sections}

---

*{disclaimer}*
"""

    html_report = _build_html_report(
        symbol=clean_symbol,
        company_name=company_name,
        report_title=report_title,
        generated_at=now_iso,
        rating=composite_verdict,
        composite_score=composite_score,
        conviction=risk_adjusted_conviction,
        risk_level=risk.risk_level,
        current_price=current_price,
        target_price_1w=target_1w,
        expected_change_1w_pct=change_1w,
        agent_timestamps=agent_timestamps,
        executive_summary=executive_summary,
        sections=sections,
        validation_report=validation_report,
        source_links=source_links,
        data_limitations=data_limitations,
        disclaimer=disclaimer,
    )

    return ReportGenerationResponse(
        symbol=clean_symbol,
        company_name=company_name,
        report_title=report_title,
        generated_at=now_iso,
        rating=composite_verdict,
        composite_score=composite_score,
        risk_adjusted_conviction=risk_adjusted_conviction,
        risk_level=risk.risk_level,
        current_price=current_price,
        target_price_1w=target_1w,
        expected_change_1w_pct=change_1w,
        company_overview=overview,
        agent_timestamps=agent_timestamps,
        executive_summary=executive_summary,
        sections=sections,
        key_highlights=key_highlights,
        key_risks=key_risks,
        source_links=source_links,
        data_limitations=data_limitations,
        validation_report=validation_report,
        markdown_report=markdown_report,
        html_report=html_report,
        disclaimer=disclaimer,
    )


def run_report_generation_pipeline(symbol: str) -> ReportGenerationResponse:
    """
    Standalone entry point for Report Generation Agent:
    Runs the LangGraph Supervisor StateGraph (which validates all agent outputs,
    detects conflicts, computes 1-week forecast, and synthesizes the full report).
    """
    from app.services.agents.supervisor_agent import run_langgraph_supervisor

    supervisor_res = run_langgraph_supervisor(symbol)
    if supervisor_res.generated_report is not None:
        return supervisor_res.generated_report

    # Fallback direct assembly if generated_report was not attached
    assert supervisor_res.validation_report is not None
    return generate_investment_report(
        symbol=supervisor_res.symbol,
        fundamental=supervisor_res.fundamental,
        technical=supervisor_res.technical,
        news_sentiment=supervisor_res.news_sentiment,
        risk=supervisor_res.risk,
        validation_report=supervisor_res.validation_report,
        composite_verdict=supervisor_res.composite_verdict,
        composite_score=supervisor_res.composite_score,
        risk_adjusted_conviction=supervisor_res.risk_adjusted_conviction,
        weekly_prediction=supervisor_res.weekly_prediction,
    )
