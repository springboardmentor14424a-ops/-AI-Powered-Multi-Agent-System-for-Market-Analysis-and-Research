from datetime import datetime, timezone
from typing import Dict, Any, List
from fpdf import FPDF

from supervisor_agent import run_supervisor_research


def _safe_pdf_text(text: Any) -> str:
    """Sanitize Unicode characters for standard Helvetica PDF fonts."""
    if text is None:
        return "N/A"
    s = str(text)
    replacements = {
        "₹": "INR ",
        "—": "-",
        "–": "-",
        "•": "*",
        "→": "->",
        "“": '"',
        "”": '"',
        "‘": "'",
        "’": "'",
        "±": "+/-",
    }
    for k, v in replacements.items():
        s = s.replace(k, v)
    return s.encode("latin-1", "replace").decode("latin-1")


def _fmt_price(val: Any, currency: str = "INR") -> str:
    if val is None:
        return "N/A"
    prefix = "INR " if currency == "INR" else "$"
    try:
        return f"{prefix}{float(val):,.2f}"
    except Exception:
        return str(val)


def build_structured_report(
    symbol: str,
    market: str = "NSE",
    horizon: str = "1w",
    user_query: str = "",
) -> Dict[str, Any]:
    """Run Supervisor orchestration and organize findings into Factual, Calculated, and AI-Interpreted blocks."""
    sup = run_supervisor_research(
        symbol=symbol,
        market=market,
        user_query=user_query or f"Full comprehensive research report for {symbol}",
        horizon=horizon,
        max_retries=2,
    )

    sections = sup.get("sections", {})
    fund = sections.get("fundamental") or {}
    tech = sections.get("technical") or {}
    forecast = sections.get("forecast") or {}
    news = sections.get("news") or {}
    risk = sections.get("risk") or {}

    currency = sup.get("currency", "INR")
    generated_at = sup.get("generated_at") or datetime.now(timezone.utc).isoformat()

    # Collect supporting source links & timestamps
    sources: List[Dict[str, str]] = [
        {
            "source": "Yahoo Finance Market & Financial Data",
            "title": f"{sup.get('company_name')} ({sup.get('resolved_symbol')}) Quote & Financials",
            "url": f"https://finance.yahoo.com/quote/{sup.get('resolved_symbol')}",
            "timestamp": generated_at,
        }
    ]
    for article in (news.get("articles") or [])[:6]:
        if article.get("url"):
            sources.append({
                "source": article.get("source") or "Financial News",
                "title": article.get("title") or "News Article",
                "url": article.get("url"),
                "timestamp": article.get("published_at") or generated_at,
            })

    # Collect limitations & uncertainty
    limitations: List[str] = list(risk.get("limitations") or [])
    for gap in risk.get("missing_or_outdated_data") or []:
        limitations.append(f"Data Gap: {gap}")
    if sup.get("unavailable_agents"):
        limitations.append(
            f"Unavailable Agent Modules (not fabricated): {', '.join(sup['unavailable_agents'])}."
        )
    if not limitations:
        limitations.append(
            "Market data and financial ratios may experience reporting delays. This report is for informational research only and not financial advice."
        )

    f_data = fund.get("data") or {}
    t_data = tech.get("data") or {}
    fc_sum = forecast.get("forecast_summary") or {}
    fc_meta = forecast.get("metadata") or {}
    vol_dd = risk.get("volatility_and_drawdown") or {}

    structured = {
        "metadata": {
            "report_title": f"Multi-Agent Equity Research Report: {sup.get('company_name')} ({sup.get('resolved_symbol')})",
            "symbol": sup.get("symbol"),
            "resolved_symbol": sup.get("resolved_symbol"),
            "company_name": sup.get("company_name"),
            "market": sup.get("market"),
            "sector": sup.get("sector"),
            "currency": currency,
            "horizon": sup.get("horizon"),
            "generated_at": generated_at,
            "overall_stance": sup.get("overall_stance"),
        },
        "company_overview": {
            "factual_data": {
                "company_name": sup.get("company_name"),
                "ticker": sup.get("resolved_symbol"),
                "exchange": sup.get("market"),
                "sector": sup.get("sector"),
                "current_price": _fmt_price(fc_sum.get("current_price") or risk.get("current_price"), currency),
                "latest_price_date": fc_meta.get("latest_date") or risk.get("latest_price_date") or "N/A",
            },
            "ai_interpretation": sup.get("executive_summary"),
        },
        "fundamental_analysis": {
            "status": sup.get("task_status", {}).get("fundamental", "unavailable"),
            "factual_data": {
                "pe_ratio": f_data.get("pe_ratio"),
                "roe_pct": f_data.get("roe_pct"),
                "profit_margin_pct": f_data.get("profit_margin_pct"),
            },
            "ai_interpretation": (
                f"Fundamental signal is classified as '{fund.get('signal', 'Unavailable')}' "
                f"based on valuation (P/E), capital efficiency (ROE), and net profitability margins."
            ),
        },
        "technical_analysis": {
            "status": sup.get("task_status", {}).get("technical", "unavailable"),
            "calculated_metrics": {
                "latest_close": _fmt_price(t_data.get("latest_close"), currency),
                "sma_20": _fmt_price(t_data.get("sma_20"), currency),
                "sma_50": _fmt_price(t_data.get("sma_50"), currency),
                "rsi_14": t_data.get("rsi_14"),
                "forecast_target_price": _fmt_price(fc_sum.get("predicted_price"), currency),
                "expected_growth_pct": fc_sum.get("expected_growth_pct"),
            },
            "ai_interpretation": (
                f"Technical trend is '{tech.get('signal', 'Unavailable')}'. "
                + (
                    f"The {fc_meta.get('horizon_label', sup.get('horizon'))} forecast projects "
                    f"{fc_sum.get('expected_growth_pct')}% to {_fmt_price(fc_sum.get('predicted_price'), currency)}."
                    if fc_sum
                    else "Price forecast data is unavailable."
                )
            ),
        },
        "news_and_sentiment": {
            "status": sup.get("task_status", {}).get("news", "unavailable"),
            "calculated_metrics": {
                "overall_sentiment": news.get("overall_sentiment", "Unavailable"),
                "sentiment_score": news.get("sentiment_score"),
                "total_articles": news.get("total_articles", 0),
                "sentiment_counts": news.get("sentiment_counts") or {},
                "uncertain_reports_count": news.get("uncertain_reports_count", 0),
            },
            "ai_interpretation": (
                news.get("conflicting_reports", {}).get("note")
                or f"Recent news coverage is {news.get('overall_sentiment', 'Unavailable')}."
            ),
        },
        "risk_assessment": {
            "status": sup.get("task_status", {}).get("risk", "unavailable"),
            "calculated_metrics": {
                "overall_risk_level": risk.get("overall_risk_level", "Unavailable"),
                "risk_score": risk.get("risk_score"),
                "reliability_score": risk.get("reliability_score"),
                "annualized_volatility_pct": vol_dd.get("annualized_volatility_pct"),
                "max_drawdown_pct": vol_dd.get("max_drawdown_pct"),
                "peak_to_trough_window": (
                    f"{vol_dd.get('peak_date')} to {vol_dd.get('trough_date')}"
                    if vol_dd.get("peak_date")
                    else "N/A"
                ),
            },
            "financial_risks": risk.get("financial_risks") or [],
            "sector_risk": risk.get("sector_risk") or "N/A",
            "alternative_scenarios": risk.get("alternative_scenarios") or [],
        },
        "conflicting_findings": sup.get("conflicts") or [],
        "supporting_sources": sources,
        "limitations_and_uncertainty": limitations,
    }
    return structured


