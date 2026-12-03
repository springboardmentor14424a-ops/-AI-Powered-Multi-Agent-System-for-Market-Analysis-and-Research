"""
LangGraph Supervisor Agent.
Orchestrates the specialized multi-agent graph (Fundamental, Technical, News & Sentiment, Risk)
using LangGraph's StateGraph engine, detects and resolves conflicting signals, computes a
risk-adjusted conviction score, and synthesizes an institutional investment research memo.
"""

from typing import TypedDict, List, Dict, Any, Optional
from datetime import datetime, timezone, timedelta
import math
import logging

from langgraph.graph import StateGraph, START, END

from app.schemas.agent_schemas import (
    FundamentalAnalysisResponse,
    TechnicalAnalysisResponse,
    NewsSentimentResponse,
    RiskAnalysisResponse,
    SupervisorTraceStep,
    WeeklyForecastPoint,
    WeeklyPredictionSummary,
    MultiAgentSummaryResponse,
)
from app.services.agents.fundamental_agent import run_fundamental_analysis
from app.services.agents.technical_agent import run_technical_analysis
from app.services.agents.news_agent import run_news_sentiment_analysis
from app.services.agents.risk_agent import run_risk_analysis
from app.services.stock_service import get_stock_history
from app.services.ml_service import ml_service
from app.services.gemini_service import generate_gemini_content

logger = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class SupervisorGraphState(TypedDict):
    symbol: str
    next_worker: str
    completed_workers: List[str]
    execution_trace: List[Dict[str, Any]]
    fundamental: Optional[FundamentalAnalysisResponse]
    technical: Optional[TechnicalAnalysisResponse]
    news_sentiment: Optional[NewsSentimentResponse]
    risk: Optional[RiskAnalysisResponse]
    detected_conflicts: List[str]
    conflict_resolutions: List[str]
    composite_score: float
    risk_adjusted_conviction: float
    composite_verdict: str
    weekly_prediction: Optional[WeeklyPredictionSummary]
    investment_memo: str
    executive_summary: str


# =====================================================================
# LangGraph Nodes
# =====================================================================

def supervisor_router_node(state: SupervisorGraphState) -> Dict[str, Any]:
    """
    Supervisor routing node: dynamically decides which specialized agent
    runs next or advances to consensus synthesis once all workers finish.
    """
    completed = list(state.get("completed_workers", []))
    trace = list(state.get("execution_trace", []))
    step_num = len(trace) + 1
    symbol = state["symbol"]

    ordered_workers = [
        ("fundamental_agent", "Evaluating corporate balance sheet, ratios, and earnings power"),
        ("technical_agent", "Analyzing SMA/EMA crossovers, RSI(14), MACD, and momentum signals"),
        ("news_agent", "Gathering live headlines and scoring market sentiment"),
        ("risk_agent", "Measuring volatility, SPY beta, drawdown, and portfolio risk tier"),
    ]

    for worker_name, mission in ordered_workers:
        if worker_name not in completed:
            trace.append({
                "step": step_num,
                "node": "supervisor",
                "role": "LangGraph Supervisor",
                "decision": f"Dispatching '{worker_name}' for {symbol}: {mission}.",
                "timestamp": _now_iso(),
            })
            return {
                "next_worker": worker_name,
                "execution_trace": trace,
            }

    # All worker agents have reported back
    trace.append({
        "step": step_num,
        "node": "supervisor",
        "role": "LangGraph Supervisor",
        "decision": "All 4 specialized agents completed. Routing to 'consensus_synthesizer' for conflict resolution and memo synthesis.",
        "timestamp": _now_iso(),
    })
    return {
        "next_worker": "consensus_synthesizer",
        "execution_trace": trace,
    }


def fundamental_worker_node(state: SupervisorGraphState) -> Dict[str, Any]:
    symbol = state["symbol"]
    result = run_fundamental_analysis(symbol)
    completed = list(state.get("completed_workers", [])) + ["fundamental_agent"]
    trace = list(state.get("execution_trace", []))
    trace.append({
        "step": len(trace) + 1,
        "node": "fundamental_agent",
        "role": "Fundamental Analysis Agent",
        "decision": (
            f"Completed with Health Score {result.financial_health_score:.1f}/100 "
            f"({len(result.strengths)} strengths, {len(result.weaknesses)} weaknesses)."
        ),
        "timestamp": _now_iso(),
    })
    return {
        "fundamental": result,
        "completed_workers": completed,
        "execution_trace": trace,
    }


