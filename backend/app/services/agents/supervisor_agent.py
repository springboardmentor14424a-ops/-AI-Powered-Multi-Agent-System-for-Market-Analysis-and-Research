"""
LangGraph Supervisor Agent & Multi-Agent Orchestration Engine.
Manages the entire stock research process using LangGraph's StateGraph:
- Understands the user's natural-language research request
- Plans required research steps & assigns tasks to specialized agents
- Tracks task progress, attempts, latency, and outputs
- Validates structured results & handles failed/incomplete retrieval
- Retries failed steps within configured limits (without fabricating data/news)
- Marks permanently failing sources as 'Unavailable'
- Identifies cross-agent conflicting findings
- Triggers final report generation once required analyses finish
"""

from typing import TypedDict, List, Dict, Any, Optional
from datetime import datetime, timezone, timedelta
import math
import re
import time
import logging

from langgraph.graph import StateGraph, START, END

from app.schemas.agent_schemas import (
    FundamentalAnalysisResponse,
    FundamentalRatios,
    TechnicalAnalysisResponse,
    TechnicalIndicatorsSummary,
    NewsSentimentResponse,
    RiskAnalysisResponse,
    SupervisorTraceStep,
    ParsedResearchRequest,
    ResearchPlanStep,
    ResearchPerformanceMetrics,
    WeeklyForecastPoint,
    WeeklyPredictionSummary,
    AgentOutputValidationReport,
    ReportGenerationResponse,
    MultiAgentSummaryResponse,
)
from app.services.agents.fundamental_agent import run_fundamental_analysis
from app.services.agents.technical_agent import run_technical_analysis
from app.services.agents.news_agent import run_news_sentiment_analysis
from app.services.agents.risk_agent import run_risk_analysis
from app.services.agents.validation_agent import validate_agent_outputs_and_conflicts
from app.services.agents.report_agent import generate_investment_report
from app.services.stock_service import get_stock_history
from app.services.ml_service import ml_service
from app.services.gemini_service import (
    generate_gemini_content,
    reset_llm_usage_tracker,
    get_llm_usage_snapshot,
)

logger = logging.getLogger(__name__)

_COMPANY_ALIAS_TO_TICKER = {
    "apple": "AAPL",
    "microsoft": "MSFT",
    "nvidia": "NVDA",
    "tesla": "TSLA",
    "amazon": "AMZN",
    "google": "GOOGL",
    "alphabet": "GOOGL",
    "meta": "META",
    "netflix": "NFLX",
    "amd": "AMD",
    "jpmorgan": "JPM",
    "jpm": "JPM",
}