def render_markdown_report(report: Dict[str, Any]) -> str:
    """Convert the structured report dictionary into a clean Markdown document."""
    meta = report["metadata"]
    ov = report["company_overview"]
    fund = report["fundamental_analysis"]
    tech = report["technical_analysis"]
    news = report["news_and_sentiment"]
    risk = report["risk_assessment"]

    lines: List[str] = [
        f"# {meta['report_title']}",
        f"**Generated At (UTC):** {meta['generated_at']}  ",
        f"**Overall Stance [AI-Generated Interpretation]:** {meta['overall_stance']}",
        "",
        "---",
        "",
        "## 1. Company Overview",
        "### Factual Data",
        f"- **Company:** {ov['factual_data']['company_name']} ({ov['factual_data']['ticker']})",
        f"- **Exchange / Sector:** {ov['factual_data']['exchange']} | {ov['factual_data']['sector']}",
        f"- **Current Price:** {ov['factual_data']['current_price']} (as of {ov['factual_data']['latest_price_date']})",
        "",
        "### AI-Generated Interpretation",
        ov["ai_interpretation"] or "N/A",
        "",
        "## 2. Fundamental Analysis",
        f"**Module Status:** `{fund['status']}`",
        "### Factual Data",
        f"- **Trailing P/E Ratio:** {fund['factual_data']['pe_ratio']}",
        f"- **Return on Equity (ROE):** {fund['factual_data']['roe_pct']}%",
        f"- **Net Profit Margin:** {fund['factual_data']['profit_margin_pct']}%",
        "### AI-Generated Interpretation",
        fund["ai_interpretation"],
        "",
        "## 3. Technical Analysis & Price Forecast",
        f"**Module Status:** `{tech['status']}`",
        "### Calculated Metrics",
        f"- **Latest Close:** {tech['calculated_metrics']['latest_close']}",
        f"- **SMA-20 / SMA-50:** {tech['calculated_metrics']['sma_20']} / {tech['calculated_metrics']['sma_50']}",
        f"- **RSI (14):** {tech['calculated_metrics']['rsi_14']}",
        f"- **Forecast Target ({meta['horizon']}):** {tech['calculated_metrics']['forecast_target_price']} ({tech['calculated_metrics']['expected_growth_pct']}%)",
        "### AI-Generated Interpretation",
        tech["ai_interpretation"],
        "",
        "## 4. News & Sentiment Summary",
        f"**Module Status:** `{news['status']}`",
        "### Calculated Metrics",
        f"- **Overall Sentiment:** {news['calculated_metrics']['overall_sentiment']} (Score: {news['calculated_metrics']['sentiment_score']})",
        f"- **Articles Analyzed:** {news['calculated_metrics']['total_articles']} (Uncertain: {news['calculated_metrics']['uncertain_reports_count']})",
        "### AI-Generated Interpretation",
        news["ai_interpretation"],
        "",
        "## 5. Risk Assessment",
        f"**Module Status:** `{risk['status']}`",
        "### Calculated Metrics",
        f"- **Overall Risk Rating:** {risk['calculated_metrics']['overall_risk_level']} ({risk['calculated_metrics']['risk_score']}/100)",
        f"- **Data Reliability Score:** {risk['calculated_metrics']['reliability_score']}/100",
        f"- **Annualized Volatility:** {risk['calculated_metrics']['annualized_volatility_pct']}%",
        f"- **Max Drawdown (1Y):** {risk['calculated_metrics']['max_drawdown_pct']}% ({risk['calculated_metrics']['peak_to_trough_window']})",
        f"- **Sector Risk:** {risk['sector_risk']}",
    ]

    if risk["financial_risks"]:
        lines.append("### Identified Financial Risks")
        for r in risk["financial_risks"]:
            lines.append(f"- {r}")

    if risk["alternative_scenarios"]:
        lines.append("### Alternative 1-Month Scenarios [Calculated Metrics]")
        for sc in risk["alternative_scenarios"]:
            lines.append(
                f"- **{sc['scenario']}:** {_fmt_price(sc['target_price'], meta['currency'])} "
                f"({sc['expected_move_pct']}%) — {sc['trigger']}"
            )

    lines.append("")
    lines.append("## 6. Conflicting Findings")
    if report["conflicting_findings"]:
        for c in report["conflicting_findings"]:
            lines.append(f"- **[{c['severity']}] {c['pair']}:** {c['detail']}")
    else:
        lines.append("- No major cross-agent conflicts detected.")

    lines.append("")
    lines.append("## 7. Supporting Sources & Timestamps")
    for s in report["supporting_sources"]:
        lines.append(f"- [{s['title']}]({s['url']}) — *{s['source']}* ({s['timestamp']})")

    lines.append("")
    lines.append("## 8. Data Limitations & Uncertainty")
    for lim in report["limitations_and_uncertainty"]:
        lines.append(f"- {lim}")

    return "\n".join(lines)