def technical_worker_node(state: SupervisorGraphState) -> Dict[str, Any]:
    symbol = state["symbol"]
    result = run_technical_analysis(symbol)
    completed = list(state.get("completed_workers", [])) + ["technical_agent"]
    trace = list(state.get("execution_trace", []))
    trace.append({
        "step": len(trace) + 1,
        "node": "technical_agent",
        "role": "Technical Analysis Agent",
        "decision": (
            f"Completed with posture '{result.overall_signal}' "
            f"(Score: {result.signal_score:+.0f}, {len(result.bullish_signals)} bullish vs {len(result.bearish_signals)} bearish signals)."
        ),
        "timestamp": _now_iso(),
    })
    return {
        "technical": result,
        "completed_workers": completed,
        "execution_trace": trace,
    }


def news_worker_node(state: SupervisorGraphState) -> Dict[str, Any]:
    symbol = state["symbol"]
    result = run_news_sentiment_analysis(symbol)
    completed = list(state.get("completed_workers", [])) + ["news_agent"]
    trace = list(state.get("execution_trace", []))
    trace.append({
        "step": len(trace) + 1,
        "node": "news_agent",
        "role": "News & Sentiment Agent",
        "decision": (
            f"Completed across {len(result.articles)} articles: Overall sentiment "
            f"'{result.overall_sentiment}' (Score: {result.overall_score:+.2f})."
        ),
        "timestamp": _now_iso(),
    })
    return {
        "news_sentiment": result,
        "completed_workers": completed,
        "execution_trace": trace,
    }


def risk_worker_node(state: SupervisorGraphState) -> Dict[str, Any]:
    symbol = state["symbol"]
    result = run_risk_analysis(symbol)
    completed = list(state.get("completed_workers", [])) + ["risk_agent"]
    trace = list(state.get("execution_trace", []))
    trace.append({
        "step": len(trace) + 1,
        "node": "risk_agent",
        "role": "Risk Analysis Agent",
        "decision": (
            f"Completed with '{result.risk_level} Risk' classification "
            f"(Score: {result.risk_score:.0f}/100, Vol: {result.volatility_annualized:.1f}%, Max DD: {result.max_drawdown:.1f}%)."
        ),
        "timestamp": _now_iso(),
    })
    return {
        "risk": result,
        "completed_workers": completed,
        "execution_trace": trace,
    }


