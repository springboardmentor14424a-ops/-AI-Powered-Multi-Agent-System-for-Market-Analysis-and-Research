import io
from datetime import datetime, timezone

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from fpdf import FPDF
from sqlalchemy.orm import Session

from ..models import AgentResult, ResearchReport, ResearchTask, SourceDocument

ALL_SECTIONS = [
    "overview",
    "summary",
    "fundamental",
    "technical",
    "news",
    "risk",
    "conflicts",
    "limitations",
    "sources",
]


def _pct(val: float | None, scale: float = 100.0) -> str:
    if val is None:
        return "Unavailable"
    return f"{val * scale:.2f}%"


def _num(val: float | None, suffix: str = "") -> str:
    if val is None:
        return "Unavailable"
    return f"{val:.2f}{suffix}"


def _ascii_safe(text: str) -> str:
    replacements = {
        "\u2014": "-",
        "\u2013": "-",
        "\u2022": "*",
        "\u2192": "->",
        "\u00b1": "+/-",
        "\u00b2": "^2",
        "\u03c3": " sigma",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u20b9": "INR ",
    }
    for k, v in replacements.items():
        text = text.replace(k, v)
    return text.encode("latin-1", errors="replace").decode("latin-1")


def compose_markdown_report(
    task: ResearchTask,
    agent_results: list[AgentResult],
    sources: list[SourceDocument],
    sections: list[str] | None = None,
) -> tuple[str, str, str]:
    """Compose structured Markdown report separating Facts, Calculated Metrics, and AI/Model signals.

    Returns (report_markdown, executive_summary, limitations_text).
    """
    enabled = set(sections) if sections is not None else set(ALL_SECTIONS)
    by_name = {r.agent_name: r for r in agent_results}
    fund = by_name.get("fundamental")
    tech = by_name.get("technical")
    news = by_name.get("news")
    risk = by_name.get("risk")

    fund_data = (fund.output_json or {}).get("data") if fund and fund.status == "ok" else None
    tech_data = (tech.output_json or {}).get("data") if tech and tech.status == "ok" else None
    news_data = (news.output_json or {}).get("data") if news and news.status == "ok" else None
    risk_data = (risk.output_json or {}).get("data") if risk and risk.status == "ok" else None

    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    company_name = (fund_data or {}).get("company_name") or task.ticker
    sector = (fund_data or {}).get("sector") or "Unavailable"
    currency = (fund_data or {}).get("currency") or "Unavailable"

    # Executive Summary
    ok_count = sum(1 for r in agent_results if r.status == "ok")
    summary_lines = [
        f"Research task #{task.task_id} for **{company_name} ({task.ticker})** on **{task.market}** "
        f"(period: {task.requested_period}) completed with **{ok_count}/4** specialist agents returning data."
    ]
    if tech_data:
        ta = tech_data.get("analysis") or {}
        summary_lines.append(
            f"[CALCULATED] Technical trend is **{ta.get('trend', 'Mixed')}** (score {ta.get('score', 0)}/6)."
        )
    if fund_data:
        summary_lines.append(f"[FACT / CALCULATED] {fund_data.get('summary', '')}")
    if news_data:
        summary_lines.append(f"[CALCULATED] {news_data.get('summary', '')}")
    if risk_data:
        summary_lines.append(f"[CALCULATED] {risk_data.get('summary', '')}")
    exec_summary = " ".join(s for s in summary_lines if s)

    # Collect limitations
    limitations: list[str] = []
    for r in agent_results:
        out = r.output_json or {}
        if r.status != "ok":
            limitations.append(
                f"{r.agent_name.capitalize()} agent {r.status}: {r.error_message or 'No data returned.'}"
            )
        for lim in out.get("limitations") or []:
            if lim not in limitations:
                limitations.append(lim)
    if risk_data:
        for m in risk_data.get("missing_or_outdated") or []:
            if m not in limitations:
                limitations.append(m)
    if not limitations:
        limitations.append("Historical indicators and model signals are not guaranteed predictions.")
    limitations_text = "\n".join(f"- {item}" for item in limitations)

    lines: list[str] = [
        f"# Stock Research Report: {company_name} ({task.ticker})",
        "",
        f"> **Generated:** {generated_at} | **Market:** {task.market} | **Period:** {task.requested_period} | **Task ID:** #{task.task_id}",
        "> **Provenance Legend:** `[FACT]` = provider-reported data | `[CALCULATED]` = deterministic formula/rule | `[MODEL/AI]` = ML model signal or synthesized narrative",
    ]

    if "overview" in enabled:
        lines.extend([
            "",
            "## 1. Company Overview",
            f"- **[FACT] Company:** {company_name}",
            f"- **[FACT] Ticker / Market:** {task.ticker} ({task.market})",
            f"- **[FACT] Sector:** {sector}",
            f"- **[FACT] Reporting Currency:** {currency}",
        ])

    if "summary" in enabled:
        lines.extend([
            "",
            "## 2. Executive Summary",
            f"- **[MODEL/AI]** {exec_summary}",
        ])

    if "fundamental" in enabled:
        lines.extend(["", "## 3. Fundamental Analysis"])
        if fund_data:
            re_d = fund_data.get("revenue_and_earnings") or {}
            prof = fund_data.get("profitability") or {}
            debt = fund_data.get("debt_and_stability") or {}
            val = fund_data.get("valuation_ratios") or {}
            ml_out = fund_data.get("ml_outlook") or {}
            lines.extend([
                f"- **[CALCULATED] Revenue Growth (YoY):** {_pct(re_d.get('revenue_growth'))}",
                f"- **[CALCULATED] Earnings Growth (YoY):** {_pct(re_d.get('earnings_growth'))}",
                f"- **[CALCULATED] Gross Margin:** {_pct(prof.get('gross_margin'))}",
                f"- **[CALCULATED] Operating Margin:** {_pct(prof.get('operating_margin'))}",
                f"- **[CALCULATED] Net Margin:** {_pct(prof.get('net_margin'))}",
                f"- **[CALCULATED] ROE:** {_pct(val.get('roe'))}",
                f"- **[CALCULATED] Debt-to-Equity:** {_num(debt.get('debt_to_equity'))}",
                f"- **[FACT] P/E Ratio:** {_num(val.get('pe_ratio'))} | **P/B Ratio:** {_num(val.get('pb_ratio'))}",
            ])
            if ml_out.get("available"):
                lines.append(
                    f"- **[MODEL/AI] ML Earnings Outlook ({ml_out.get('model_name')}):** {ml_out.get('prediction')} "
                    f"(confidence {_pct(ml_out.get('growth_probability'))})"
                )
        else:
            lines.append(f"- Fundamental analysis is unavailable ({(fund.error_message if fund else 'not run')}).")

    if "technical" in enabled:
        lines.extend(["", "## 4. Technical Analysis"])
        if tech_data:
            ta = tech_data.get("analysis") or {}
            mo = tech_data.get("momentum") or {}
            sg = tech_data.get("signals") or {}
            fc = tech_data.get("forecast") or {}
            rsi_d = mo.get("rsi") or {}
            macd_d = mo.get("macd") or {}
            vol_d = sg.get("volatility") or {}
            lines.extend([
                f"- **[FACT] Last Close (as of {ta.get('as_of')}):** {_num(ta.get('last_close'))}",
                f"- **[CALCULATED] Trend Verdict:** {ta.get('trend')} (score {ta.get('score')}/6)",
                f"- **[CALCULATED] RSI (14-day):** {_num(rsi_d.get('value'))} ({rsi_d.get('zone', 'unavailable')})",
                f"- **[CALCULATED] MACD State:** {macd_d.get('state', 'unavailable')} (histogram {macd_d.get('histogram_trend', 'unavailable')})",
                f"- **[CALCULATED] 20-Day Annualized Volatility:** {_num(vol_d.get('annualized_pct'), '%')} ({vol_d.get('level', 'unavailable')})",
                f"- **[CALCULATED] Triggered Conditions:** {sg.get('triggered_count', 0)} of {len(sg.get('conditions') or [])}",
            ])
            if fc.get("available") and fc.get("points"):
                pts = ", ".join(
                    f"{p['horizon']}: {_num(p['price'])} ({p['change_pct']:+.1f}%)"
                    for p in fc["points"]
                )
                lines.append(f"- **[MODEL/AI] 1W-1M Forecast (can be wrong):** {pts}")
        else:
            lines.append(f"- Technical analysis is unavailable ({(tech.error_message if tech else 'not run')}).")

    if "news" in enabled:
        lines.extend(["", "## 5. News & Sentiment Summary"])
        if news_data:
            sc = news_data.get("sentiment_counts") or {}
            lines.extend([
                f"- **[CALCULATED] Overall Sentiment:** {news_data.get('overall_sentiment')} "
                f"({news_data.get('article_count', 0)} articles: {sc.get('positive', 0)} positive, "
                f"{sc.get('negative', 0)} negative, {sc.get('neutral', 0)} neutral)",
            ])
            for ev in news_data.get("event_highlights") or []:
                lines.append(
                    f"- **[FACT] Event ({ev.get('event_type')}):** {ev.get('headline')} "
                    f"({ev.get('source_name') or 'Yahoo Finance'}) - {ev.get('investor_relevance')}"
                )
        else:
            lines.append(f"- News & sentiment analysis is unavailable ({(news.error_message if news else 'not run')}).")

    if "risk" in enabled:
        lines.extend(["", "## 6. Risk Assessment"])
        if risk_data:
            dd = risk_data.get("drawdown") or {}
            lines.extend([
                f"- **[CALCULATED] Risk Level:** {str(risk_data.get('risk_level', 'unknown')).upper()} "
                f"(score {risk_data.get('risk_score', 0)}/100)",
                f"- **[CALCULATED] Max Historical Drawdown:** {_num(dd.get('max_drawdown_pct'), '%')} "
                f"({dd.get('peak_date') or 'N/A'} to {dd.get('trough_date') or 'N/A'})",
            ])
            for flag in risk_data.get("risk_flags") or []:
                lines.append(f"- **[CALCULATED] [{flag.get('severity', '').upper()}] {flag.get('title')}:** {flag.get('detail')}")
            for sc in risk_data.get("scenarios") or []:
                lines.append(f"- **[MODEL/AI] {sc.get('name')}:** {sc.get('implied_1m_range_pct')} - {sc.get('description')}")
        else:
            lines.append(f"- Risk assessment is unavailable ({(risk.error_message if risk else 'not run')}).")

    if "conflicts" in enabled:
        lines.extend(["", "## 7. Conflicting Findings"])
        conflicts = (risk_data or {}).get("conflicts") or []
        if conflicts:
            for c in conflicts:
                lines.append(f"- **[CALCULATED] {c.get('title')}:** {c.get('detail')}")
        else:
            lines.append("- No cross-agent conflicts detected.")

    if "limitations" in enabled:
        lines.extend(["", "## 8. Data Limitations & Uncertainty", limitations_text])

    if "sources" in enabled:
        lines.extend(["", "## 9. Sources & Timestamps"])
        if sources:
            for idx, src in enumerate(sources, start=1):
                ts = src.retrieved_at.strftime("%Y-%m-%d %H:%M UTC") if src.retrieved_at else "N/A"
                url_part = f" ({src.source_url})" if src.source_url else ""
                lines.append(f"{idx}. [{src.source_type}] {src.title}{url_part} - retrieved {ts}")
        else:
            lines.append("- No external source records persisted for this task.")

    lines.extend([
        "",
        "---",
        "*Disclaimer: This report is generated for educational and research purposes only and does not constitute financial or investment advice.*",
    ])
    return "\n".join(lines), exec_summary, limitations_text


