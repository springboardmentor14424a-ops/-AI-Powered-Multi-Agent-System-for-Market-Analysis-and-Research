import io
import logging
import re
from datetime import datetime
from typing import Any, Dict, List, Optional
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

logger = logging.getLogger("stock_research.report_generator")

# Epistemic classification constants
FACT = "FACTUAL_DATA"
CALC = "CALCULATED_METRIC"
AI = "AI_INTERPRETATION"


def _tagged(category: str, label: str, value: Any, source: Optional[str] = None) -> Dict[str, Any]:
    entry: Dict[str, Any] = {
        "category": category,
        "label": label,
        "value": "N/A" if value is None or value == "" else str(value),
    }
    if source:
        entry["source"] = source
    return entry


def _safe_pdf_text(text: Any) -> str:
    """Escape XML entities and replace glyphs unsupported by standard Helvetica Type1 font."""
    s = str(text if text is not None else "N/A")
    s = (
        s.replace("₹", "Rs. ")
        .replace("•", "-")
        .replace("→", "->")
        .replace("≥", ">=")
        .replace("≤", "<=")
        .replace("–", "-")
        .replace("—", " - ")
        .replace("“", '"')
        .replace("”", '"')
        .replace("’", "'")
        .replace("‘", "'")
        .replace("·", "|")
    )
    # Remove any remaining non-latin-1 control/emoji chars that Type1 Helvetica cannot draw
    s = re.sub(r"[^\x09\x0A\x0D\x20-\x7E\xA0-\xFF]", "", s)
    return escape(s)


def _format_cat_badge(category: str) -> str:
    if category == FACT:
        return "[FACTUAL DATA]"
    if category == CALC:
        return "[CALCULATED METRIC]"
    return "[AI INTERPRETATION]"