def _compute_weekly_prediction(
    symbol: str,
    fundamental: FundamentalAnalysisResponse,
    technical: TechnicalAnalysisResponse,
    news: NewsSentimentResponse,
    risk: RiskAnalysisResponse,
    risk_adjusted_conviction: float,
) -> WeeklyPredictionSummary:
    """
    Computes a 1-week (5-trading-day) future price trajectory by blending:
    - Trained ML 5-day return regressor output (ml_service.analyze_technical)
    - LangGraph cross-agent consensus tilt (Technical + Fundamental + Sentiment)
    - Empirical daily return volatility for an expanding 80% confidence band cone.
    """
    history = get_stock_history(symbol, period="3mo", interval="1d")
    recent_bars = [b for b in history[-10:] if b.get("close") is not None]

    if recent_bars:
        current_price = float(recent_bars[-1]["close"])
        last_date_str = str(recent_bars[-1]["date"])[:10]
    else:
        current_price = float(technical.current_price)
        last_date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    try:
        last_dt = datetime.strptime(last_date_str, "%Y-%m-%d")
    except ValueError:
        last_dt = datetime.now(timezone.utc).replace(tzinfo=None)

    # ML 5-day forward return prediction
    ml_5d_return_pct = 0.0
    ml_up_prob = 0.5
    if getattr(ml_service, "loaded", False):
        try:
            ml_tech = ml_service.analyze_technical(symbol, history)
            ml_5d_return_pct = float(ml_tech.get("expected_forward_5d_return", 0.0))
            ml_up_prob = float(ml_tech.get("up_probability", 0.5))
        except Exception as e:
            logger.warning(f"ML 5d return fallback for {symbol}: {e}")

    # Multi-agent consensus tilt for 1-week horizon (%)
    tech_tilt = (technical.signal_score / 100.0) * 1.5
    fund_tilt = ((fundamental.financial_health_score - 50.0) / 50.0) * 0.8
    news_tilt = news.overall_score * 0.7
    agent_tilt_pct = tech_tilt + fund_tilt + news_tilt

    # Blend 60% trained ML 5-day regressor + 40% LangGraph agent consensus (capped to realistic 1W band)
    expected_change_pct = round(
        max(-12.0, min(12.0, 0.60 * ml_5d_return_pct + 0.40 * agent_tilt_pct)),
        2,
    )

    predicted_price_1w = round(current_price * (1.0 + expected_change_pct / 100.0), 2)

    if expected_change_pct >= 0.4:
        direction = "Bullish"
    elif expected_change_pct <= -0.4:
        direction = "Bearish"
    else:
        direction = "Neutral"

    daily_vol = max(0.005, (risk.standard_deviation_daily or 1.5) / 100.0)

    forecast_series: List[WeeklyForecastPoint] = []
    # Historical recent 10 trading sessions
    for idx, bar in enumerate(recent_bars):
        is_bridge = idx == len(recent_bars) - 1
        c_price = round(float(bar["close"]), 2)
        forecast_series.append(
            WeeklyForecastPoint(
                date=str(bar["date"])[:10],
                type="historical",
                actual_price=c_price,
                predicted_price=c_price if is_bridge else None,
                upper_band=c_price if is_bridge else None,
                lower_band=c_price if is_bridge else None,
            )
        )

    # Next 5 trading days (1-week forward trajectory, skipping weekends)
    future_dates: List[datetime] = []
    cursor = last_dt
    while len(future_dates) < 5:
        cursor = cursor + timedelta(days=1)
        if cursor.weekday() < 5:
            future_dates.append(cursor)

    final_low = current_price
    final_high = current_price
    for step_idx, f_dt in enumerate(future_dates, start=1):
        progress = step_idx / 5.0
        # Slight S-curve smoothing for realistic multi-day drift
        drift_pct = (expected_change_pct / 100.0) * progress
        pred_p = round(current_price * (1.0 + drift_pct), 2)
        sigma_cone = daily_vol * math.sqrt(step_idx) * 1.28  # 80% confidence interval
        up_p = round(pred_p * (1.0 + sigma_cone), 2)
        low_p = round(max(0.01, pred_p * (1.0 - sigma_cone)), 2)

        forecast_series.append(
            WeeklyForecastPoint(
                date=f_dt.strftime("%Y-%m-%d"),
                type="forecast",
                actual_price=None,
                predicted_price=pred_p,
                upper_band=up_p,
                lower_band=low_p,
            )
        )
        if step_idx == 5:
            final_low = low_p
            final_high = up_p

    confidence_pct = round(max(35.0, min(92.0, 0.5 * risk_adjusted_conviction + 0.5 * (ml_up_prob * 100.0 if expected_change_pct >= 0 else (1.0 - ml_up_prob) * 100.0))), 1)

    return WeeklyPredictionSummary(
        current_price=round(current_price, 2),
        predicted_price_1w=predicted_price_1w,
        expected_change_pct=expected_change_pct,
        expected_range_low=final_low,
        expected_range_high=final_high,
        direction=direction,
        confidence_pct=confidence_pct,
        methodology="60% Gradient Boosted 5-Day Return Regressor + 40% LangGraph Multi-Agent Consensus + 80% Volatility Cone",
        forecast_series=forecast_series,
    )


