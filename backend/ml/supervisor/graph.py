import io
import tempfile
from typing import TypedDict, Optional, Dict, Any, List
from langgraph.graph import StateGraph, END
from fpdf import FPDF
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from ml.fundamental_analysis.analysis import run_fundamental_analysis
from ml.technical_analysis.analysis import run_technical_analysis
from ml.sentiment_analysis.analysis import run_sentiment_analysis
from ml.risk_analysis.analysis import run_risk_analysis

class SupervisorState(TypedDict):
    ticker: str
    fundamental: Optional[Dict[str, Any]]
    technical: Optional[Dict[str, Any]]
    sentiment: Optional[Dict[str, Any]]
    risk: Optional[Dict[str, Any]]
    errors: List[str]
    final_report: Optional[Dict[str, Any]]

def fundamental_node(state: SupervisorState) -> dict:
    try:
        return {"fundamental": run_fundamental_analysis(state["ticker"])}
    except Exception as e:
        return {"fundamental": None, "errors": state.get("errors", []) + [f"Fundamental Agent: {e}"]}

def technical_node(state: SupervisorState) -> dict:
    try:
        return {"technical": run_technical_analysis(state["ticker"])}
    except Exception as e:
        return {"technical": None, "errors": state.get("errors", []) + [f"Technical Agent: {e}"]}

def sentiment_node(state: SupervisorState) -> dict:
    try:
        return {"sentiment": run_sentiment_analysis(state["ticker"])}
    except Exception as e:
        return {"sentiment": None, "errors": state.get("errors", []) + [f"Sentiment Agent: {e}"]}

def risk_node(state: SupervisorState) -> dict:
    try:
        return {"risk": run_risk_analysis(state["ticker"])}
    except Exception as e:
        return {"risk": None, "errors": state.get("errors", []) + [f"Risk Agent: {e}"]}