_STOP_WORDS = {
    "ANALYZE", "ANALYSIS", "CHECK", "EVALUATE", "RESEARCH", "REPORT", "GENERATE",
    "STOCK", "SHARE", "PRICE", "FULL", "COMPLETE", "COMPREHENSIVE", "ONLY", "AND",
    "THE", "FOR", "WITH", "ABOUT", "RISK", "NEWS", "SENTIMENT", "TECHNICAL",
    "TECHNICALS", "FUNDAMENTAL", "FUNDAMENTALS", "VALUATION", "FORECAST", "PREDICTION",
    "WEEK", "SHOW", "TELL", "GIVE", "ME", "ON", "OF", "IN", "TO", "PLEASE", "AI",
    "AGENT", "AGENTS", "WHAT", "IS", "ARE", "HOW", "THIS", "THAT", "HEALTH", "RATIOS",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_research_request(
    query: Optional[str] = None,
    symbol: Optional[str] = None,
) -> ParsedResearchRequest:
    """
    Understands the user's research request: resolves ticker symbol,
    identifies focus areas, and classifies research scope.
    """
    raw_query = (query or symbol or "").strip()
    resolved_sym = (symbol or "").strip().upper()

    # 1. Resolve ticker symbol from natural language query if not explicitly supplied
    if not resolved_sym and raw_query:
        lower_q = raw_query.lower()
        for alias, tkr in _COMPANY_ALIAS_TO_TICKER.items():
            if re.search(rf"\b{re.escape(alias)}\b", lower_q):
                resolved_sym = tkr
                break

    if not resolved_sym and raw_query:
        candidates = re.findall(r"\b[A-Za-z]{1,5}(?:\.[A-Za-z]{1,2})?\b", raw_query)
        for token in candidates:
            up = token.upper()
            if up not in _STOP_WORDS:
                resolved_sym = up
                break

    if not resolved_sym:
        raise ValueError("Could not resolve a valid stock ticker symbol from the research request.")

    if not re.match(r"^[A-Z0-9\.\-\^]+$", resolved_sym):
        raise ValueError(f"Invalid stock symbol format: '{resolved_sym}'.")

    # 2. Identify requested focus areas from query
    q_low = raw_query.lower()
    focus_map = {
        "fundamental": ["fundamental", "financial", "ratio", "eps", "roe", "debt", "revenue", "profit", "valuation", "health", "balance sheet"],
        "technical": ["technical", "chart", "sma", "ema", "rsi", "macd", "trend", "momentum", "price action"],
        "news_sentiment": ["news", "sentiment", "headline", "media", "press", "catalyst", "article"],
        "risk": ["risk", "volatility", "beta", "drawdown", "var", "downside", "safety"],
        "forecast": ["forecast", "predict", "prediction", "future", "1 week", "1-week", "target", "outlook"],
    }

    matched_focus = [
        area for area, kws in focus_map.items()
        if any(kw in q_low for kw in kws)
    ]

    explicit_full = any(w in q_low for w in ["full", "all", "complete", "comprehensive", "everything", "deep"])
    is_bare_ticker = raw_query.strip().upper() == resolved_sym

    if is_bare_ticker or explicit_full or not matched_focus:
        focus_areas = ["fundamental", "technical", "news_sentiment", "risk", "forecast"]
        research_scope = "comprehensive"
        intent_summary = (
            f"Comprehensive institutional research for {resolved_sym} covering financial fundamentals, "
            f"technical indicators, news sentiment, quantitative risk, conflict validation, 1-week forecast, and final report."
        )
    else:
        # Always include core validation/reporting; scope worker execution if explicitly narrowed (e.g. "only")
        if "only" in q_low:
            research_scope = "focused"
            focus_areas = matched_focus
        else:
            research_scope = "comprehensive"
            # Run full 4-agent suite while highlighting the user's explicit focus areas first
            focus_areas = list(dict.fromkeys(matched_focus + ["fundamental", "technical", "news_sentiment", "risk", "forecast"]))
        intent_summary = (
            f"{research_scope.capitalize()} research for {resolved_sym} prioritizing: {', '.join(matched_focus)}."
        )

    return ParsedResearchRequest(
        raw_query=raw_query or resolved_sym,
        resolved_symbol=resolved_sym,
        research_scope=research_scope,
        focus_areas=focus_areas,
        intent_summary=intent_summary,
    )


def _unavailable_fundamental(symbol: str, reason: str) -> FundamentalAnalysisResponse:
    return FundamentalAnalysisResponse(
        symbol=symbol,
        company_name=symbol,
        current_price=None,
        revenue=None,
        net_income=None,
        eps=None,
        total_debt=None,
        ratios=FundamentalRatios(),
        strengths=[],
        weaknesses=[],
        financial_health_score=0.0,
        financial_health_summary=f"Fundamental analysis unavailable: {reason}",
        ai_generated_report=f"### Fundamental Analysis Unavailable for {symbol}\n\nReason: {reason}. No synthetic ratios were fabricated.",
        availability_status="Unavailable",
        unavailable_reason=reason,
    )


def _unavailable_technical(symbol: str, reason: str) -> TechnicalAnalysisResponse:
    return TechnicalAnalysisResponse(
        symbol=symbol,
        current_price=0.0,
        indicators=TechnicalIndicatorsSummary(),
        bullish_signals=[],
        bearish_signals=[],
        neutral_signals=[],
        overall_signal="Unavailable",
        signal_score=0.0,
        summary=f"Technical analysis unavailable: {reason}",
        chart_json=None,
        availability_status="Unavailable",
        unavailable_reason=reason,
    )


def _unavailable_news(symbol: str, reason: str) -> NewsSentimentResponse:
    return NewsSentimentResponse(
        symbol=symbol,
        articles=[],
        overall_sentiment="Unavailable",
        overall_score=0.0,
        positive_count=0,
        negative_count=0,
        neutral_count=0,
        executive_summary=(
            f"News analysis unavailable for {symbol}: {reason}. "
            "No synthetic news headlines or sentiment scores were fabricated."
        ),
        availability_status="Unavailable",
        unavailable_reason=reason,
    )


def _unavailable_risk(symbol: str, reason: str) -> RiskAnalysisResponse:
    return RiskAnalysisResponse(
        symbol=symbol,
        volatility_annualized=0.0,
        beta=None,
        max_drawdown=0.0,
        standard_deviation_daily=0.0,
        standard_deviation_annualized=0.0,
        risk_score=0.0,
        risk_level="Unavailable",
        market_risks=[],
        summary=f"Risk analysis unavailable: {reason}",
        availability_status="Unavailable",
        unavailable_reason=reason,
    )


class SupervisorGraphState(TypedDict):
    symbol: str
    research_request: str
    max_retries: int
    next_worker: str
    parsed_request: Optional[ParsedResearchRequest]
    research_plan: List[Dict[str, Any]]
    completed_workers: List[str]
    unavailable_agents: List[str]
    execution_trace: List[Dict[str, Any]]
    node_latencies_ms: Dict[str, float]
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
    validation_report: Optional[AgentOutputValidationReport]
    generated_report: Optional[ReportGenerationResponse]
    investment_memo: str
    executive_summary: str


# =====================================================================
# Helper to update task plan state cleanly
# =====================================================================

def _update_plan_step(
    plan: List[Dict[str, Any]],
    task_id: str,
    **updates: Any,
) -> List[Dict[str, Any]]:
    new_plan = []
    for item in plan:
        copy = dict(item)
        if copy["task_id"] == task_id:
            copy.update(updates)
        new_plan.append(copy)
    return new_plan


def _get_plan_step(plan: List[Dict[str, Any]], task_id: str) -> Optional[Dict[str, Any]]:
    for item in plan:
        if item["task_id"] == task_id:
            return item
    return None


# =====================================================================
# LangGraph Nodes
# =====================================================================

def request_planner_node(state: SupervisorGraphState) -> Dict[str, Any]:
    """
    Understands the user's research request and constructs an ordered execution plan
    assigning tasks to specialized agents with retry limits.
    """
    t0 = time.perf_counter()
    parsed = parse_research_request(
        query=state.get("research_request"),
        symbol=state.get("symbol"),
    )
    max_retries = int(state.get("max_retries", 2))
    focus = parsed.focus_areas
    focused_only = parsed.research_scope == "focused"

    plan_defs = [
        ("fundamental_agent", "Fundamental Analysis Agent", f"Evaluate {parsed.resolved_symbol} revenue, net income, debt, EPS, and 7 financial ratios.", "fundamental"),
        ("technical_agent", "Technical Analysis Agent", f"Analyze {parsed.resolved_symbol} historical OHLCV prices with SMA, EMA, RSI, and MACD.", "technical"),
        ("news_agent", "News & Sentiment Agent", f"Retrieve real financial news headlines, dates, and URLs for {parsed.resolved_symbol} and score sentiment.", "news_sentiment"),
        ("risk_agent", "Risk Analysis Agent", f"Compute volatility, SPY beta, max drawdown, and 0-100 risk tier for {parsed.resolved_symbol}.", "risk"),
    ]

    research_plan: List[Dict[str, Any]] = []
    step_idx = 1
    for tid, agent_name, obj, area in plan_defs:
        is_req = (not focused_only) or (area in focus)
        research_plan.append({
            "step_order": step_idx,
            "task_id": tid,
            "assigned_agent": agent_name,
            "objective": obj,
            "required": is_req,
            "status": "pending" if is_req else "unavailable",
            "attempts": 0,
            "max_retries": max_retries,
            "latency_ms": None,
            "error_message": None if is_req else "Excluded from focused user request scope.",
        })
        step_idx += 1

    research_plan.append({
        "step_order": step_idx,
        "task_id": "consensus_synthesizer",
        "assigned_agent": "LangGraph Validation & Consensus Layer",
        "objective": "Validate structured outputs, detect conflicting findings, compute 1-week forecast & conviction.",
        "required": True,
        "status": "pending",
        "attempts": 0,
        "max_retries": 0,
        "latency_ms": None,
        "error_message": None,
    })
    research_plan.append({
        "step_order": step_idx + 1,
        "task_id": "report_generator",
        "assigned_agent": "Report Generation Agent",
        "objective": "Compile final consolidated equity report with source citations and data limitations.",
        "required": True,
        "status": "pending",
        "attempts": 0,
        "max_retries": 0,
        "latency_ms": None,
        "error_message": None,
    })

    # Pre-populate non-requested workers safely when running a narrowly focused query
    out_updates: Dict[str, Any] = {}
    unavailable = []
    if focused_only:
        if "fundamental" not in focus:
            out_updates["fundamental"] = _unavailable_fundamental(parsed.resolved_symbol, "Not requested in focused query")
            unavailable.append("Fundamental Analysis Agent")
        if "technical" not in focus:
            out_updates["technical"] = _unavailable_technical(parsed.resolved_symbol, "Not requested in focused query")
            unavailable.append("Technical Analysis Agent")
        if "news_sentiment" not in focus:
            out_updates["news_sentiment"] = _unavailable_news(parsed.resolved_symbol, "Not requested in focused query")
            unavailable.append("News & Sentiment Agent")
        if "risk" not in focus:
            out_updates["risk"] = _unavailable_risk(parsed.resolved_symbol, "Not requested in focused query")
            unavailable.append("Risk Analysis Agent")

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    latencies = dict(state.get("node_latencies_ms", {}))
    latencies["request_planner"] = elapsed_ms

    trace = list(state.get("execution_trace", []))
    req_count = sum(1 for s in research_plan if s["required"] and s["task_id"].endswith("_agent"))
    trace.append({
        "step": len(trace) + 1,
        "node": "request_planner",
        "role": "Research Request & Planner",
        "decision": f"Parsed intent: '{parsed.intent_summary}' Planned {req_count} worker task(s) (max_retries={max_retries}).",
        "latency_ms": elapsed_ms,
        "timestamp": _now_iso(),
    })

    out_updates.update({
        "symbol": parsed.resolved_symbol,
        "parsed_request": parsed,
        "research_plan": research_plan,
        "unavailable_agents": unavailable,
        "execution_trace": trace,
        "node_latencies_ms": latencies,
    })
    return out_updates


def supervisor_router_node(state: SupervisorGraphState) -> Dict[str, Any]:
    """
    Supervisor routing node: tracks task progress, retries failed/incomplete steps
    within configured limits, dispatches pending tasks, and triggers report synthesis
    once all required analyses are completed or resolved as unavailable.
    """
    plan = list(state.get("research_plan", []))
    trace = list(state.get("execution_trace", []))
    symbol = state["symbol"]

    worker_ids = ["fundamental_agent", "technical_agent", "news_agent", "risk_agent"]

    # 1. Prioritize retrying any step marked 'retrying' within its retry limit
    for wid in worker_ids:
        step = _get_plan_step(plan, wid)
        if step and step["status"] == "retrying":
            updated_plan = _update_plan_step(plan, wid, status="in_progress")
            trace.append({
                "step": len(trace) + 1,
                "node": "supervisor",
                "role": "LangGraph Supervisor",
                "decision": (
                    f"Retrying '{step['assigned_agent']}' for {symbol} "
                    f"(retry {step['attempts']} of {step['max_retries']} due to: {step['error_message']})."
                ),
                "timestamp": _now_iso(),
            })
            return {
                "next_worker": wid,
                "research_plan": updated_plan,
                "execution_trace": trace,
            }

    # 2. Assign next pending required worker task
    for wid in worker_ids:
        step = _get_plan_step(plan, wid)
        if step and step["required"] and step["status"] == "pending":
            updated_plan = _update_plan_step(plan, wid, status="in_progress")
            trace.append({
                "step": len(trace) + 1,
                "node": "supervisor",
                "role": "LangGraph Supervisor",
                "decision": f"Assigning task to '{step['assigned_agent']}' for {symbol}: {step['objective']}",
                "timestamp": _now_iso(),
            })
            return {
                "next_worker": wid,
                "research_plan": updated_plan,
                "execution_trace": trace,
            }

    # 3. All required specialized agent tasks are completed or marked unavailable -> Trigger validation & report
    updated_plan = _update_plan_step(plan, "consensus_synthesizer", status="in_progress")
    unavailable = state.get("unavailable_agents", [])
    note = f" Unavailable agents: {', '.join(unavailable)}." if unavailable else " All required analyses succeeded."
    trace.append({
        "step": len(trace) + 1,
        "node": "supervisor",
        "role": "LangGraph Supervisor",
        "decision": f"Required worker tasks resolved.{note} Triggering validation, conflict detection, and final report generation.",
        "timestamp": _now_iso(),
    })
    return {
        "next_worker": "consensus_synthesizer",
        "research_plan": updated_plan,
        "execution_trace": trace,
    }


def _handle_worker_failure(
    state: SupervisorGraphState,
    task_id: str,
    agent_label: str,
    reason: str,
    elapsed_ms: float,
    unavailable_builder,
    state_field: str,
) -> Dict[str, Any]:
    """
    Handles worker exceptions or empty/incomplete retrievals:
    - If attempts <= max_retries, sets status='retrying' for LangGraph Supervisor retry routing.
    - Otherwise, marks status='unavailable' and stores non-fabricated unavailable response.
    """
    plan = list(state.get("research_plan", []))
    step = _get_plan_step(plan, task_id) or {"attempts": 0, "max_retries": 2}
    attempts = int(step["attempts"]) + 1
    max_retries = int(step["max_retries"])
    trace = list(state.get("execution_trace", []))
    latencies = dict(state.get("node_latencies_ms", {}))
    latencies[task_id] = round(latencies.get(task_id, 0.0) + elapsed_ms, 1)

    if attempts <= max_retries:
        updated_plan = _update_plan_step(
            plan,
            task_id,
            status="retrying",
            attempts=attempts,
            latency_ms=latencies[task_id],
            error_message=reason,
        )
        trace.append({
            "step": len(trace) + 1,
            "node": task_id,
            "role": agent_label,
            "decision": f"Attempt {attempts} failed/incomplete ({reason}). Requesting Supervisor retry.",
            "latency_ms": elapsed_ms,
            "timestamp": _now_iso(),
        })
        return {
            "research_plan": updated_plan,
            "execution_trace": trace,
            "node_latencies_ms": latencies,
        }

    # Retries exhausted -> mark unavailable without fabricating data
    updated_plan = _update_plan_step(
        plan,
        task_id,
        status="unavailable",
        attempts=attempts,
        latency_ms=latencies[task_id],
        error_message=f"Retries exhausted ({attempts}/{max_retries + 1}): {reason}",
    )
    completed = list(state.get("completed_workers", []))
    if task_id not in completed:
        completed.append(task_id)
    unavailable = list(state.get("unavailable_agents", []))
    if agent_label not in unavailable:
        unavailable.append(agent_label)

    trace.append({
        "step": len(trace) + 1,
        "node": task_id,
        "role": agent_label,
        "decision": (
            f"Marked Unavailable after {attempts} attempt(s) ({reason}). "
            "No synthetic data fabricated to fill the gap."
        ),
        "latency_ms": elapsed_ms,
        "timestamp": _now_iso(),
    })

    return {
        state_field: unavailable_builder(state["symbol"], reason),
        "research_plan": updated_plan,
        "completed_workers": completed,
        "unavailable_agents": unavailable,
        "execution_trace": trace,
        "node_latencies_ms": latencies,
    }


def fundamental_worker_node(state: SupervisorGraphState) -> Dict[str, Any]:
    symbol = state["symbol"]
    t0 = time.perf_counter()
    try:
        result = run_fundamental_analysis(symbol)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        has_any_metric = any(
            v is not None for v in [
                result.ratios.pe_ratio, result.ratios.eps, result.ratios.roe,
                result.ratios.debt_to_equity, result.ratios.current_ratio,
                result.ratios.net_profit_margin, result.ratios.roa, result.revenue,
            ]
        )
        if not has_any_metric:
            return _handle_worker_failure(
                state, "fundamental_agent", "Fundamental Analysis Agent",
                "No fundamental ratios or financial statement figures available",
                elapsed_ms, _unavailable_fundamental, "fundamental",
            )
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return _handle_worker_failure(
            state, "fundamental_agent", "Fundamental Analysis Agent",
            str(exc), elapsed_ms, _unavailable_fundamental, "fundamental",
        )

    plan = list(state.get("research_plan", []))
    step = _get_plan_step(plan, "fundamental_agent") or {"attempts": 0}
    attempts = int(step["attempts"]) + 1
    latencies = dict(state.get("node_latencies_ms", {}))
    latencies["fundamental_agent"] = round(latencies.get("fundamental_agent", 0.0) + elapsed_ms, 1)
    updated_plan = _update_plan_step(
        plan, "fundamental_agent", status="completed", attempts=attempts, latency_ms=latencies["fundamental_agent"], error_message=None
    )
    completed = list(state.get("completed_workers", [])) + ["fundamental_agent"]
    trace = list(state.get("execution_trace", []))
    trace.append({
        "step": len(trace) + 1,
        "node": "fundamental_agent",
        "role": "Fundamental Analysis Agent",
        "decision": (
            f"Completed on attempt {attempts} with Health Score {result.financial_health_score:.1f}/100 "
            f"({len(result.strengths)} strengths, {len(result.weaknesses)} weaknesses)."
        ),
        "latency_ms": elapsed_ms,
        "timestamp": _now_iso(),
    })
    return {
        "fundamental": result,
        "research_plan": updated_plan,
        "completed_workers": completed,
        "execution_trace": trace,
        "node_latencies_ms": latencies,
    }


def technical_worker_node(state: SupervisorGraphState) -> Dict[str, Any]:
    symbol = state["symbol"]
    t0 = time.perf_counter()
    try:
        result = run_technical_analysis(symbol)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        if result.current_price <= 0:
            return _handle_worker_failure(
                state, "technical_agent", "Technical Analysis Agent",
                "Invalid or missing market price data",
                elapsed_ms, _unavailable_technical, "technical",
            )
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return _handle_worker_failure(
            state, "technical_agent", "Technical Analysis Agent",
            str(exc), elapsed_ms, _unavailable_technical, "technical",
        )

    plan = list(state.get("research_plan", []))
    step = _get_plan_step(plan, "technical_agent") or {"attempts": 0}
    attempts = int(step["attempts"]) + 1
    latencies = dict(state.get("node_latencies_ms", {}))
    latencies["technical_agent"] = round(latencies.get("technical_agent", 0.0) + elapsed_ms, 1)
    updated_plan = _update_plan_step(
        plan, "technical_agent", status="completed", attempts=attempts, latency_ms=latencies["technical_agent"], error_message=None
    )
    completed = list(state.get("completed_workers", [])) + ["technical_agent"]
    trace = list(state.get("execution_trace", []))
    trace.append({
        "step": len(trace) + 1,
        "node": "technical_agent",
        "role": "Technical Analysis Agent",
        "decision": (
            f"Completed on attempt {attempts} with posture '{result.overall_signal}' "
            f"(Score: {result.signal_score:+.0f}, {len(result.bullish_signals)} bullish vs {len(result.bearish_signals)} bearish signals)."
        ),
        "latency_ms": elapsed_ms,
        "timestamp": _now_iso(),
    })
    return {
        "technical": result,
        "research_plan": updated_plan,
        "completed_workers": completed,
        "execution_trace": trace,
        "node_latencies_ms": latencies,
    }


def news_worker_node(state: SupervisorGraphState) -> Dict[str, Any]:
    symbol = state["symbol"]
    t0 = time.perf_counter()
    try:
        result = run_news_sentiment_analysis(symbol)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        # If news retrieval yielded zero articles, treat as retrieval gap -> retry or mark Unavailable (never fabricate!)
        if len(result.articles) == 0:
            return _handle_worker_failure(
                state, "news_agent", "News & Sentiment Agent",
                f"No relevant news articles retrieved for {symbol}",
                elapsed_ms, _unavailable_news, "news_sentiment",
            )
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return _handle_worker_failure(
            state, "news_agent", "News & Sentiment Agent",
            str(exc), elapsed_ms, _unavailable_news, "news_sentiment",
        )

    plan = list(state.get("research_plan", []))
    step = _get_plan_step(plan, "news_agent") or {"attempts": 0}
    attempts = int(step["attempts"]) + 1
    latencies = dict(state.get("node_latencies_ms", {}))
    latencies["news_agent"] = round(latencies.get("news_agent", 0.0) + elapsed_ms, 1)
    updated_plan = _update_plan_step(
        plan, "news_agent", status="completed", attempts=attempts, latency_ms=latencies["news_agent"], error_message=None
    )
    completed = list(state.get("completed_workers", [])) + ["news_agent"]
    trace = list(state.get("execution_trace", []))
    trace.append({
        "step": len(trace) + 1,
        "node": "news_agent",
        "role": "News & Sentiment Agent",
        "decision": (
            f"Completed on attempt {attempts} across {len(result.articles)} articles: Overall sentiment "
            f"'{result.overall_sentiment}' (Score: {result.overall_score:+.2f})."
        ),
        "latency_ms": elapsed_ms,
        "timestamp": _now_iso(),
    })
    return {
        "news_sentiment": result,
        "research_plan": updated_plan,
        "completed_workers": completed,
        "execution_trace": trace,
        "node_latencies_ms": latencies,
    }


def risk_worker_node(state: SupervisorGraphState) -> Dict[str, Any]:
    symbol = state["symbol"]
    t0 = time.perf_counter()
    try:
        result = run_risk_analysis(symbol)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return _handle_worker_failure(
            state, "risk_agent", "Risk Analysis Agent",
            str(exc), elapsed_ms, _unavailable_risk, "risk",
        )

    plan = list(state.get("research_plan", []))
    step = _get_plan_step(plan, "risk_agent") or {"attempts": 0}
    attempts = int(step["attempts"]) + 1
    latencies = dict(state.get("node_latencies_ms", {}))
    latencies["risk_agent"] = round(latencies.get("risk_agent", 0.0) + elapsed_ms, 1)
    updated_plan = _update_plan_step(
        plan, "risk_agent", status="completed", attempts=attempts, latency_ms=latencies["risk_agent"], error_message=None
    )
    completed = list(state.get("completed_workers", [])) + ["risk_agent"]
    trace = list(state.get("execution_trace", []))
    trace.append({
        "step": len(trace) + 1,
        "node": "risk_agent",
        "role": "Risk Analysis Agent",
        "decision": (
            f"Completed on attempt {attempts} with '{result.risk_level} Risk' classification "
            f"(Score: {result.risk_score:.0f}/100, Vol: {result.volatility_annualized:.1f}%, Max DD: {result.max_drawdown:.1f}%)."
        ),
        "latency_ms": elapsed_ms,
        "timestamp": _now_iso(),
    })
    return {
        "risk": result,
        "research_plan": updated_plan,
        "completed_workers": completed,
        "execution_trace": trace,
        "node_latencies_ms": latencies,
    }


def _compute_weekly_prediction(
    symbol: str,
    fundamental: FundamentalAnalysisResponse,
    technical: TechnicalAnalysisResponse,
    news: NewsSentimentResponse,
    risk: RiskAnalysisResponse,
    risk_adjusted_conviction: float,
) -> Optional[WeeklyPredictionSummary]:
    """
    Computes a 1-week (5-trading-day) future price trajectory using real market bars + ML regressor + available agent tilt.
    Returns None cleanly if market price history is unavailable.
    """
    history = get_stock_history(symbol, period="3mo", interval="1d")
    recent_bars = [b for b in history[-10:] if b.get("close") is not None]

    if recent_bars:
        current_price = float(recent_bars[-1]["close"])
        last_date_str = str(recent_bars[-1]["date"])[:10]
    elif technical.availability_status != "Unavailable" and technical.current_price > 0:
        current_price = float(technical.current_price)
        last_date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    else:
        return None

    try:
        last_dt = datetime.strptime(last_date_str, "%Y-%m-%d")
    except ValueError:
        last_dt = datetime.now(timezone.utc).replace(tzinfo=None)

    ml_5d_return_pct = 0.0
    ml_up_prob = 0.5
    if getattr(ml_service, "loaded", False):
        try:
            ml_tech = ml_service.analyze_technical(symbol, history)
            ml_5d_return_pct = float(ml_tech.get("expected_forward_5d_return", 0.0))
            ml_up_prob = float(ml_tech.get("up_probability", 0.5))
        except Exception as e:
            logger.warning(f"ML 5d return fallback for {symbol}: {e}")

    tech_tilt = (technical.signal_score / 100.0) * 1.5 if technical.availability_status != "Unavailable" else 0.0
    fund_tilt = ((fundamental.financial_health_score - 50.0) / 50.0) * 0.8 if fundamental.availability_status != "Unavailable" else 0.0
    news_tilt = news.overall_score * 0.7 if news.availability_status != "Unavailable" else 0.0
    agent_tilt_pct = tech_tilt + fund_tilt + news_tilt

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

    daily_vol_pct = risk.standard_deviation_daily if (risk.availability_status != "Unavailable" and risk.standard_deviation_daily > 0) else 1.5
    daily_vol = max(0.005, daily_vol_pct / 100.0)

    forecast_series: List[WeeklyForecastPoint] = []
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
        drift_pct = (expected_change_pct / 100.0) * progress
        pred_p = round(current_price * (1.0 + drift_pct), 2)
        sigma_cone = daily_vol * math.sqrt(step_idx) * 1.28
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
    Validates structured outputs across all agents (re-weighting only available agents),
    detects conflicting findings, computes Risk-Adjusted Conviction, and triggers 1-week forecast.
    """
    symbol = state["symbol"]
    t0 = time.perf_counter()
    fundamental = state["fundamental"]
    technical = state["technical"]
    news = state["news_sentiment"]
    risk = state["risk"]
    trace = list(state.get("execution_trace", []))
    latencies = dict(state.get("node_latencies_ms", {}))
    plan = list(state.get("research_plan", []))

    assert fundamental is not None
    assert technical is not None
    assert news is not None
    assert risk is not None

    # Dynamic weighted composite over AVAILABLE agents only (never fabricate unavailable agent scores)
    weighted_terms: List[tuple[float, float]] = []
    if fundamental.availability_status != "Unavailable":
        weighted_terms.append((0.35, fundamental.financial_health_score))
    if technical.availability_status != "Unavailable":
        weighted_terms.append((0.30, (technical.signal_score + 100.0) / 2.0))
    if news.availability_status != "Unavailable":
        weighted_terms.append((0.15, (news.overall_score + 1.0) * 50.0))
    if risk.availability_status != "Unavailable":
        weighted_terms.append((0.20, max(0.0, 100.0 - risk.risk_score)))

    if weighted_terms:
        total_w = sum(w for w, _ in weighted_terms)
        composite_score = round(sum((w / total_w) * val for w, val in weighted_terms), 1)
    else:
        composite_score = 50.0

    risk_drag = (risk.risk_score * 0.15) if risk.availability_status != "Unavailable" else 7.5
    base_conviction = round(max(5.0, min(95.0, composite_score - (risk_drag - 5.0))), 1)

    weekly_prediction = _compute_weekly_prediction(
        symbol=symbol,
        fundamental=fundamental,
        technical=technical,
        news=news,
        risk=risk,
        risk_adjusted_conviction=base_conviction,
    )

    validation_report = validate_agent_outputs_and_conflicts(
        symbol=symbol,
        fundamental=fundamental,
        technical=technical,
        news_sentiment=news,
        risk=risk,
        weekly_prediction=weekly_prediction,
    )

    severity_penalties = {"High": 7.0, "Moderate": 4.0, "Low": 2.0}
    conviction_penalty = sum(
        severity_penalties.get(cf.severity, 3.0)
        for cf in validation_report.conflicting_findings
    )
    unavailable_penalty = len(state.get("unavailable_agents", [])) * 4.0

    if validation_report.conflicting_findings:
        conflicts = [
            f"[{cf.severity}] {cf.title}: {cf.description}"
            for cf in validation_report.conflicting_findings
        ]
        resolutions = [cf.resolution for cf in validation_report.conflicting_findings]
        alignment_bonus = 0.0
    else:
        conflicts = [
            "No major cross-agent signal contradictions detected across available agents."
        ]
        resolutions = [
            "Supervisor Resolution: Maintain unified thesis weighting across available agent signals with standard portfolio risk controls."
        ]
        alignment_bonus = 5.0 if not state.get("unavailable_agents") else 0.0

    risk_adjusted_conviction = round(
        max(5.0, min(95.0, composite_score + alignment_bonus - conviction_penalty - unavailable_penalty - (risk_drag - 5.0))),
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

    pe = fundamental.ratios.pe_ratio
    f_score = fundamental.financial_health_score
    memo_prompt = f"""
You are the LangGraph Supervisor Agent (Chief Investment Officer) compiling an institutional investment research memo for {symbol} ({fundamental.company_name}).
Unavailable Agents (do NOT fabricate): {state.get('unavailable_agents', [])}

Synthesize the following verified multi-agent reports:
1. Fundamental Agent ({fundamental.availability_status}): Health Score {f_score:.1f}/100 | Price: ${fundamental.current_price} | P/E: {pe} | ROE: {fundamental.ratios.roe}%
2. Technical Agent ({technical.availability_status}): {technical.overall_signal} (Score: {technical.signal_score:+.0f}) | RSI(14): {technical.indicators.rsi_14}
3. News & Sentiment Agent ({news.availability_status}): {news.overall_sentiment} ({news.overall_score:+.2f}) across {len(news.articles)} articles
4. Risk Agent ({risk.availability_status}): {risk.risk_level} Risk (Score: {risk.risk_score:.0f}/100) | Vol: {risk.volatility_annualized}% | Max DD: {risk.max_drawdown}%

Detected Signal Conflicts: {conflicts}
Supervisor Resolutions: {resolutions}

Composite Verdict: {composite_verdict} ({composite_score}/100)
Risk-Adjusted Conviction Score: {risk_adjusted_conviction}/100
"""
    ai_memo = generate_gemini_content(
        prompt=memo_prompt,
        system_instruction="You are an institutional LangGraph Supervisor CIO writing an investment committee research memo.",
    )

    if not ai_memo:
        conflict_lines = "\n".join(f"- **Conflict:** {c}" for c in conflicts)
        res_lines = "\n".join(f"- **Resolution:** {r}" for r in resolutions)
        unavail_banner = (
            f"\n**Data Gaps Disclosed:** {', '.join(state.get('unavailable_agents', []))} marked Unavailable after retries (zero fabricated data).\n"
            if state.get("unavailable_agents")
            else ""
        )
        ai_memo = f"""### Institutional Research Memo: {fundamental.company_name or symbol} ({symbol})

**Composite Verdict:** {composite_verdict} ({composite_score:.1f}/100) | **Risk-Adjusted Conviction:** {risk_adjusted_conviction:.1f}/100{unavail_banner}

#### 1. Multi-Agent Consensus Summary
- **Fundamental Posture ({fundamental.availability_status}):** Health Score **{f_score:.1f}/100** — {fundamental.financial_health_summary}
- **Technical Posture ({technical.availability_status}):** **{technical.overall_signal}** (Signal Score: {technical.signal_score:+.0f}) — RSI(14) at {f'{technical.indicators.rsi_14:.1f}' if technical.indicators.rsi_14 is not None else 'N/A'}.
- **News & Sentiment ({news.availability_status}):** **{news.overall_sentiment}** ({news.overall_score:+.2f}) across {len(news.articles)} live financial articles.
- **Risk Profile ({risk.availability_status}):** **{risk.risk_level} Risk** (Volatility: {risk.volatility_annualized:.1f}%, Beta: {f'{risk.beta:.2f}x' if risk.beta is not None else 'N/A'}, Max Drawdown: {risk.max_drawdown:.1f}%).

#### 2. Conflict Detection & Supervisor Resolution
{conflict_lines}
{res_lines}

#### 3. Strategic Portfolio Guidance
Position sizing should reflect the **{risk_adjusted_conviction:.1f}/100** risk-adjusted conviction score and **{risk.risk_level}** volatility regime. Monitor upcoming earnings releases, moving average support levels, and shifting news sentiment catalysts.
"""

    unavail_note = (
        f" Note: {', '.join(state.get('unavailable_agents', []))} marked Unavailable (no synthetic data fabricated)."
        if state.get("unavailable_agents")
        else ""
    )
    exec_summary = (
        f"LangGraph Supervisor consensus for {symbol}: '{composite_verdict}' "
        f"(Composite Score: {composite_score:.1f}/100, Risk-Adjusted Conviction: {risk_adjusted_conviction:.1f}/100). "
        f"Fundamentals ({fundamental.availability_status}) scored {f_score:.0f}/100 paired with '{technical.overall_signal}' technicals, "
        f"{news.overall_sentiment.lower()} news sentiment ({news.overall_score:+.2f}), and {risk.risk_level} market risk.{unavail_note}"
    )

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    latencies["consensus_synthesizer"] = elapsed_ms
    updated_plan = _update_plan_step(
        plan, "consensus_synthesizer", status="completed", attempts=1, latency_ms=elapsed_ms
    )
    updated_plan = _update_plan_step(updated_plan, "report_generator", status="in_progress")

    target_note = (
        f"1-Week target ${weekly_prediction.predicted_price_1w:.2f} ({weekly_prediction.expected_change_pct:+.2f}%)"
        if weekly_prediction
        else "1-Week target unavailable"
    )
    trace.append({
        "step": len(trace) + 1,
        "node": "consensus_synthesizer",
        "role": "LangGraph Validation & Consensus Layer",
        "decision": (
            f"Validation score {validation_report.validation_score:.1f}/100 ({validation_report.conflict_count} conflict(s)); "
            f"verdict '{composite_verdict}', Conviction {risk_adjusted_conviction:.1f}/100, {target_note}. Triggering Report Generation Agent."
        ),
        "latency_ms": elapsed_ms,
        "timestamp": _now_iso(),
    })

    return {
        "detected_conflicts": conflicts,
        "conflict_resolutions": resolutions,
        "composite_score": composite_score,
        "risk_adjusted_conviction": risk_adjusted_conviction,
        "composite_verdict": composite_verdict,
        "weekly_prediction": weekly_prediction,
        "validation_report": validation_report,
        "investment_memo": ai_memo,
        "executive_summary": exec_summary,
        "research_plan": updated_plan,
        "execution_trace": trace,
        "node_latencies_ms": latencies,
    }


def report_generator_node(state: SupervisorGraphState) -> Dict[str, Any]:
    """
    LangGraph Report Generation Agent node: compiles the validated multi-agent outputs,
    conflict resolutions, source citations, data limitations, and 1-week forecast into exportable JSON/Markdown/HTML.
    """
    t0 = time.perf_counter()
    trace = list(state.get("execution_trace", []))
    latencies = dict(state.get("node_latencies_ms", {}))
    plan = list(state.get("research_plan", []))

    report = generate_investment_report(
        symbol=state["symbol"],
        fundamental=state["fundamental"],
        technical=state["technical"],
        news_sentiment=state["news_sentiment"],
        risk=state["risk"],
        validation_report=state["validation_report"],
        composite_verdict=state["composite_verdict"],
        composite_score=state["composite_score"],
        risk_adjusted_conviction=state["risk_adjusted_conviction"],
        weekly_prediction=state.get("weekly_prediction"),
    )

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    latencies["report_generator"] = elapsed_ms
    updated_plan = _update_plan_step(
        plan, "report_generator", status="completed", attempts=1, latency_ms=elapsed_ms
    )

    trace.append({
        "step": len(trace) + 1,
        "node": "report_generator",
        "role": "Report Generation Agent",
        "decision": (
            f"Generated '{report.report_title}' with {len(report.sections)} research sections, "
            f"{len(report.source_links)} source links, Markdown & printable HTML outputs."
        ),
        "latency_ms": elapsed_ms,
        "timestamp": _now_iso(),
    })
    return {
        "generated_report": report,
        "research_plan": updated_plan,
        "execution_trace": trace,
        "node_latencies_ms": latencies,
    }


def _route_from_supervisor(state: SupervisorGraphState) -> str:
    return state["next_worker"]


def build_supervisor_graph():
    """
    Constructs and compiles the LangGraph StateGraph for full multi-agent orchestration:
    START -> request_planner -> supervisor <-> (4 worker agents with retries) -> consensus_synthesizer -> report_generator -> END
    """
    workflow = StateGraph(SupervisorGraphState)

    workflow.add_node("request_planner", request_planner_node)
    workflow.add_node("supervisor", supervisor_router_node)
    workflow.add_node("fundamental_agent", fundamental_worker_node)
    workflow.add_node("technical_agent", technical_worker_node)
    workflow.add_node("news_agent", news_worker_node)
    workflow.add_node("risk_agent", risk_worker_node)
    workflow.add_node("consensus_synthesizer", consensus_synthesizer_node)
    workflow.add_node("report_generator", report_generator_node)

    workflow.add_edge(START, "request_planner")
    workflow.add_edge("request_planner", "supervisor")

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
    workflow.add_edge("consensus_synthesizer", "report_generator")
    workflow.add_edge("report_generator", END)

    return workflow.compile()


# Compile singleton LangGraph executable graph
supervisor_graph = build_supervisor_graph()


def run_langgraph_supervisor(
    symbol: str = "",
    research_request: Optional[str] = None,
    max_retries: int = 2,
) -> MultiAgentSummaryResponse:
    """
    Executes the compiled LangGraph Supervisor StateGraph for a given stock ticker or research request,
    supporting request understanding, planning, configured retries, unavailable marking,
    conflict resolution, and report generation.
    """
    parsed_preview = parse_research_request(query=research_request, symbol=symbol or None)
    clean_symbol = parsed_preview.resolved_symbol

    reset_llm_usage_tracker()
    t_start = time.perf_counter()

    initial_state: SupervisorGraphState = {
        "symbol": clean_symbol,
        "research_request": research_request or clean_symbol,
        "max_retries": max_retries,
        "next_worker": "",
        "parsed_request": None,
        "research_plan": [],
        "completed_workers": [],
        "unavailable_agents": [],
        "execution_trace": [],
        "node_latencies_ms": {},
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
        "validation_report": None,
        "generated_report": None,
        "investment_memo": "",
        "executive_summary": "",
    }

    final_state = supervisor_graph.invoke(initial_state)
    total_ms = round((time.perf_counter() - t_start) * 1000.0, 1)
    usage = get_llm_usage_snapshot()

    mode_label = (
        "Live Google Gemini AI + Quantitative Engine"
        if usage["llm_calls"] > 0
        else "Hybrid Quantitative + Local ML (Deterministic Fallback, $0 LLM Cost)"
    )

    perf_metrics = ResearchPerformanceMetrics(
        total_latency_ms=total_ms,
        total_latency_sec=round(total_ms / 1000.0, 2),
        node_latencies_ms=final_state.get("node_latencies_ms", {}),
        llm_calls=usage["llm_calls"],
        estimated_input_tokens=usage["estimated_input_tokens"],
        estimated_output_tokens=usage["estimated_output_tokens"],
        estimated_cost_usd=usage["estimated_cost_usd"],
        execution_mode=mode_label,
    )

    trace_models = [
        SupervisorTraceStep(
            step=item["step"],
            node=item["node"],
            role=item["role"],
            decision=item["decision"],
            latency_ms=item.get("latency_ms"),
            timestamp=item["timestamp"],
        )
        for item in final_state.get("execution_trace", [])
    ]

    plan_models = [
        ResearchPlanStep(**item)
        for item in final_state.get("research_plan", [])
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
        parsed_request=final_state.get("parsed_request"),
        research_plan=plan_models,
        unavailable_agents=final_state.get("unavailable_agents", []),
        execution_trace=trace_models,
        detected_conflicts=final_state["detected_conflicts"],
        conflict_resolutions=final_state["conflict_resolutions"],
        weekly_prediction=final_state["weekly_prediction"],
        validation_report=final_state["validation_report"],
        generated_report=final_state["generated_report"],
        performance_metrics=perf_metrics,
        investment_memo=final_state["investment_memo"],
        executive_summary=final_state["executive_summary"],
    )