def consensus_synthesizer_node(state: SupervisorGraphState) -> Dict[str, Any]:
    """
    Resolves cross-agent conflicts (e.g. Fundamental vs Technical divergence,
    Bullish setup vs High Volatility/Valuation), computes Risk-Adjusted Conviction,
    and compiles the final institutional investment research memo.
    """
    symbol = state["symbol"]
    fundamental = state["fundamental"]
    technical = state["technical"]
    news = state["news_sentiment"]
    risk = state["risk"]
    trace = list(state.get("execution_trace", []))

    assert fundamental is not None
    assert technical is not None
    assert news is not None
    assert risk is not None

    # Normalized 0..100 component scores
    f_score = fundamental.financial_health_score
    t_score = (technical.signal_score + 100.0) / 2.0
    n_score = (news.overall_score + 1.0) * 50.0
    r_safety = max(0.0, 100.0 - risk.risk_score)

    # Composite Score
    composite_score = round(
        0.35 * f_score +
        0.30 * t_score +
        0.15 * n_score +
        0.20 * r_safety,
        1,
    )

    # Conflict Detection & Supervisor Resolution
    conflicts: List[str] = []
    resolutions: List[str] = []
    conviction_penalty = 0.0

    # 1. Fundamental vs Technical Divergence
    if f_score >= 65.0 and technical.signal_score <= -15.0:
        conflicts.append(
            f"Fundamental vs. Technical Divergence: Strong fundamentals ({f_score:.0f}/100) contrast with bearish technical posture ({technical.overall_signal}, {technical.signal_score:+.0f})."
        )
        resolutions.append(
            "Supervisor Resolution: Prioritize intrinsic quality for long-horizon investors, but stage entries gradually (dollar-cost average) until price reclaims key short-term moving averages."
        )
        conviction_penalty += 7.0
    elif f_score < 45.0 and technical.signal_score >= 25.0:
        conflicts.append(
            f"Momentum vs. Quality Divergence: Bullish technical trend ({technical.overall_signal}) is unsupported by weak balance sheet fundamentals ({f_score:.0f}/100)."
        )
        resolutions.append(
            "Supervisor Resolution: Treat rally as tactical/momentum-driven rather than structural; apply strict trailing stop-losses."
        )
        conviction_penalty += 9.0

    # 2. Valuation vs Profitability Conflict
    pe = fundamental.ratios.pe_ratio
    if pe is not None and pe > 32.0 and f_score >= 65.0:
        conflicts.append(
            f"Quality vs. Valuation Tension: High profitability (Health {f_score:.0f}/100) coincides with an elevated P/E multiple ({pe:.1f}x)."
        )
        resolutions.append(
            "Supervisor Resolution: High valuation reduces margin of safety; demand earnings beats or pullback entries rather than chasing overbought RSI levels."
        )
        conviction_penalty += 4.0

    # 3. Sentiment vs Fundamentals Conflict
    if f_score >= 60.0 and news.overall_score <= -0.15:
        conflicts.append(
            f"Headline vs. Balance Sheet Conflict: Negative media sentiment ({news.overall_score:+.2f}) diverges from solid underlying financials."
        )
        resolutions.append(
            "Supervisor Resolution: Verify whether negative news catalysts reflect temporary headline noise or structural earnings impairment before scaling position."
        )
        conviction_penalty += 5.0
    elif f_score < 50.0 and news.overall_score >= 0.2:
        conflicts.append(
            f"Optimistic Media vs. Fundamental Headwinds: Positive news narrative ({news.overall_score:+.2f}) masks fragile financial metrics."
        )
        resolutions.append(
            "Supervisor Resolution: Discount headline optimism until cash flow and balance sheet ratios confirm operational turnaround."
        )
        conviction_penalty += 5.0

    # 4. Technical Bullishness vs High Volatility/Risk
    if technical.signal_score >= 20.0 and risk.risk_level == "High":
        conflicts.append(
            f"Trend vs. Volatility Risk: Bullish technical signals occur amidst High Risk ({risk.volatility_annualized:.1f}% annualized volatility, {risk.max_drawdown:.1f}% max drawdown)."
        )
        resolutions.append(
            "Supervisor Resolution: Cap single-position portfolio weight and widen risk bands to absorb heightened price swings."
        )
        conviction_penalty += 8.0

    if not conflicts:
        conflicts.append("No major cross-agent signal contradictions detected; fundamental, technical, sentiment, and risk regimes are broadly aligned.")
        resolutions.append(
            "Supervisor Resolution: Maintain unified thesis weighting across all four agent signals with standard portfolio risk controls."
        )

    # Risk-Adjusted Conviction Score (0..100)
    # Reflects signal alignment minus uncertainty/conflict penalties and risk drag
    alignment_bonus = 5.0 if len(conflicts) == 1 and "No major cross-agent" in conflicts[0] else 0.0
    risk_drag = risk.risk_score * 0.15
    risk_adjusted_conviction = round(
        max(5.0, min(95.0, composite_score + alignment_bonus - conviction_penalty - (risk_drag - 5.0))),
        1,
    )

    if composite_score >= 75.0:
        composite_verdict = "Bullish Outperform"
    elif composite_score >= 60.0:
        composite_verdict = "Moderate Buy"
    elif composite_score >= 45.0:
        composite_verdict = "Neutral Hold"
    elif composite_score >= 30.0:
        composite_verdict = "Underperform / Cautious"
    else:
        composite_verdict = "Bearish Sell"

    # Compute 1-Week (5 Trading Days) Future Price Prediction
    weekly_prediction = _compute_weekly_prediction(
        symbol=symbol,
        fundamental=fundamental,
        technical=technical,
        news=news,
        risk=risk,
        risk_adjusted_conviction=risk_adjusted_conviction,
    )

    # Build Institutional Research Memo (via Gemini if available, else rich structured memo)
    memo_prompt = f"""
You are the LangGraph Supervisor Agent (Chief Investment Officer) compiling an institutional investment research memo for {symbol} ({fundamental.company_name}).

Synthesize the following verified multi-agent reports:
1. Fundamental Agent: Health Score {f_score:.1f}/100 | Price: ${fundamental.current_price} | P/E: {pe} | ROE: {fundamental.ratios.roe}% | Net Margin: {fundamental.ratios.net_profit_margin}% | D/E: {fundamental.ratios.debt_to_equity}
   Strengths: {fundamental.strengths}
   Weaknesses: {fundamental.weaknesses}
2. Technical Agent: {technical.overall_signal} (Score: {technical.signal_score:+.0f}) | RSI(14): {technical.indicators.rsi_14} | MACD Hist: {technical.indicators.macd_hist}
   Bullish: {technical.bullish_signals}
   Bearish: {technical.bearish_signals}
3. News & Sentiment Agent: {news.overall_sentiment} ({news.overall_score:+.2f}) across {len(news.articles)} articles ({news.positive_count} pos, {news.negative_count} neg).
4. Risk Agent: {risk.risk_level} Risk (Score: {risk.risk_score:.0f}/100) | Annualized Vol: {risk.volatility_annualized}% | Beta: {risk.beta} | Max Drawdown: {risk.max_drawdown}%

Detected Signal Conflicts: {conflicts}
Supervisor Resolutions: {resolutions}

Composite Verdict: {composite_verdict} ({composite_score}/100)
Risk-Adjusted Conviction Score: {risk_adjusted_conviction}/100

Format a crisp, authoritative Markdown Investment Memo with:
- Executive Thesis & Rating
- Cross-Agent Conflict & Consensus Analysis
- Strategic Action Plan & Risk Management Guidelines
"""
    ai_memo = generate_gemini_content(
        prompt=memo_prompt,
        system_instruction="You are an institutional LangGraph Supervisor CIO writing an investment committee research memo.",
    )

    if not ai_memo:
        conflict_lines = "\n".join(f"- **Conflict:** {c}" for c in conflicts)
        res_lines = "\n".join(f"- **Resolution:** {r}" for r in resolutions)
        ai_memo = f"""### Institutional Research Memo: {fundamental.company_name or symbol} ({symbol})

**Composite Verdict:** {composite_verdict} ({composite_score:.1f}/100) | **Risk-Adjusted Conviction:** {risk_adjusted_conviction:.1f}/100

#### 1. Multi-Agent Consensus Summary
- **Fundamental Posture:** Health Score **{f_score:.1f}/100** — {fundamental.financial_health_summary}
- **Technical Posture:** **{technical.overall_signal}** (Signal Score: {technical.signal_score:+.0f}) — RSI(14) at {f'{technical.indicators.rsi_14:.1f}' if technical.indicators.rsi_14 is not None else 'N/A'}.
- **News & Sentiment:** **{news.overall_sentiment}** ({news.overall_score:+.2f}) across {len(news.articles)} live financial articles.
- **Risk Profile:** **{risk.risk_level} Risk** (Volatility: {risk.volatility_annualized:.1f}%, Beta: {f'{risk.beta:.2f}x' if risk.beta is not None else 'N/A'}, Max Drawdown: {risk.max_drawdown:.1f}%).

#### 2. Conflict Detection & Supervisor Resolution
{conflict_lines}
{res_lines}

#### 3. Strategic Portfolio Guidance
Position sizing should reflect the **{risk_adjusted_conviction:.1f}/100** risk-adjusted conviction score and **{risk.risk_level}** volatility regime. Monitor upcoming earnings releases, moving average support levels, and shifting news sentiment catalysts.
"""

    exec_summary = (
        f"LangGraph Supervisor consensus for {symbol}: '{composite_verdict}' "
        f"(Composite Score: {composite_score:.1f}/100, Risk-Adjusted Conviction: {risk_adjusted_conviction:.1f}/100). "
        f"Fundamentals scored {f_score:.0f}/100 paired with a '{technical.overall_signal}' technical signal, "
        f"{news.overall_sentiment.lower()} media sentiment ({news.overall_score:+.2f}), and {risk.risk_level} market risk "
        f"({risk.volatility_annualized:.1f}% annualized volatility)."
    )

    trace.append({
        "step": len(trace) + 1,
        "node": "consensus_synthesizer",
        "role": "LangGraph Consensus Layer",
        "decision": (
            f"Resolved {len(conflicts)} signal check(s); assigned verdict '{composite_verdict}' "
            f"with Risk-Adjusted Conviction {risk_adjusted_conviction:.1f}/100 and 1-Week target "
            f"${weekly_prediction.predicted_price_1w:.2f} ({weekly_prediction.expected_change_pct:+.2f}%)."
        ),
        "timestamp": _now_iso(),
    })

    return {
        "detected_conflicts": conflicts,
        "conflict_resolutions": resolutions,
        "composite_score": composite_score,
        "risk_adjusted_conviction": risk_adjusted_conviction,
        "composite_verdict": composite_verdict,
        "weekly_prediction": weekly_prediction,
        "investment_memo": ai_memo,
        "executive_summary": exec_summary,
        "execution_trace": trace,
    }