def render_pdf_report(report: Dict[str, Any]) -> bytes:
    """Render the structured report into an in-memory PDF document using fpdf2."""
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    meta = report["metadata"]
    ov = report["company_overview"]
    fund = report["fundamental_analysis"]
    tech = report["technical_analysis"]
    news = report["news_and_sentiment"]
    risk = report["risk_assessment"]

    def add_section_header(title: str):
        pdf.ln(3)
        pdf.set_x(pdf.l_margin)
        pdf.set_font("Helvetica", "B", 12)
        pdf.set_text_color(30, 41, 59)
        pdf.cell(pdf.epw, 8, _safe_pdf_text(title), new_x="LMARGIN", new_y="NEXT")
        pdf.set_draw_color(203, 213, 225)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
        pdf.ln(2)
        pdf.set_text_color(15, 23, 42)

    def add_body(label: str, text: str):
        pdf.set_x(pdf.l_margin)
        pdf.set_font("Helvetica", "B", 9.5)
        pdf.cell(pdf.epw, 5.5, _safe_pdf_text(label), new_x="LMARGIN", new_y="NEXT")
        pdf.set_x(pdf.l_margin)
        pdf.set_font("Helvetica", "", 9.5)
        pdf.multi_cell(pdf.epw, 5, _safe_pdf_text(text), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1)

    # Title Banner
    pdf.set_x(pdf.l_margin)
    pdf.set_font("Helvetica", "B", 15)
    pdf.set_text_color(15, 23, 42)
    pdf.multi_cell(pdf.epw, 8, _safe_pdf_text(meta["report_title"]), new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(pdf.l_margin)
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(100, 116, 139)
    pdf.cell(
        pdf.epw,
        5,
        _safe_pdf_text(f"Generated (UTC): {meta['generated_at']}  |  Stance: {meta['overall_stance']}"),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.ln(2)

    # 1. Company Overview
    add_section_header("1. Company Overview")
    add_body(
        "[Factual Data]",
        f"{ov['factual_data']['company_name']} ({ov['factual_data']['ticker']}) | "
        f"Exchange: {ov['factual_data']['exchange']} | Sector: {ov['factual_data']['sector']} | "
        f"Current Price: {ov['factual_data']['current_price']} (Date: {ov['factual_data']['latest_price_date']})",
    )
    add_body("[AI-Generated Interpretation]", ov["ai_interpretation"])

    # 2. Fundamental Analysis
    add_section_header(f"2. Fundamental Analysis (Status: {fund['status']})")
    add_body(
        "[Factual Data]",
        f"Trailing P/E: {fund['factual_data']['pe_ratio']} | "
        f"ROE: {fund['factual_data']['roe_pct']}% | "
        f"Net Profit Margin: {fund['factual_data']['profit_margin_pct']}%",
    )
    add_body("[AI-Generated Interpretation]", fund["ai_interpretation"])

    # 3. Technical Analysis & Forecast
    add_section_header(f"3. Technical Analysis & Forecast (Status: {tech['status']})")
    add_body(
        "[Calculated Metrics]",
        f"Latest Close: {tech['calculated_metrics']['latest_close']} | "
        f"SMA-20: {tech['calculated_metrics']['sma_20']} | SMA-50: {tech['calculated_metrics']['sma_50']} | "
        f"RSI-14: {tech['calculated_metrics']['rsi_14']} | "
        f"Forecast Target ({meta['horizon']}): {tech['calculated_metrics']['forecast_target_price']} "
        f"({tech['calculated_metrics']['expected_growth_pct']}%)",
    )
    add_body("[AI-Generated Interpretation]", tech["ai_interpretation"])

    # 4. News & Sentiment
    add_section_header(f"4. News & Sentiment Summary (Status: {news['status']})")
    add_body(
        "[Calculated Metrics]",
        f"Overall Sentiment: {news['calculated_metrics']['overall_sentiment']} "
        f"(Score: {news['calculated_metrics']['sentiment_score']}) | "
        f"Articles: {news['calculated_metrics']['total_articles']} "
        f"(Uncertain: {news['calculated_metrics']['uncertain_reports_count']})",
    )
    add_body("[AI-Generated Interpretation]", news["ai_interpretation"])

    # 5. Risk Assessment
    add_section_header(f"5. Risk Assessment (Status: {risk['status']})")
    add_body(
        "[Calculated Metrics]",
        f"Risk Rating: {risk['calculated_metrics']['overall_risk_level']} ({risk['calculated_metrics']['risk_score']}/100) | "
        f"Reliability: {risk['calculated_metrics']['reliability_score']}/100 | "
        f"Annualized Volatility: {risk['calculated_metrics']['annualized_volatility_pct']}% | "
        f"Max Drawdown (1Y): {risk['calculated_metrics']['max_drawdown_pct']}% "
        f"({risk['calculated_metrics']['peak_to_trough_window']})",
    )
    add_body("[Sector & Financial Risks]", f"Sector Risk: {risk['sector_risk']}")
    if risk["financial_risks"]:
        add_body("Financial Red Flags:", " ; ".join(risk["financial_risks"]))

    # 6. Conflicting Findings
    add_section_header("6. Conflicting Findings")
    if report["conflicting_findings"]:
        for c in report["conflicting_findings"]:
            add_body(f"[{c['severity']}] {c['pair']}", c["detail"])
    else:
        add_body("Status:", "No major cross-agent conflicts detected.")

    # 7. Supporting Sources
    add_section_header("7. Supporting Sources & Timestamps")
    for s in report["supporting_sources"]:
        add_body(f"{s['source']} ({s['timestamp']})", f"{s['title']} - {s['url']}")

    # 8. Limitations
    add_section_header("8. Data Limitations & Uncertainty")
    for lim in report["limitations_and_uncertainty"]:
        pdf.set_x(pdf.l_margin)
        pdf.set_font("Helvetica", "", 9)
        pdf.multi_cell(pdf.epw, 5, _safe_pdf_text(f"* {lim}"), new_x="LMARGIN", new_y="NEXT")

    return bytes(pdf.output())