class ResearchReportGenerator:
    """
    Module 8: AI-Powered Research Report Generation.

    Combines findings from all specialized agents (Company Profile, Fundamental,
    Technical, News & Sentiment, Risk, and LangGraph Supervisor) into a single
    structured report, clearly distinguishing:
      - FACTUAL_DATA        (reported filings, profile fields, prices, news citations)
      - CALCULATED_METRIC   (derived ratios, SMA/EMA/RSI/MACD, volatility, drawdown, VaR)
      - AI_INTERPRETATION   (summaries, classifications, scenarios, consensus verdict)

    Exports cleanly to structured JSON, Markdown (.md), and formatted PDF (.pdf).
    """

    @classmethod
    def generate(
        cls,
        ticker: str,
        market: str = "NSE",
        period: str = "6 Months",
        research_goal: Optional[str] = None,
        orchestration_report: Optional[Dict[str, Any]] = None,
        profile_override: Optional[Dict[str, Any]] = None,
        ohlcv_override: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        from app.services.market_data_service import market_service
        from app.services.supervisor_orchestrator import SupervisorOrchestrator

        clean_ticker = ticker.strip().upper()
        clean_market = market.strip().upper()
        generated_at = datetime.utcnow().isoformat() + "Z"

        # 1. Run or reuse Supervisor orchestration output
        orch_report = (
            orchestration_report
            if orchestration_report is not None
            else SupervisorOrchestrator.run(
                ticker=clean_ticker,
                market=clean_market,
                period=period,
                research_goal=research_goal,
            )
        )

        # 2. Gather authoritative factual profile & OHLCV metadata
        profile = (
            profile_override
            if profile_override is not None
            else market_service.get_company_profile(clean_ticker, clean_market)
        )
        ohlcv = (
            ohlcv_override
            if ohlcv_override is not None
            else market_service.get_historical_ohlcv(
                clean_ticker, clean_market, period=period
            )
        )

        agents = orch_report.get("agents") or {}
        fund = agents.get("FundamentalAgent") or {}
        tech = agents.get("TechnicalAgent") or {}
        sent = agents.get("SentimentAgent") or {}
        risk = agents.get("RiskAgent") or {}
        orch_meta = orch_report.get("orchestration") or {}

        currency = profile.get("currency") or ohlcv.get("currency") or (
            "INR" if clean_market in ["NSE", "BSE"] else "USD"
        )
        curr_sym = "₹" if currency == "INR" else "$"
        company_name = profile.get("name") or orch_report.get("company_name") or clean_ticker
        current_price = orch_report.get("current_price") or ohlcv.get("current_price") or 0.0

        # ------------------------------------------------------------------
        # Section 1: Company Overview
        # ------------------------------------------------------------------
        company_overview = {
            "section_title": "1. Company Overview",
            "company_name": company_name,
            "ticker": clean_ticker,
            "market": clean_market,
            "currency": currency,
            "description": profile.get("description") or f"{company_name} is listed on {clean_market}.",
            "items": [
                _tagged(FACT, "Company Name", company_name, profile.get("data_source")),
                _tagged(FACT, "Ticker / Exchange", f"{clean_ticker} ({clean_market})", profile.get("data_source")),
                _tagged(FACT, "Sector / Industry", f"{profile.get('sector', 'N/A')} / {profile.get('industry', 'N/A')}", profile.get("data_source")),
                _tagged(FACT, "CEO", profile.get("ceo", "N/A"), profile.get("data_source")),
                _tagged(FACT, "Headquarters", profile.get("headquarters", "N/A"), profile.get("data_source")),
                _tagged(FACT, "Employees", f"{profile.get('employees'):,}" if isinstance(profile.get("employees"), int) else profile.get("employees", "N/A"), profile.get("data_source")),
                _tagged(FACT, "Market Cap", profile.get("market_cap", "N/A"), profile.get("data_source")),
                _tagged(FACT, "Current Reference Price", f"{curr_sym}{current_price}", ohlcv.get("data_source")),
                _tagged(FACT, "52-Week Range", f"{curr_sym}{profile.get('week_52_low', 'N/A')} - {curr_sym}{profile.get('week_52_high', 'N/A')}", profile.get("data_source")),
                _tagged(AI, "Business Profile Note", profile.get("description") or "No corporate description available."),
            ],
        }

        # ------------------------------------------------------------------
        # Section 2: Fundamental Analysis
        # ------------------------------------------------------------------
        fund_available = fund.get("status") != "Unavailable"
        rev_earn = fund.get("revenue_and_earnings") or {}
        prof = fund.get("profitability") or {}
        debt = fund.get("debt_and_stability") or {}
        val = fund.get("valuation_ratios") or {}

        fundamental_section = {
            "section_title": "2. Fundamental Analysis",
            "available": fund_available,
            "summary": fund.get("summary") or "Fundamental analysis unavailable.",
            "items": (
                [
                    _tagged(FACT, "Latest Fiscal Period", rev_earn.get("latest_period", "N/A"), fund.get("data_source")),
                    _tagged(FACT, "Latest Reported Revenue", f"{curr_sym}{rev_earn['latest_revenue']:,.2f}" if isinstance(rev_earn.get("latest_revenue"), (int, float)) else "N/A", fund.get("data_source")),
                    _tagged(FACT, "Latest Net Income", f"{curr_sym}{rev_earn['latest_net_income']:,.2f}" if isinstance(rev_earn.get("latest_net_income"), (int, float)) else "N/A", fund.get("data_source")),
                    _tagged(CALC, "YoY Revenue Growth", rev_earn.get("latest_yoy_revenue_growth_display", fund.get("revenue_growth", "N/A"))),
                    _tagged(CALC, "Net Profit Margin", prof.get("net_margin_display", "N/A")),
                    _tagged(CALC, "Gross / Operating Margin", f"{prof.get('gross_margin_pct', 'N/A')}% / {prof.get('operating_margin_pct', 'N/A')}%"),
                    _tagged(CALC, "P/E Ratio", fund.get("pe_ratio", "N/A")),
                    _tagged(CALC, "P/B Ratio", fund.get("pb_ratio", "N/A")),
                    _tagged(CALC, "ROE / ROA", f"{fund.get('roe', 'N/A')} / {val.get('roa', 'N/A')}"),
                    _tagged(CALC, "Debt-to-Equity / Current Ratio", f"{fund.get('debt_to_equity', 'N/A')} / {debt.get('current_ratio', 'N/A')}x"),
                    _tagged(CALC, "Estimated DCF Fair Value", f"{curr_sym}{fund.get('dcf_fair_value', 'N/A')} ({fund.get('margin_of_safety', 'N/A')})"),
                    _tagged(AI, "Fundamental Health Verdict", f"{fund.get('health', 'N/A')} - {fund.get('valuation_status', 'N/A')}"),
                    _tagged(AI, "Analyst Synthesis", fund.get("summary", "N/A")),
                ]
                if fund_available
                else [
                    _tagged(AI, "Status", f"Fundamental analysis unavailable ({fund.get('error_reason', 'no data')}). No fabricated metrics generated."),
                ]
            ),
        }

        # ------------------------------------------------------------------
        # Section 3: Technical Analysis
        # ------------------------------------------------------------------
        tech_available = tech.get("status") != "Unavailable"
        technical_section = {
            "section_title": "3. Technical Analysis",
            "available": tech_available,
            "summary": tech.get("summary") or "Technical analysis unavailable.",
            "items": (
                [
                    _tagged(FACT, "Analysis Window", period, ohlcv.get("data_source")),
                    _tagged(FACT, "OHLCV Data Source", ohlcv.get("data_source", "N/A")),
                    _tagged(CALC, "SMA (20 / 50)", f"{tech.get('sma_20', 'N/A')} / {tech.get('sma_50', 'N/A')}"),
                    _tagged(CALC, "EMA (20 / 50 / 200)", f"{tech.get('ema_20', 'N/A')} / {tech.get('ema_50', 'N/A')} / {tech.get('ema_200', 'N/A')}"),
                    _tagged(CALC, "RSI (14)", tech.get("rsi_14", "N/A")),
                    _tagged(CALC, "MACD Signal", tech.get("macd_signal", "N/A")),
                    _tagged(CALC, "Annualized Volatility", f"{tech.get('annualized_volatility_pct', 'N/A')}% ({tech.get('volatility_regime', 'N/A')})"),
                    _tagged(CALC, "Support / Resistance", f"{curr_sym}{tech.get('support_level', 'N/A')} / {curr_sym}{tech.get('resistance_level', 'N/A')}"),
                    _tagged(AI, "Overall Technical Signal", f"{tech.get('overall_signal', 'N/A')} ({tech.get('trend', 'N/A')})"),
                    _tagged(AI, "Technical Interpretation", tech.get("summary", "N/A")),
                ]
                if tech_available
                else [
                    _tagged(AI, "Status", f"Technical analysis unavailable ({tech.get('error_reason', 'no data')})."),
                ]
            ),
        }

        # ------------------------------------------------------------------
        # Section 4: News & Sentiment Summary
        # ------------------------------------------------------------------
        sent_available = sent.get("status") != "Unavailable"
        breakdown = sent.get("sentiment_breakdown") or {}
        key_events = sent.get("key_events") or []
        news_section = {
            "section_title": "4. News and Sentiment Summary",
            "available": sent_available,
            "summary": sent.get("summary") or "News and sentiment analysis unavailable.",
            "key_events": key_events,
            "items": (
                [
                    _tagged(FACT, "Items Analyzed", sent.get("total_items_analyzed", 0)),
                    _tagged(FACT, "Top Corporate Catalyst", sent.get("news_catalyst", "N/A")),
                    _tagged(CALC, "Sentiment Breakdown (Pos / Neu / Neg)", f"{breakdown.get('positive', 0)} / {breakdown.get('neutral', 0)} / {breakdown.get('negative', 0)}"),
                    _tagged(CALC, "Composite Sentiment Score", sent.get("sentiment_score", "N/A")),
                    _tagged(AI, "Overall Sentiment Classification", f"{sent.get('overall_sentiment', 'N/A')} ({sent.get('mood', 'N/A')})"),
                    _tagged(AI, "Sentiment Summary", sent.get("summary", "N/A")),
                ]
                if sent_available
                else [
                    _tagged(AI, "Status", f"News & Sentiment analysis unavailable ({sent.get('error_reason', 'retrieval failed')}). No news was fabricated."),
                ]
            ),
        }

        # ------------------------------------------------------------------
        # Section 5: Risk Assessment
        # ------------------------------------------------------------------
        risk_available = risk.get("status") != "Unavailable"
        vol_a = risk.get("volatility_analysis") or {}
        dd_a = risk.get("drawdown_analysis") or {}
        rel = risk.get("reliability_assessment") or {}
        scenarios = risk.get("alternative_scenarios") or []

        risk_section = {
            "section_title": "5. Risk Assessment",
            "available": risk_available,
            "summary": risk.get("summary") or "Risk assessment unavailable.",
            "scenarios": scenarios,
            "items": (
                [
                    _tagged(CALC, "Beta", risk.get("beta", "N/A")),
                    _tagged(CALC, "Annualized / 20D Volatility", f"{vol_a.get('annualized_volatility_pct', 'N/A')}% / {vol_a.get('rolling_20d_volatility_pct', 'N/A')}%"),
                    _tagged(CALC, "Maximum Drawdown", f"{dd_a.get('max_drawdown_pct', risk.get('max_expected_drawdown', 'N/A'))}% (Peak {dd_a.get('peak_price', 'N/A')} -> Trough {dd_a.get('trough_price', 'N/A')})"),
                    _tagged(CALC, "1-Day 95% VaR / Stop-Loss", f"{curr_sym}{risk.get('var_95_1day', 'N/A')} / {curr_sym}{risk.get('recommended_stop_loss', 'N/A')}"),
                    _tagged(CALC, "Sharpe Ratio Estimate", risk.get("sharpe_ratio_estimate", "N/A")),
                    _tagged(CALC, "Research Reliability Score", f"{rel.get('reliability_score_pct', 'N/A')}% ({rel.get('reliability_rating', 'N/A')})"),
                    _tagged(AI, "Overall Risk Rating", f"{risk.get('risk_rating', 'N/A')} (Score: {risk.get('risk_score', 'N/A')}/100)"),
                    _tagged(AI, "Risk Interpretation", risk.get("summary", "N/A")),
                ]
                if risk_available
                else [
                    _tagged(AI, "Status", f"Risk assessment unavailable ({risk.get('error_reason', 'no data')})."),
                ]
            ),
        }

        # ------------------------------------------------------------------
        # Section 6: Conflicting Findings
        # ------------------------------------------------------------------
        conflicts = orch_report.get("conflicting_findings") or risk.get("conflicting_findings") or []

        # ------------------------------------------------------------------
        # Section 7: Supporting Source Links & Timestamps
        # ------------------------------------------------------------------
        supporting_sources: List[Dict[str, Any]] = []
        seen_urls = set()

        def _add_source(title: str, source_name: str, url: Optional[str], timestamp: Optional[str], kind: str):
            key = f"{url}|{title}"
            if key in seen_urls:
                return
            seen_urls.add(key)
            supporting_sources.append({
                "title": title,
                "source_name": source_name,
                "url": url,
                "timestamp": timestamp or generated_at,
                "type": kind,
                "category": FACT,
            })

        _add_source(
            f"{clean_ticker} Historical OHLCV Market Data ({period})",
            ohlcv.get("data_source", "Market Data Engine"),
            f"https://www.nseindia.com/get-quotes/equity?symbol={clean_ticker}" if clean_market in ["NSE", "BSE"] else f"https://finance.yahoo.com/quote/{clean_ticker}",
            ohlcv.get("retrieval_timestamp", generated_at),
            "Market Data",
        )
        _add_source(
            f"{company_name} Company Profile & Regulatory Overview",
            profile.get("data_source", "Company Registry"),
            f"https://www.nseindia.com/companies-listing/corporate-filings-announcements?symbol={clean_ticker}" if clean_market in ["NSE", "BSE"] else f"https://www.sec.gov/edgar/browse/?CIK={clean_ticker}",
            profile.get("retrieval_timestamp", generated_at),
            "Company Profile",
        )
        for src in (sent.get("sources") or []):
            if src.get("url"):
                _add_source(
                    src.get("title", "News / Filing Reference"),
                    src.get("source_name", "News Source"),
                    src.get("url"),
                    src.get("published_at") or generated_at,
                    "Official Announcement" if src.get("is_official") else "Financial News",
                )

        # ------------------------------------------------------------------
        # Section 8: Data Limitations & Uncertainty
        # ------------------------------------------------------------------
        limitations: List[str] = list(orch_report.get("limitations") or [])
        base_caveat = (
            "This report combines factual reported inputs, mathematically calculated metrics, and "
            "AI-generated interpretations. It is for informational research only and is NOT financial advice."
        )
        if base_caveat not in limitations:
            limitations.append(base_caveat)

        return {
            "report_title": f"AI-Powered Equity Research Report — {company_name} ({clean_ticker})",
            "ticker": clean_ticker,
            "company_name": company_name,
            "market": clean_market,
            "period": period,
            "currency": currency,
            "generated_at": generated_at,
            "epistemic_legend": {
                FACT: "Directly retrieved reported figures, metadata, filings, and source citations.",
                CALC: "Mathematically computed ratios, indicators, volatility, drawdown, and VaR.",
                AI: "AI-synthesized classifications, summaries, scenario narratives, and verdicts.",
            },
            "executive_verdict": {
                "recommendation": _tagged(AI, "Consensus Recommendation", orch_report.get("recommendation", "Hold")),
                "confidence_score": _tagged(CALC, "Confidence Score", orch_report.get("confidence_score", "N/A")),
                "target_price": _tagged(CALC, "Indicative Target", orch_report.get("target_price", "N/A")),
                "executive_summary": _tagged(AI, "Executive Summary", orch_report.get("executive_summary", "N/A")),
                "orchestration_engine": _tagged(FACT, "Orchestration Engine", orch_meta.get("engine", "LangGraph StateGraph Supervisor")),
            },
            "sections": {
                "company_overview": company_overview,
                "fundamental_analysis": fundamental_section,
                "technical_analysis": technical_section,
                "news_and_sentiment": news_section,
                "risk_assessment": risk_section,
            },
            "conflicting_findings": conflicts,
            "supporting_sources": supporting_sources,
            "data_limitations_and_uncertainty": limitations,
            "orchestration_summary": {
                "engine": orch_meta.get("engine", "LangGraph StateGraph Supervisor"),
                "completed_agents_count": orch_meta.get("completed_agents_count", 0),
                "total_planned_agents": orch_meta.get("total_planned_agents", 4),
                "unavailable_agents": orch_meta.get("unavailable_agents", []),
                "total_retries_performed": orch_meta.get("total_retries_performed", 0),
            },
        }

    # ------------------------------------------------------------------
    # Markdown Export (.md)
    # ------------------------------------------------------------------
    @classmethod
    def render_markdown(cls, report: Dict[str, Any]) -> str:
        lines: List[str] = []
        ev = report.get("executive_verdict") or {}
        sections = report.get("sections") or {}

        lines.append(f"# {report.get('report_title', 'Equity Research Report')}")
        lines.append("")
        lines.append(f"- **Ticker / Market:** `{report.get('ticker')}` · `{report.get('market')}`")
        lines.append(f"- **Lookback Period:** {report.get('period')}")
        lines.append(f"- **Generated (UTC):** `{report.get('generated_at')}`")
        lines.append(f"- **Orchestration:** {ev.get('orchestration_engine', {}).get('value', 'LangGraph StateGraph Supervisor')}")
        lines.append("")
        lines.append("## Epistemic Classification Legend")
        lines.append("- **`[FACTUAL DATA]`**: Reported filings, metadata, prices, and source links.")
        lines.append("- **`[CALCULATED METRIC]`**: Mathematically derived ratios, indicators, volatility, drawdown, and VaR.")
        lines.append("- **`[AI INTERPRETATION]`**: AI-synthesized summaries, classifications, scenarios, and consensus verdicts.")
        lines.append("")
        lines.append("## Executive Verdict")
        for key in ["recommendation", "confidence_score", "target_price", "executive_summary"]:
            entry = ev.get(key)
            if entry:
                lines.append(f"- {_format_cat_badge(entry['category'])} **{entry['label']}:** {entry['value']}")
        lines.append("")

        for sec_key in [
            "company_overview",
            "fundamental_analysis",
            "technical_analysis",
            "news_and_sentiment",
            "risk_assessment",
        ]:
            sec = sections.get(sec_key)
            if not sec:
                continue
            lines.append(f"## {sec.get('section_title', sec_key)}")
            lines.append("")
            lines.append("| Classification | Field | Value |")
            lines.append("|---|---|---|")
            for item in sec.get("items", []):
                val = str(item.get("value", "N/A")).replace("|", "/").replace("\n", " ")
                lines.append(f"| `{_format_cat_badge(item['category'])}` | **{item['label']}** | {val} |")
            lines.append("")

            if sec_key == "news_and_sentiment" and sec.get("key_events"):
                lines.append("### Key Corporate Events & Investor Impact")
                for kev in sec["key_events"]:
                    src_link = f"([Source]({kev['url']}))" if kev.get("url") else ""
                    lines.append(
                        f"- **[{kev.get('category')}]** ({kev.get('sentiment')}) {kev.get('headline')} — "
                        f"*{kev.get('source_name')}, {kev.get('published_display')}* {src_link}".rstrip()
                    )
                    lines.append(f"  - `[AI INTERPRETATION]` *Why it matters:* {kev.get('why_it_matters_to_investors')}")
                lines.append("")

            if sec_key == "risk_assessment" and sec.get("scenarios"):
                lines.append("### Alternative Scenarios")
                lines.append("| Scenario | Probability | Target | Implied Return | Drivers (`[AI INTERPRETATION]`) |")
                lines.append("|---|---|---|---|---|")
                for sc in sec["scenarios"]:
                    lines.append(
                        f"| **{sc.get('scenario')}** | {sc.get('probability_pct')}% | "
                        f"{sc.get('target_display')} | {sc.get('implied_return')} | {sc.get('drivers')} |"
                    )
                lines.append("")

        # Section 6: Conflicting Findings
        lines.append("## 6. Conflicting Findings")
        conflicts = report.get("conflicting_findings") or []
        if not conflicts:
            lines.append("- No material conflicts detected across agents.")
        else:
            for c in conflicts:
                agents_str = ", ".join(c.get("agents_involved") or [])
                lines.append(
                    f"- `[AI INTERPRETATION]` **{c.get('title')}** ({c.get('severity', 'Medium')}) "
                    f"[{agents_str}]: {c.get('description')}"
                )
        lines.append("")

        # Section 7: Supporting Sources & Timestamps
        lines.append("## 7. Supporting Source Links and Timestamps")
        sources = report.get("supporting_sources") or []
        if not sources:
            lines.append("- No external sources recorded.")
        else:
            lines.append("| Type | Title | Source | Timestamp (UTC) | Link |")
            lines.append("|---|---|---|---|---|")
            for s in sources:
                link_md = f"[Open]({s['url']})" if s.get("url") else "Unavailable"
                title_clean = str(s.get("title", "")).replace("|", "/")
                lines.append(
                    f"| {s.get('type', 'Source')} | {title_clean} | {s.get('source_name', 'N/A')} | "
                    f"`{s.get('timestamp', 'N/A')}` | {link_md} |"
                )
        lines.append("")

        # Section 8: Data Limitations & Uncertainty
        lines.append("## 8. Data Limitations and Uncertainty")
        for lim in report.get("data_limitations_and_uncertainty") or []:
            lines.append(f"- `[AI INTERPRETATION]` {lim}")
        lines.append("")
        lines.append("---")
        lines.append("*Generated by Multi-Agent Stock Research Analyst Platform (Module 8).*")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # PDF Export (.pdf via ReportLab)
    # ------------------------------------------------------------------
    @classmethod
    def render_pdf(cls, report: Dict[str, Any]) -> bytes:
        buf = io.BytesIO()
        doc = SimpleDocTemplate(
            buf,
            pagesize=A4,
            rightMargin=0.55 * inch,
            leftMargin=0.55 * inch,
            topMargin=0.6 * inch,
            bottomMargin=0.6 * inch,
            title=report.get("report_title", "AI Research Report"),
            author="Multi-Agent Stock Research Analyst",
        )

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "ReportTitle",
            parent=styles["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=16,
            leading=20,
            textColor=colors.HexColor("#0f172a"),
            spaceAfter=6,
        )
        subtitle_style = ParagraphStyle(
            "Subtitle",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=8.5,
            leading=12,
            textColor=colors.HexColor("#475569"),
            spaceAfter=10,
        )
        h2_style = ParagraphStyle(
            "SectionH2",
            parent=styles["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=11.5,
            leading=15,
            textColor=colors.HexColor("#1e3a8a"),
            spaceBefore=12,
            spaceAfter=5,
        )
        cell_style = ParagraphStyle(
            "CellText",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=7.8,
            leading=10.5,
            textColor=colors.HexColor("#1e293b"),
        )
        cell_bold = ParagraphStyle(
            "CellBold",
            parent=cell_style,
            fontName="Helvetica-Bold",
        )
        bullet_style = ParagraphStyle(
            "BulletText",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=8.2,
            leading=11.5,
            textColor=colors.HexColor("#334155"),
            leftIndent=10,
            spaceAfter=3,
        )

        story: List[Any] = []

        # Header
        story.append(Paragraph(_safe_pdf_text(report.get("report_title")), title_style))
        ev = report.get("executive_verdict") or {}
        meta_line = (
            f"Ticker: {report.get('ticker')} | Market: {report.get('market')} | "
            f"Period: {report.get('period')} | Generated: {report.get('generated_at')} | "
            f"Engine: {ev.get('orchestration_engine', {}).get('value', 'LangGraph Supervisor')}"
        )
        story.append(Paragraph(_safe_pdf_text(meta_line), subtitle_style))
        story.append(HRFlowable(width="100%", thickness=1.2, color=colors.HexColor("#8DB9F0"), spaceAfter=8))

        # Epistemic Legend Banner
        legend_table = Table(
            [[
                Paragraph("<font color='#1d4ed8'><b>[FACTUAL DATA]</b></font> Reported filings, profile, prices &amp; links", cell_style),
                Paragraph("<font color='#047857'><b>[CALCULATED METRIC]</b></font> Derived ratios, indicators, vol &amp; VaR", cell_style),
                Paragraph("<font color='#6d28d9'><b>[AI INTERPRETATION]</b></font> Summaries, classifications &amp; scenarios", cell_style),
            ]],
            colWidths=[2.35 * inch, 2.35 * inch, 2.35 * inch],
        )
        legend_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f1f5f9")),
            ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#cbd5e1")),
            ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#e2e8f0")),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(legend_table)
        story.append(Spacer(1, 8))

        # Executive Verdict Box
        story.append(Paragraph("Executive Verdict", h2_style))
        verdict_rows = []
        for k in ["recommendation", "confidence_score", "target_price", "executive_summary"]:
            item = ev.get(k)
            if item:
                tag_color = "#1d4ed8" if item["category"] == FACT else ("#047857" if item["category"] == CALC else "#6d28d9")
                verdict_rows.append([
                    Paragraph(f"<font color='{tag_color}'><b>{_safe_pdf_text(_format_cat_badge(item['category']))}</b></font>", cell_style),
                    Paragraph(_safe_pdf_text(item["label"]), cell_bold),
                    Paragraph(_safe_pdf_text(item["value"]), cell_style),
                ])
        if verdict_rows:
            vt = Table(verdict_rows, colWidths=[1.45 * inch, 1.55 * inch, 4.05 * inch])
            vt.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]))
            story.append(vt)

        # Core Sections 1 - 5
        sections = report.get("sections") or {}
        for sec_key in [
            "company_overview",
            "fundamental_analysis",
            "technical_analysis",
            "news_and_sentiment",
            "risk_assessment",
        ]:
            sec = sections.get(sec_key)
            if not sec:
                continue
            story.append(Paragraph(_safe_pdf_text(sec.get("section_title")), h2_style))

            rows = [[
                Paragraph("<b>Type</b>", cell_bold),
                Paragraph("<b>Metric / Field</b>", cell_bold),
                Paragraph("<b>Details / Value</b>", cell_bold),
            ]]
            for it in sec.get("items", []):
                tag_color = "#1d4ed8" if it["category"] == FACT else ("#047857" if it["category"] == CALC else "#6d28d9")
                rows.append([
                    Paragraph(f"<font color='{tag_color}'><b>{_safe_pdf_text(_format_cat_badge(it['category']))}</b></font>", cell_style),
                    Paragraph(_safe_pdf_text(it["label"]), cell_bold),
                    Paragraph(_safe_pdf_text(it["value"]), cell_style),
                ])
            tbl = Table(rows, colWidths=[1.45 * inch, 1.65 * inch, 3.95 * inch], repeatRows=1)
            tbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
            ]))
            story.append(tbl)

            if sec_key == "risk_assessment" and sec.get("scenarios"):
                story.append(Spacer(1, 5))
                sc_rows = [[
                    Paragraph("<b>Scenario</b>", cell_bold),
                    Paragraph("<b>Prob.</b>", cell_bold),
                    Paragraph("<b>Target</b>", cell_bold),
                    Paragraph("<b>Return</b>", cell_bold),
                    Paragraph("<b>Drivers [AI]</b>", cell_bold),
                ]]
                for sc in sec["scenarios"]:
                    sc_rows.append([
                        Paragraph(_safe_pdf_text(sc.get("scenario")), cell_bold),
                        Paragraph(f"{sc.get('probability_pct')}%", cell_style),
                        Paragraph(_safe_pdf_text(sc.get("target_display")), cell_style),
                        Paragraph(_safe_pdf_text(sc.get("implied_return")), cell_style),
                        Paragraph(_safe_pdf_text(sc.get("drivers")), cell_style),
                    ])
                sct = Table(sc_rows, colWidths=[1.15 * inch, 0.55 * inch, 0.9 * inch, 0.65 * inch, 3.8 * inch], repeatRows=1)
                sct.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dbeafe")),
                    ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#bfdbfe")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]))
                story.append(sct)

        # Section 6: Conflicting Findings
        story.append(Paragraph("6. Conflicting Findings", h2_style))
        conflicts = report.get("conflicting_findings") or []
        if not conflicts:
            story.append(Paragraph("- No material conflicts detected across agents.", bullet_style))
        else:
            for c in conflicts:
                txt = (
                    f"<font color='#b45309'><b>[AI INTERPRETATION - { _safe_pdf_text(c.get('severity', 'Medium')) }]</b></font> "
                    f"<b>{_safe_pdf_text(c.get('title'))}</b>: {_safe_pdf_text(c.get('description'))}"
                )
                story.append(Paragraph(txt, bullet_style))

        # Section 7: Supporting Source Links & Timestamps
        story.append(Paragraph("7. Supporting Source Links and Timestamps", h2_style))
        sources = report.get("supporting_sources") or []
        if not sources:
            story.append(Paragraph("- No supporting sources recorded.", bullet_style))
        else:
            src_rows = [[
                Paragraph("<b>Type</b>", cell_bold),
                Paragraph("<b>Title &amp; Source</b>", cell_bold),
                Paragraph("<b>Timestamp (UTC)</b>", cell_bold),
                Paragraph("<b>URL</b>", cell_bold),
            ]]
            for s in sources[:12]:
                src_rows.append([
                    Paragraph(_safe_pdf_text(s.get("type")), cell_style),
                    Paragraph(_safe_pdf_text(f"{s.get('title')} ({s.get('source_name')})"), cell_style),
                    Paragraph(_safe_pdf_text(s.get("timestamp")), cell_style),
                    Paragraph(_safe_pdf_text(s.get("url") or "Unavailable"), cell_style),
                ])
            srct = Table(src_rows, colWidths=[1.05 * inch, 2.35 * inch, 1.3 * inch, 2.35 * inch], repeatRows=1)
            srct.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]))
            story.append(srct)

        # Section 8: Data Limitations & Uncertainty
        story.append(Paragraph("8. Data Limitations and Uncertainty", h2_style))
        for lim in report.get("data_limitations_and_uncertainty") or []:
            story.append(Paragraph(f"- {_safe_pdf_text(lim)}", bullet_style))

        def _add_page_footer(canvas, doc_obj):
            canvas.saveState()
            canvas.setFont("Helvetica", 7.5)
            canvas.setFillColor(colors.HexColor("#64748b"))
            canvas.drawString(
                0.55 * inch,
                0.35 * inch,
                f"StockPulse Multi-Agent Research Report | {report.get('ticker')} ({report.get('market')}) | Not Financial Advice",
            )
            canvas.drawRightString(
                A4[0] - 0.55 * inch,
                0.35 * inch,
                f"Page {canvas.getPageNumber()}",
            )
            canvas.restoreState()

        doc.build(story, onFirstPage=_add_page_footer, onLaterPages=_add_page_footer)
        return buf.getvalue()