def _route_from_supervisor(state: SupervisorGraphState) -> str:
    return state["next_worker"]


def build_supervisor_graph():
    """
    Constructs and compiles the LangGraph StateGraph for multi-agent orchestration.
    """
    workflow = StateGraph(SupervisorGraphState)

    workflow.add_node("supervisor", supervisor_router_node)
    workflow.add_node("fundamental_agent", fundamental_worker_node)
    workflow.add_node("technical_agent", technical_worker_node)
    workflow.add_node("news_agent", news_worker_node)
    workflow.add_node("risk_agent", risk_worker_node)
    workflow.add_node("consensus_synthesizer", consensus_synthesizer_node)

    workflow.add_edge(START, "supervisor")

    workflow.add_conditional_edges(
        "supervisor",
        _route_from_supervisor,
        {
            "fundamental_agent": "fundamental_agent",
            "technical_agent": "technical_agent",
            "news_agent": "news_agent",
            "risk_agent": "risk_agent",
            "consensus_synthesizer": "consensus_synthesizer",
        },
    )

    workflow.add_edge("fundamental_agent", "supervisor")
    workflow.add_edge("technical_agent", "supervisor")
    workflow.add_edge("news_agent", "supervisor")
    workflow.add_edge("risk_agent", "supervisor")
    workflow.add_edge("consensus_synthesizer", END)

    return workflow.compile()