def supervisor_synthesis_node(state: SupervisorState) -> dict:
    tk = state["ticker"]
    f, t, s, r = state.get("fundamental"), state.get("technical"), state.get("sentiment"), state.get("risk")

    company_name = (f or t or s or r or {}).get("company_name") or tk
    market = (t or f or r or {}).get("market") or ("Indian (NSE)" if tk.endswith((".NS", ".BO")) else "US")
    currency = (t or f or r or {}).get("currency") or ("₹" if tk.endswith((".NS", ".BO")) else "$")
    sector = (f or r or {}).get("sector") or "Equity"

    agent_cards, detailed_sections = [], []
    bullish_votes = bearish_votes = 0

    if f:
        f_ml = f.get("ml_profitability_assessment") or {}
        f_debt = f.get("debt_and_stability") or {}
        f_val = f.get("valuation_ratios") or {}
        f_prof = f.get("profitability_and_growth") or f.get("profitability_metrics") or f.get("revenue_and_earnings") or {}
        f_tier = f_ml.get("profitability_range", "N/A")
        f_conf = f_ml.get("confidence_pct", 0)
        f_stab = f_debt.get("stability_score", "N/A")
        f_dte = f_debt.get("debt_to_equity_ratio", "N/A")
        f_pe = f_val.get("trailing_pe", "N/A")
        f_roe = f_val.get("roe_pct") or f_prof.get("roe_pct", "N/A")
        f_margin = f_prof.get("net_profit_margin_pct", "N/A")
        f_expl = list((f.get("detailed_explanations") or {}).values())
        if "Highly" in f_tier:
            bullish_votes += 1
        elif "Not / Low" in f_tier:
            bearish_votes += 1
        agent_cards.append({"agent": "Fundamental Analysis Agent", "verdict": f_tier, "confidence_pct": f_conf, "key_metric": f"Stability {f_stab}/100 | ROE {f_roe}% | P/E {f_pe} | D/E {f_dte}", "summary": f_expl[0] if f_expl else ""})
        detailed_sections.append({
            "id": "fundamental", "title": "1. Fundamental Analysis & Balance Sheet Health", "verdict": f"{f_tier} ({f_conf}% ML Confidence)",
            "metrics": [{"label": "Stability Score", "value": f"{f_stab}/100"}, {"label": "Trailing P/E", "value": str(f_pe)}, {"label": "ROE", "value": f"{f_roe}%"}, {"label": "Net Margin", "value": f"{f_margin}%"}, {"label": "Debt-to-Equity", "value": str(f_dte)}],
            "bullets": f_expl,
            "chart_type": "fundamental_trend",
            "chart_data": (f.get("historical_trends") or f.get("financial_trends") or [])[-4:],
        })

    if t:
        t_ml, t_pr, t_ind = t.get("ml_trend_assessment") or {}, t.get("price_summary") or {}, t.get("indicators") or {}
        t_tier, t_conf = t_ml.get("trend_regime", "N/A"), t_ml.get("confidence_pct", 0)
        p1w, p1m = t_pr.get("predicted_1w_price"), t_pr.get("predicted_1m_price")
        t_expl = list((t.get("detailed_explanations") or {}).values())
        if "Upward" in t_tier:
            bullish_votes += 1
        elif "Downward" in t_tier:
            bearish_votes += 1
        agent_cards.append({"agent": "Technical Analysis Agent", "verdict": t_tier, "confidence_pct": t_conf, "key_metric": f"RSI {t_ind.get('rsi_14')} | Strength {t_ml.get('technical_strength_score')}/100 | 1M Target {currency}{p1m}", "summary": t.get("detailed_explanations", {}).get("7_ml_1w_to_1m_trajectory", "")})
        detailed_sections.append({
            "id": "technical", "title": "2. Technical Indicators & 1W–1M ML Trajectory", "verdict": f"{t_tier} ({t_conf}% ML Confidence)",
            "metrics": [{"label": "Latest Close", "value": f"{currency}{t_pr.get('latest_close')}"}, {"label": "1W / 1M Target", "value": f"{currency}{p1w} / {currency}{p1m}"}, {"label": "SMA 20 / 50", "value": f"{currency}{t_ind.get('sma_20')} / {currency}{t_ind.get('sma_50')}"}, {"label": "EMA 12 / 26", "value": f"{currency}{t_ind.get('ema_12')} / {currency}{t_ind.get('ema_26')}"}, {"label": "RSI (14) / MACD", "value": f"{t_ind.get('rsi_14')} / {t_ind.get('macd_line')}"}],
            "bullets": t_expl,
            "chart_type": "technical_forecast",
            "chart_data": (t.get("chart_series") or [])[-55:],
        })
    if s:
        s_ml, s_brk = s.get("ml_sentiment_assessment") or {}, s.get("breakdown") or {}
        s_tier, s_score = s_ml.get("overall_sentiment", "N/A"), s_ml.get("net_sentiment_score", 0)
        s_conf = round(max((s_ml.get("class_probabilities") or {"x": 0}).values()), 2)
        s_expl = list((s.get("detailed_explanations") or {}).values())
        top_arts = [f"[{a['sentiment']} | {a['event_category']}] {a['title']} ({a['publisher']}) - {a['investor_impact']}" for a in (s.get("articles") or [])[:4]]
        if "Positive" in s_tier:
            bullish_votes += 1
        elif "Negative" in s_tier:
            bearish_votes += 1
        agent_cards.append({"agent": "News & Sentiment Agent", "verdict": s_tier, "confidence_pct": s_conf, "key_metric": f"Net Score {s_score:+.1f}/100 | {s.get('total_articles')} Articles | {s_brk.get('dominant_catalyst')}", "summary": s.get("detailed_explanations", {}).get("2_overall_sentiment_verdict", "")})
        detailed_sections.append({
            "id": "sentiment", "title": "3. News Sentiment & Corporate Catalysts", "verdict": f"{s_tier} ({s_score:+.1f}/100)",
            "metrics": [{"label": "Articles Analyzed", "value": str(s.get("total_articles"))}, {"label": "Pos / Neu / Neg", "value": f"{s_brk.get('positive_count')} / {s_brk.get('neutral_count')} / {s_brk.get('negative_count')}"}, {"label": "Dominant Catalyst", "value": str(s_brk.get("dominant_catalyst"))}, {"label": "Consensus Status", "value": str(s_brk.get("consensus_status"))}],
            "bullets": s_expl + top_arts,
            "chart_type": "sentiment_polarity",
            "chart_data": s.get("sentiment_chart") or [],
        })

    if r:
        r_ml, r_m = r.get("ml_risk_assessment") or {}, r.get("risk_metrics") or {}
        r_tier, r_conf = r_ml.get("risk_regime", "N/A"), r_ml.get("confidence_pct", 0)
        r_expl = list((r.get("detailed_explanations") or {}).values())
        scen_bullets = [f"{sc['scenario']}: {currency}{sc['projected_price']} ({sc['return_pct']:+.2f}%) - {sc['assumption']}" for sc in (r.get("scenarios") or [])]
        agent_cards.append({"agent": "Risk & Reliability Agent", "verdict": r_tier, "confidence_pct": r_conf, "key_metric": f"Vol {r_m.get('annualized_volatility_pct')}% | Beta {r_m.get('market_beta')}x | Max DD {r_m.get('max_drawdown_pct')}%", "summary": r.get("detailed_explanations", {}).get("1_historical_volatility", "")})
        detailed_sections.append({
            "id": "risk", "title": "4. Quantitative Risk & 60-Day Scenario Stress Analysis", "verdict": f"{r_tier} ({r_conf}% ML Confidence)",
            "metrics": [{"label": "Risk Score", "value": f"{r_ml.get('composite_risk_score')}/100"}, {"label": "Annual Volatility", "value": f"{r_m.get('annualized_volatility_pct')}%"}, {"label": "Market Beta", "value": f"{r_m.get('market_beta')}x"}, {"label": "Max Drawdown", "value": f"{r_m.get('max_drawdown_pct')}%"}, {"label": "95% VaR / CVaR", "value": f"{r_m.get('daily_var_95_pct')}% / {r_m.get('daily_cvar_95_pct')}%"}, {"label": "Sharpe / Sortino", "value": f"{r_m.get('sharpe_ratio')} / {r_m.get('sortino_ratio')}"}],
            "bullets": r_expl + scen_bullets,
            "chart_type": "risk_scenarios",
            "chart_data": r.get("scenario_chart_series") or [],
        })

    conflicts = (r or {}).get("cross_agent_audit", {}).get("conflicts", [])
    warnings = (r or {}).get("cross_agent_audit", {}).get("data_warnings", [])
    consensus_stance = "Constructive / Bullish Alignment" if (bullish_votes >= 2 and bearish_votes == 0) else ("Cautious / Bearish Alignment" if (bearish_votes >= 2 and bullish_votes == 0) else ("Divergent Signals (Cross-Agent Conflict)" if (conflicts or (bullish_votes > 0 and bearish_votes > 0)) else "Neutral / Balanced Outlook"))

    exec_summary = (
        f"LangGraph Supervisor synthesized {len(agent_cards)} specialist agents for {company_name} ({tk}, {sector} | {market}). "
        f"Combined multi-agent stance is '{consensus_stance}' ({bullish_votes} Bullish vs. {bearish_votes} Bearish votes). "
        + (f"Cross-Agent Conflict Audit flagged: {conflicts[0]} " if conflicts else "No directional contradictions were detected across Fundamental, Technical, and Sentiment agents. ")
        + (f"Risk regime is '{r['ml_risk_assessment']['risk_regime']}' with {r['risk_metrics']['annualized_volatility_pct']}% annualized volatility and {r['risk_metrics']['max_drawdown_pct']}% max drawdown." if r else "")
    )

    return {"final_report": {"ticker": tk, "company_name": company_name, "market": market, "sector": sector, "currency": currency, "consensus_stance": consensus_stance, "agents_completed": len(agent_cards), "executive_summary": exec_summary, "agent_cards": agent_cards, "detailed_sections": detailed_sections, "conflicts": conflicts, "warnings": warnings, "errors": state.get("errors", []), "disclaimer": "This synthesized multi-agent research report is for informational and educational research purposes only and does not constitute regulated investment advice.", "raw_agents": {"fundamental": f, "technical": t, "sentiment": s, "risk": r}}}