def generate_and_persist_report(db: Session, task: ResearchTask) -> ResearchReport:
    agent_results = (
        db.query(AgentResult)
        .filter(AgentResult.task_id == task.task_id)
        .order_by(AgentResult.result_id.asc())
        .all()
    )
    sources = (
        db.query(SourceDocument)
        .filter(SourceDocument.task_id == task.task_id)
        .order_by(SourceDocument.source_id.asc())
        .all()
    )

    markdown, summary, limitations = compose_markdown_report(task, agent_results, sources)

    existing = (
        db.query(ResearchReport)
        .filter(ResearchReport.task_id == task.task_id)
        .first()
    )
    if existing:
        existing.report_content = markdown
        existing.summary = summary
        existing.limitations = limitations
        db.commit()
        db.refresh(existing)
        return existing

    report = ResearchReport(
        task_id=task.task_id,
        report_content=markdown,
        summary=summary,
        limitations=limitations,
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


class _ResearchPDF(FPDF):
    def __init__(self, header_left: str, header_right: str):
        super().__init__()
        self._header_left = _ascii_safe(header_left)
        self._header_right = _ascii_safe(header_right)

    def header(self):
        self.set_font("Helvetica", "", 8)
        self.set_text_color(100, 116, 139)
        self.cell(self.epw * 0.65, 6, self._header_left, align="L")
        self.cell(self.epw * 0.35, 6, self._header_right, align="R", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(203, 213, 225)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(4)

    def footer(self):
        self.set_y(-14)
        self.set_draw_color(203, 213, 225)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.set_font("Helvetica", "", 8)
        self.set_text_color(100, 116, 139)
        self.cell(
            self.epw * 0.75,
            6,
            "Not financial advice. Generated from historical market data.",
            align="L",
        )
        self.cell(self.epw * 0.25, 6, f"Page {self.page_no()}", align="R")


def _section_heading(pdf: _ResearchPDF, title: str) -> None:
    if pdf.get_y() > 255:
        pdf.add_page()
    pdf.ln(3)
    pdf.set_x(pdf.l_margin)
    pdf.set_font("Helvetica", "B", 13)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(pdf.epw, 7, _ascii_safe(title), new_x="LMARGIN", new_y="NEXT")
    pdf.set_draw_color(16, 185, 129)
    pdf.set_line_width(0.5)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.l_margin + 28, pdf.get_y())
    pdf.set_line_width(0.2)
    pdf.ln(3)


def _draw_table(
    pdf: _ResearchPDF,
    headers: list[str],
    rows: list[list[str]],
    ratios: list[float],
) -> None:
    widths = [pdf.epw * r for r in ratios]
    line_h = 6

    def _draw_header():
        pdf.set_x(pdf.l_margin)
        pdf.set_fill_color(226, 232, 240)
        pdf.set_draw_color(203, 213, 225)
        pdf.set_text_color(30, 41, 59)
        pdf.set_font("Helvetica", "B", 8.5)
        for w, h in zip(widths, headers):
            pdf.cell(w, line_h, _ascii_safe(h), border="TB", fill=True, align="L")
        pdf.ln(line_h)

    _draw_header()
    pdf.set_font("Helvetica", "", 8.5)
    for idx, row in enumerate(rows):
        if pdf.get_y() > 268:
            pdf.add_page()
            _draw_header()
            pdf.set_font("Helvetica", "", 8.5)
        pdf.set_x(pdf.l_margin)
        if idx % 2 == 1:
            pdf.set_fill_color(248, 250, 252)
            fill = True
        else:
            fill = False
        for c_idx, (w, val) in enumerate(zip(widths, row)):
            txt = _ascii_safe(str(val))
            if txt.startswith("[FACT]"):
                pdf.set_text_color(29, 78, 216)
                pdf.set_font("Helvetica", "B", 8)
            elif txt.startswith("[CALCULATED]"):
                pdf.set_text_color(5, 150, 105)
                pdf.set_font("Helvetica", "B", 8)
            elif txt.startswith("[MODEL/AI]"):
                pdf.set_text_color(180, 83, 9)
                pdf.set_font("Helvetica", "B", 8)
            else:
                pdf.set_text_color(30, 41, 59)
                pdf.set_font("Helvetica", "B" if c_idx == 0 else "", 8.5)
            pdf.cell(w, line_h, txt[:48], border="B", fill=fill, align="L")
        pdf.ln(line_h)
    pdf.ln(3)


def _tagged_line(pdf: _ResearchPDF, tag: str, body: str) -> None:
    if pdf.get_y() > 268:
        pdf.add_page()
    pdf.set_x(pdf.l_margin)
    if tag == "FACT":
        pdf.set_text_color(29, 78, 216)
    elif tag == "CALCULATED":
        pdf.set_text_color(5, 150, 105)
    else:
        pdf.set_text_color(180, 83, 9)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.write(5, f"[{tag}] ")
    pdf.set_text_color(30, 41, 59)
    pdf.set_font("Helvetica", "", 9)
    pdf.multi_cell(pdf.epw - (pdf.get_x() - pdf.l_margin), 5, _ascii_safe(body), wrapmode="WORD")
    pdf.ln(1)


def _draw_drawdown_chart(drawdown_series: list[dict]) -> io.BytesIO | None:
    if not drawdown_series or len(drawdown_series) < 2:
        return None
    vals = [p["drawdown_pct"] for p in drawdown_series]
    dates = [p["date"] for p in drawdown_series]
    fig, ax = plt.subplots(figsize=(6.8, 2.2), dpi=160)
    x = range(len(vals))
    ax.plot(x, vals, color="#dc2626", linewidth=1.2)
    ax.fill_between(x, vals, 0, color="#ef4444", alpha=0.14)
    ax.axhline(0, color="#64748b", linewidth=0.7)
    ax.set_title("Historical Drawdown from Peak (%)", fontsize=9.5, loc="left", color="#0f172a")
    ax.set_ylabel("%", fontsize=8, color="#475569")
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    tick_idx = [0, len(dates) // 2, len(dates) - 1]
    ax.set_xticks(tick_idx)
    ax.set_xticklabels([dates[i] for i in tick_idx], fontsize=7.5, color="#475569")
    ax.tick_params(axis="y", labelsize=7.5, colors="#475569")
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    buf.seek(0)
    return buf


def _draw_peer_chart(symbol: str, val_ratios: dict, peers: list[dict]) -> io.BytesIO | None:
    if not peers:
        return None
    items = [{"symbol": symbol, "pe": val_ratios.get("pe_ratio"), "pb": val_ratios.get("pb_ratio")}]
    for p in peers[:4]:
        items.append({"symbol": p.get("symbol", ""), "pe": p.get("pe"), "pb": p.get("pb")})
    if not any(i["pe"] is not None for i in items):
        return None
    labels = [i["symbol"] for i in items]
    pes = [i["pe"] or 0 for i in items]
    pbs = [i["pb"] or 0 for i in items]
    fig, ax = plt.subplots(figsize=(6.8, 2.2), dpi=160)
    idx = list(range(len(labels)))
    w = 0.35
    ax.bar([i - w / 2 for i in idx], pes, width=w, label="P/E", color="#10b981")
    ax.bar([i + w / 2 for i in idx], pbs, width=w, label="P/B", color="#0284c7")
    ax.set_xticks(idx)
    ax.set_xticklabels(labels, fontsize=8, color="#0f172a")
    ax.tick_params(axis="y", labelsize=7.5, colors="#475569")
    ax.set_title("Peer Valuation Comparison (P/E & P/B)", fontsize=9.5, loc="left", color="#0f172a")
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(fontsize=7.5, frameon=False)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    buf.seek(0)
    return buf


def render_structured_pdf(
    task: ResearchTask,
    agent_results: list[AgentResult],
    sources: list[SourceDocument],
    sections: list[str] | None = None,
) -> bytes:
    """Render a styled, multi-page institutional PDF with tables, color-coded tags, and charts."""
    enabled = set(sections) if sections is not None else set(ALL_SECTIONS)
    by_name = {r.agent_name: r for r in agent_results}
    fund = by_name.get("fundamental")
    tech = by_name.get("technical")
    news = by_name.get("news")
    risk = by_name.get("risk")

    fund_data = (fund.output_json or {}).get("data") if fund and fund.status == "ok" else None
    tech_data = (tech.output_json or {}).get("data") if tech and tech.status == "ok" else None
    news_data = (news.output_json or {}).get("data") if news and news.status == "ok" else None
    risk_data = (risk.output_json or {}).get("data") if risk and risk.status == "ok" else None

    company_name = (fund_data or {}).get("company_name") or task.ticker
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    pdf = _ResearchPDF(
        header_left=f"{task.ticker} research report | {task.market} ({task.requested_period})",
        header_right=f"Status: {task.status.upper()}",
    )
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.set_title(_ascii_safe(f"{company_name} ({task.ticker}) Research Report"))
    pdf.add_page()

    # Title Block
    pdf.set_font("Helvetica", "B", 18)
    pdf.set_text_color(15, 23, 42)
    pdf.multi_cell(pdf.epw, 9, _ascii_safe(f"{company_name} ({task.ticker})"), wrapmode="WORD")
    pdf.ln(1)

    _draw_table(
        pdf,
        ["Ticker", "Market", "Period", "Generated", "Status"],
        [[task.ticker, task.market, task.requested_period, generated_at, task.status.upper()]],
        [0.18, 0.14, 0.12, 0.36, 0.20],
    )

    # Provenance Legend
    pdf.set_font("Helvetica", "I", 8.5)
    pdf.set_text_color(71, 85, 105)
    pdf.multi_cell(
        pdf.epw,
        4.5,
        "Tags: [FACT] provider-reported data | [CALCULATED] deterministic formula/rule | [MODEL/AI] ML signal or synthesis",
        wrapmode="WORD",
    )
    pdf.ln(3)

    # Key Metrics Snapshot Table (always helpful on Page 1)
    ta = (tech_data or {}).get("analysis") or {}
    mo = (tech_data or {}).get("momentum") or {}
    sg = (tech_data or {}).get("signals") or {}
    val = (fund_data or {}).get("valuation_ratios") or {}
    dd = (risk_data or {}).get("drawdown") or {}
    vol_pct = (risk_data or {}).get("volatility_annualized_pct") or (sg.get("volatility") or {}).get("annualized_pct")

    _section_heading(pdf, "Key Metrics Snapshot")
    _draw_table(
        pdf,
        ["Metric", "Value", "Tag"],
        [
            ["Last Close", _num(ta.get("last_close")), "[FACT]"],
            ["P/E Ratio", _num(val.get("pe_ratio")), "[FACT]"],
            ["ROE", _pct(val.get("roe")), "[CALCULATED]"],
            ["RSI (14-day)", _num((mo.get("rsi") or {}).get("value")), "[CALCULATED]"],
            ["20-Day Volatility", _num(vol_pct, "%"), "[CALCULATED]"],
            ["Max Drawdown", _num(dd.get("max_drawdown_pct"), "%"), "[CALCULATED]"],
            ["Risk Level", str((risk_data or {}).get("risk_level", "unknown")).upper(), "[CALCULATED]"],
        ],
        [0.42, 0.33, 0.25],
    )

    if "overview" in enabled:
        _section_heading(pdf, "1. Company Overview")
        _draw_table(
            pdf,
            ["Field", "Value", "Tag"],
            [
                ["Company Name", company_name, "[FACT]"],
                ["Ticker / Exchange", f"{task.ticker} ({task.market})", "[FACT]"],
                ["Sector", (fund_data or {}).get("sector") or "Unavailable", "[FACT]"],
                ["Currency", (fund_data or {}).get("currency") or "Unavailable", "[FACT]"],
            ],
            [0.35, 0.45, 0.20],
        )

    if "summary" in enabled:
        _section_heading(pdf, "2. Executive Summary")
        ok_count = sum(1 for r in agent_results if r.status == "ok")
        _tagged_line(
            pdf,
            "MODEL/AI",
            f"Research task #{task.task_id} for {company_name} ({task.ticker}) completed with {ok_count}/4 specialist agents.",
        )
        if fund_data and fund_data.get("summary"):
            _tagged_line(pdf, "CALCULATED", fund_data["summary"])
        if tech_data:
            _tagged_line(
                pdf,
                "CALCULATED",
                f"Technical trend is {ta.get('trend', 'Mixed')} (score {ta.get('score', 0)}/6), RSI(14) at {_num((mo.get('rsi') or {}).get('value'))}.",
            )
        if news_data and news_data.get("summary"):
            _tagged_line(pdf, "CALCULATED", news_data["summary"])
        if risk_data and risk_data.get("summary"):
            _tagged_line(pdf, "CALCULATED", risk_data["summary"])

    if "fundamental" in enabled:
        _section_heading(pdf, "3. Fundamental Analysis")
        if fund_data:
            re_d = fund_data.get("revenue_and_earnings") or {}
            prof = fund_data.get("profitability") or {}
            debt = fund_data.get("debt_and_stability") or {}
            ml_out = fund_data.get("ml_outlook") or {}
            _draw_table(
                pdf,
                ["Metric", "Value", "Tag"],
                [
                    ["Revenue Growth (YoY)", _pct(re_d.get("revenue_growth")), "[CALCULATED]"],
                    ["Earnings Growth (YoY)", _pct(re_d.get("earnings_growth")), "[CALCULATED]"],
                    ["Gross Margin", _pct(prof.get("gross_margin")), "[CALCULATED]"],
                    ["Operating Margin", _pct(prof.get("operating_margin")), "[CALCULATED]"],
                    ["Net Margin", _pct(prof.get("net_margin")), "[CALCULATED]"],
                    ["Return on Equity (ROE)", _pct(val.get("roe")), "[CALCULATED]"],
                    ["Debt-to-Equity", _num(debt.get("debt_to_equity")), "[CALCULATED]"],
                    ["Trailing P/E", _num(val.get("pe_ratio")), "[FACT]"],
                    ["Price / Book (P/B)", _num(val.get("pb_ratio")), "[FACT]"],
                ],
                [0.45, 0.30, 0.25],
            )
            if ml_out.get("available"):
                _tagged_line(
                    pdf,
                    "MODEL/AI",
                    f"ML Earnings Outlook ({ml_out.get('model_name')}): {ml_out.get('prediction')} (confidence {_pct(ml_out.get('growth_probability'))}).",
                )
            peer_buf = _draw_peer_chart(task.ticker, val, fund_data.get("peer_comparison") or [])
            if peer_buf:
                if pdf.get_y() > 210:
                    pdf.add_page()
                pdf.image(peer_buf, x=pdf.l_margin, w=pdf.epw)
                pdf.ln(3)
        else:
            _tagged_line(pdf, "FACT", f"Fundamental analysis unavailable: {(fund.error_message if fund else 'not run')}.")

    if "technical" in enabled:
        _section_heading(pdf, "4. Technical Analysis")
        if tech_data:
            rsi_d = mo.get("rsi") or {}
            macd_d = mo.get("macd") or {}
            vol_d = sg.get("volatility") or {}
            fc = tech_data.get("forecast") or {}
            _draw_table(
                pdf,
                ["Indicator", "Value", "Tag"],
                [
                    [f"Last Close ({ta.get('as_of')})", _num(ta.get("last_close")), "[FACT]"],
                    ["Trend Verdict", f"{ta.get('trend')} (score {ta.get('score')}/6)", "[CALCULATED]"],
                    ["RSI (14-day)", f"{_num(rsi_d.get('value'))} ({rsi_d.get('zone', 'n/a')})", "[CALCULATED]"],
                    ["MACD State", f"{macd_d.get('state', 'n/a')} ({macd_d.get('histogram_trend', 'n/a')})", "[CALCULATED]"],
                    ["20-Day Volatility", f"{_num(vol_d.get('annualized_pct'), '%')} ({vol_d.get('level', 'n/a')})", "[CALCULATED]"],
                    ["Triggered Conditions", f"{sg.get('triggered_count', 0)} of {len(sg.get('conditions') or [])}", "[CALCULATED]"],
                ],
                [0.42, 0.33, 0.25],
            )
            if fc.get("available") and fc.get("points"):
                pts = ", ".join(
                    f"{p['horizon']}: {_num(p['price'])} ({p['change_pct']:+.1f}%)"
                    for p in fc["points"]
                )
                _tagged_line(pdf, "MODEL/AI", f"1W-1M Forecast (can be wrong): {pts}")
        else:
            _tagged_line(pdf, "FACT", f"Technical analysis unavailable: {(tech.error_message if tech else 'not run')}.")

    if "news" in enabled:
        _section_heading(pdf, "5. News & Sentiment Summary")
        if news_data:
            sc = news_data.get("sentiment_counts") or {}
            _draw_table(
                pdf,
                ["Metric", "Value", "Tag"],
                [
                    ["Overall Sentiment", str(news_data.get("overall_sentiment", "unavailable")).upper(), "[CALCULATED]"],
                    ["Articles Analyzed", str(news_data.get("article_count", 0)), "[FACT]"],
                    ["Positive / Neutral / Negative", f"{sc.get('positive', 0)} / {sc.get('neutral', 0)} / {sc.get('negative', 0)}", "[CALCULATED]"],
                ],
                [0.45, 0.30, 0.25],
            )
            for ev in news_data.get("event_highlights") or []:
                _tagged_line(
                    pdf,
                    "FACT",
                    f"Event ({ev.get('event_type')}): {ev.get('headline')} ({ev.get('source_name') or 'Yahoo Finance'}) - {ev.get('investor_relevance')}",
                )
        else:
            _tagged_line(pdf, "FACT", f"News analysis unavailable: {(news.error_message if news else 'not run')}.")

    if "risk" in enabled:
        _section_heading(pdf, "6. Risk Assessment")
        if risk_data:
            _draw_table(
                pdf,
                ["Metric", "Value", "Tag"],
                [
                    ["Composite Risk Score", f"{risk_data.get('risk_score', 0)} / 100 ({str(risk_data.get('risk_level', 'unknown')).upper()})", "[CALCULATED]"],
                    ["Annualized Volatility (20d)", _num(risk_data.get("volatility_annualized_pct"), "%"), "[CALCULATED]"],
                    ["Max Drawdown", f"{_num(dd.get('max_drawdown_pct'), '%')} ({dd.get('peak_date') or 'N/A'} to {dd.get('trough_date') or 'N/A'})", "[CALCULATED]"],
                    ["Current Drawdown", _num(dd.get("current_drawdown_pct"), "%"), "[CALCULATED]"],
                ],
                [0.40, 0.38, 0.22],
            )
            dd_buf = _draw_drawdown_chart(risk_data.get("drawdown_series") or [])
            if dd_buf:
                if pdf.get_y() > 210:
                    pdf.add_page()
                pdf.image(dd_buf, x=pdf.l_margin, w=pdf.epw)
                pdf.ln(3)
            for flag in risk_data.get("risk_flags") or []:
                _tagged_line(pdf, "CALCULATED", f"[{flag.get('severity', '').upper()}] {flag.get('title')}: {flag.get('detail')}")
            scenarios = risk_data.get("scenarios") or []
            if scenarios:
                _draw_table(
                    pdf,
                    ["Scenario", "1-Month Range", "Tag"],
                    [[sc.get("name", ""), sc.get("implied_1m_range_pct", ""), "[MODEL/AI]"] for sc in scenarios],
                    [0.30, 0.45, 0.25],
                )
        else:
            _tagged_line(pdf, "FACT", f"Risk assessment unavailable: {(risk.error_message if risk else 'not run')}.")

    if "conflicts" in enabled:
        _section_heading(pdf, "7. Conflicting Findings")
        conflicts = (risk_data or {}).get("conflicts") or []
        if conflicts:
            for c in conflicts:
                if pdf.get_y() > 255:
                    pdf.add_page()
                pdf.set_fill_color(254, 243, 199)
                pdf.set_draw_color(217, 119, 6)
                pdf.set_text_color(120, 53, 15)
                pdf.set_font("Helvetica", "B", 9)
                pdf.multi_cell(
                    pdf.epw,
                    5.5,
                    _ascii_safe(f"[CALCULATED] {c.get('title')}\n{c.get('detail')}"),
                    border=1,
                    fill=True,
                    wrapmode="WORD",
                )
                pdf.ln(2)
        else:
            _tagged_line(pdf, "CALCULATED", "No cross-agent conflicts detected.")

    if "limitations" in enabled:
        _section_heading(pdf, "8. Data Limitations & Uncertainty")
        _, _, lim_text = compose_markdown_report(task, agent_results, sources, sections=["limitations"])
        for line in lim_text.splitlines():
            clean = line.lstrip("- ").strip()
            if clean:
                _tagged_line(pdf, "CALCULATED", clean)

    if "sources" in enabled:
        _section_heading(pdf, "9. Sources & Timestamps")
        if sources:
            for idx, src in enumerate(sources, start=1):
                if pdf.get_y() > 265:
                    pdf.add_page()
                ts = src.retrieved_at.strftime("%Y-%m-%d %H:%M UTC") if src.retrieved_at else "N/A"
                pdf.set_x(pdf.l_margin)
                pdf.set_font("Helvetica", "B", 8.5)
                pdf.set_text_color(15, 23, 42)
                pdf.multi_cell(
                    pdf.epw,
                    4.5,
                    _ascii_safe(f"[{idx}] ({src.source_type}) {src.title} - retrieved {ts}"),
                    wrapmode="WORD",
                )
                if src.source_url:
                    pdf.set_x(pdf.l_margin + 4)
                    pdf.set_font("Helvetica", "", 8)
                    pdf.set_text_color(29, 78, 216)
                    pdf.multi_cell(
                        pdf.epw - 4,
                        4,
                        _ascii_safe(src.source_url),
                        wrapmode="CHAR",
                    )
                pdf.ln(1.5)
        else:
            _tagged_line(pdf, "FACT", "No external source records persisted for this task.")

    # Boxed Disclaimer
    if pdf.get_y() > 255:
        pdf.add_page()
    pdf.ln(3)
    pdf.set_fill_color(241, 245, 249)
    pdf.set_draw_color(148, 163, 184)
    pdf.set_text_color(51, 65, 85)
    pdf.set_font("Helvetica", "", 8.5)
    pdf.multi_cell(
        pdf.epw,
        5,
        "Disclaimer: This report is generated automatically from historical market data, company filings, and news headlines for educational and research purposes only. It is not financial advice.",
        border=1,
        fill=True,
        wrapmode="WORD",
    )

    return bytes(pdf.output())


def render_report_pdf(markdown_text: str, title: str) -> bytes:
    """Fallback Markdown-to-PDF renderer kept for backward compatibility."""
    pdf = _ResearchPDF(header_left=title, header_right="Research Report")
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.add_page()
    pdf.set_title(_ascii_safe(title))
    width = pdf.epw

    for raw_line in markdown_text.splitlines():
        line = _ascii_safe(raw_line.strip())
        if not line or line == "---":
            pdf.ln(3)
            continue
        pdf.set_x(pdf.l_margin)
        if line.startswith("# "):
            pdf.set_font("Helvetica", "B", 16)
            pdf.multi_cell(width, 8, line[2:], wrapmode="WORD")
            pdf.ln(2)
        elif line.startswith("## "):
            _section_heading(pdf, line[3:])
        elif line.startswith("> "):
            pdf.set_font("Helvetica", "I", 9)
            pdf.multi_cell(width, 5, line[2:].replace("**", ""), wrapmode="WORD")
        else:
            pdf.set_font("Helvetica", "", 9.5)
            pdf.multi_cell(width, 5.5, line.replace("**", ""), wrapmode="WORD")

    return bytes(pdf.output())