# Compile singleton LangGraph executable graph
supervisor_graph = build_supervisor_graph()


def run_langgraph_supervisor(symbol: str) -> MultiAgentSummaryResponse:
    """
    Executes the compiled LangGraph Supervisor StateGraph for a given stock ticker.
    """
    clean_symbol = symbol.strip().upper()
    initial_state: SupervisorGraphState = {
        "symbol": clean_symbol,
        "next_worker": "",
        "completed_workers": [],
        "execution_trace": [],
        "fundamental": None,
        "technical": None,
        "news_sentiment": None,
        "risk": None,
        "detected_conflicts": [],
        "conflict_resolutions": [],
        "composite_score": 50.0,
        "risk_adjusted_conviction": 50.0,
        "composite_verdict": "Neutral Hold",
        "weekly_prediction": None,
        "investment_memo": "",
        "executive_summary": "",
    }

    final_state = supervisor_graph.invoke(initial_state)

    trace_models = [
        SupervisorTraceStep(
            step=item["step"],
            node=item["node"],
            role=item["role"],
            decision=item["decision"],
            timestamp=item["timestamp"],
        )
        for item in final_state.get("execution_trace", [])
    ]

    return MultiAgentSummaryResponse(
        symbol=clean_symbol,
        fundamental=final_state["fundamental"],
        technical=final_state["technical"],
        news_sentiment=final_state["news_sentiment"],
        risk=final_state["risk"],
        composite_verdict=final_state["composite_verdict"],
        composite_score=final_state["composite_score"],
        risk_adjusted_conviction=final_state["risk_adjusted_conviction"],
        supervisor_engine="LangGraph StateGraph Supervisor",
        execution_trace=trace_models,
        detected_conflicts=final_state["detected_conflicts"],
        conflict_resolutions=final_state["conflict_resolutions"],
        weekly_prediction=final_state["weekly_prediction"],
        investment_memo=final_state["investment_memo"],
        executive_summary=final_state["executive_summary"],
    )