workflow = StateGraph(SupervisorState)
for nm, fn in [("fundamental_agent", fundamental_node), ("technical_agent", technical_node), ("sentiment_agent", sentiment_node), ("risk_agent", risk_node), ("supervisor_synthesis", supervisor_synthesis_node)]:
    workflow.add_node(nm, fn)
workflow.set_entry_point("fundamental_agent")
workflow.add_edge("fundamental_agent", "technical_agent")
workflow.add_edge("technical_agent", "sentiment_agent")
workflow.add_edge("sentiment_agent", "risk_agent")
workflow.add_edge("risk_agent", "supervisor_synthesis")
workflow.add_edge("supervisor_synthesis", END)
supervisor_graph = workflow.compile()

def run_langgraph_supervisor(ticker: str) -> dict:
    return supervisor_graph.invoke({"ticker": ticker.strip().upper(), "fundamental": None, "technical": None, "sentiment": None, "risk": None, "errors": [], "final_report": None})["final_report"]
def answer_stock_question(question: str, report: dict) -> dict:
    q = question.strip().lower()
    tk, cname, cur = report.get("ticker", ""), report.get("company_name", ""), report.get("currency", "$")
    raw = report.get("raw_agents") or {}
    f, t, s, r = raw.get("fundamental"), raw.get("technical"), raw.get("sentiment"), raw.get("risk")
    sections, sources_used = [], []

    if f and any(k in q for k in ("profit", "margin", "roe", "debt", "valuation", "pe", "fundamental", "balance", "growth")):
        sources_used.append("Fundamental Analysis Agent")
        sections.append(f"[Fundamental Agent] {cname} is '{f['ml_profitability_assessment']['profitability_range']}' ({f['ml_profitability_assessment']['confidence_pct']}% conf.), Stability {f['debt_and_stability']['stability_score']}/100, D/E {f['debt_and_stability']['debt_to_equity_ratio']}.")
    if t and any(k in q for k in ("trend", "price", "target", "forecast", "week", "month", "rsi", "macd", "sma", "ema", "technical", "chart")):
        sources_used.append("Technical Analysis Agent")
        sections.append(f"[Technical Agent] Close {cur}{t['price_summary']['latest_close']}, Regime '{t['ml_trend_assessment']['trend_regime']}', RSI {t['indicators']['rsi_14']}, 1W Target {cur}{t['price_summary']['predicted_1w_price']}, 1M Target {cur}{t['price_summary']['predicted_1m_price']}.")
    if s and any(k in q for k in ("news", "sentiment", "headline", "catalyst", "earning", "merger", "regulatory")):
        sources_used.append("News & Sentiment Agent")
        sections.append(f"[News & Sentiment Agent] {s['ml_sentiment_assessment']['overall_sentiment']} (Net Score {s['ml_sentiment_assessment']['net_sentiment_score']:+.1f}/100 across {s['total_articles']} articles, Catalyst: {s['breakdown']['dominant_catalyst']}).")
    if r and any(k in q for k in ("risk", "volatil", "drawdown", "beta", "var", "sharpe", "scenario", "conflict", "worry", "safe")):
        sources_used.append("Risk & Reliability Agent")
        sections.append(f"[Risk Agent] {r['ml_risk_assessment']['risk_regime']}, Volatility {r['risk_metrics']['annualized_volatility_pct']}%, Beta {r['risk_metrics']['market_beta']}x, Max Drawdown {r['risk_metrics']['max_drawdown_pct']}%.")
    if not sections:
        for card in report.get("agent_cards", []):
            sources_used.append(card["agent"])
            sections.append(f"[{card['agent']}] {card['verdict']} ({card['confidence_pct']}% Conf.) - {card['key_metric']}.")
    if report.get("conflicts"):
        sections.append(f"[Supervisor Conflict Note] {report['conflicts'][0]}")
    return {"ticker": tk, "question": question, "answer": "\n\n".join(sections), "agents_consulted": sources_used}

def _ascii_safe(text: str) -> str:
    return str(text).replace("₹", "INR ").replace("—", "-").replace("–", "-").replace("’", "'").replace("“", '"').replace("”", '"').replace("·", "|").encode("latin-1", "replace").decode("latin-1")

def _render_section_chart_png(sec: dict) -> Optional[str]:
    ctype, cdata = sec.get("chart_type"), sec.get("chart_data") or []
    if not cdata:
        return None
    fig, ax = plt.subplots(figsize=(7.2, 2.3), dpi=130)
    if ctype == "technical_forecast":
        xs = range(len(cdata))
        ax.plot(xs, [d.get("close") for d in cdata], label="Close", color="#17345D", lw=1.8)
        ax.plot(xs, [d.get("sma20") for d in cdata], label="SMA 20", color="#2167E8", lw=1.2)
        ax.plot(xs, [d.get("predictedPrice") for d in cdata], label="1W-1M ML Forecast", color="#DC2626", ls="--", lw=2)
        ax.set_title("Historical Price & 1W-1M ML Predicted Trajectory", fontsize=9.5, fontweight="bold")
        ax.legend(fontsize=7.5)
    elif ctype == "sentiment_polarity":
        names = [d.get("name", "") for d in cdata]
        vals = [d.get("count", 0) for d in cdata]
        ax.bar(names, vals, color=["#16845B", "#D97706", "#DC4C55"])
        ax.set_title("News Sentiment Polarity Distribution", fontsize=9.5, fontweight="bold")
    elif ctype == "risk_scenarios":
        xs = range(len(cdata))
        ax.plot(xs, [d.get("upturn") for d in cdata], label="Upturn (Bull)", color="#16845B", lw=1.8)
        ax.plot(xs, [d.get("oscillating") for d in cdata], label="Oscillating", color="#D97706", ls="--", lw=1.5)
        ax.plot(xs, [d.get("downturn") for d in cdata], label="Downturn (Bear)", color="#DC4C55", lw=1.8)
        ax.set_title("60-Day Alternative Price Scenarios", fontsize=9.5, fontweight="bold")
        ax.legend(fontsize=7.5)
    else:
        plt.close(fig)
        return None
    ax.grid(True, linestyle=":", alpha=0.5)
    plt.tight_layout()
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".png")
    fig.savefig(tmp.name, format="png")
    plt.close(fig)
    return tmp.name

def generate_report_pdf_bytes(report: dict) -> bytes:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=14)
    pdf.add_page()
    pdf.set_fill_color(23, 52, 93)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 11, _ascii_safe(f"  MULTI-AGENT EQUITY RESEARCH DOSSIER: {report.get('company_name')} ({report.get('ticker')})"), ln=True, fill=True)
    pdf.set_text_color(30, 41, 59)
    pdf.set_font("Helvetica", "", 9.5)
    pdf.cell(0, 7, _ascii_safe(f"Market: {report.get('market')} | Sector: {report.get('sector')} | Consensus: {report.get('consensus_stance')}"), ln=True)
    pdf.ln(2)
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(33, 103, 232)
    pdf.cell(0, 6, "EXECUTIVE SUPERVISOR SYNTHESIS", ln=True)
    pdf.set_text_color(30, 41, 59)
    pdf.set_font("Helvetica", "", 9.5)
    pdf.set_x(pdf.l_margin); pdf.multi_cell(pdf.epw, 5.2, _ascii_safe(report.get("executive_summary", "")))
    pdf.ln(3)

    for sec in report.get("detailed_sections", []):
        pdf.set_fill_color(234, 242, 255)
        pdf.set_text_color(23, 52, 93)
        pdf.set_font("Helvetica", "B", 10.5)
        pdf.cell(0, 7, _ascii_safe(f" {sec['title']}  --  {sec['verdict']}"), ln=True, fill=True)
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.set_text_color(71, 85, 105)
        pdf.set_x(pdf.l_margin); pdf.multi_cell(pdf.epw, 5, _ascii_safe("  |  ".join(f"{m['label']}: {m['value']}" for m in sec.get("metrics", []))))
        chart_path = _render_section_chart_png(sec)
        if chart_path:
            pdf.set_x(pdf.l_margin); pdf.image(chart_path, x=pdf.l_margin, w=180); pdf.ln(2)
        pdf.set_font("Helvetica", "", 8.8)
        pdf.set_text_color(30, 41, 59)
        for b in sec.get("bullets", []):
            pdf.set_x(pdf.l_margin); pdf.multi_cell(pdf.epw, 4.8, _ascii_safe(f"  - {b}"))
        pdf.ln(3)

    pdf.set_font("Helvetica", "I", 8.2)
    pdf.set_text_color(100, 116, 139)
    pdf.set_x(pdf.l_margin); pdf.multi_cell(pdf.epw, 4.5, _ascii_safe(f"Disclaimer: {report.get('disclaimer', '')}"))
    return bytes(pdf.output())
import os, tempfile
from fpdf import FPDF
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg

def _render_section_chart_png(sec: dict):
    ctype, cdata = sec.get("chart_type"), sec.get("chart_data") or []
    if not cdata:
        return None
    fig = Figure(figsize=(7.2, 2.2), dpi=130)
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    if ctype == "technical_forecast":
        xs = list(range(len(cdata)))
        ax.plot(xs, [d.get("close") for d in cdata], label="Close", color="#17345D", lw=1.8)
        ax.plot(xs, [d.get("sma20") for d in cdata], label="SMA 20", color="#2167E8", lw=1.2)
        ax.plot(xs, [d.get("predictedPrice") for d in cdata], label="1W-1M ML Forecast", color="#DC2626", ls="--", lw=2)
        ax.set_title("Historical Price & 1W-1M ML Predicted Trajectory", fontsize=9.5, fontweight="bold")
        ax.legend(fontsize=7.5)
    elif ctype == "sentiment_polarity":
        ax.bar([d.get("name", "") for d in cdata], [d.get("count", 0) for d in cdata], color=["#16845B", "#D97706", "#DC4C55"])
        ax.set_title("News Sentiment Polarity Distribution", fontsize=9.5, fontweight="bold")
    elif ctype == "risk_scenarios":
        xs = list(range(len(cdata)))
        ax.plot(xs, [d.get("upturn") for d in cdata], label="Upturn (Bull)", color="#16845B", lw=1.8)
        ax.plot(xs, [d.get("oscillating") for d in cdata], label="Oscillating", color="#D97706", ls="--", lw=1.5)
        ax.plot(xs, [d.get("downturn") for d in cdata], label="Downturn (Bear)", color="#DC4C55", lw=1.8)
        ax.set_title("60-Day Alternative Price Scenarios", fontsize=9.5, fontweight="bold")
        ax.legend(fontsize=7.5)
    else:
        return None
    ax.grid(True, linestyle=":", alpha=0.5)
    fig.tight_layout()
    fd, path = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    fig.savefig(path, format="png")
    return path


