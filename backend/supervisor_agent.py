import re
from datetime import datetime, timezone
from typing import TypedDict, Optional, List, Dict, Any

from langgraph.graph import StateGraph, START, END

from forecast_agent import run_price_forecast, resolve_symbol
from news_sentiment_agent import run_news_sentiment_analysis
from risk_analysis_agent import run_risk_analysis
from langgraph_agent import fundamental_node, technical_node


ALL_AGENTS = ["fundamental", "technical", "forecast", "news", "risk"]


class SupervisorState(TypedDict, total=False):
    # User request inputs
    user_query: str
    symbol: str
    market: str
    horizon: str
    max_retries: int

    # Supervisor planning & tracking
    research_plan: List[str]
    next_agent: str
    task_status: Dict[str, str]          # pending | completed | failed | unavailable
    retry_counts: Dict[str, int]
    validation_errors: Dict[str, str]
    execution_log: List[Dict[str, Any]]

    # Specialized agent outputs
    resolved_symbol: str
    company_name: str
    sector: str
    currency: str
    fundamental_output: Optional[Dict[str, Any]]
    technical_output: Optional[Dict[str, Any]]
    forecast_output: Optional[Dict[str, Any]]
    news_output: Optional[Dict[str, Any]]
    risk_output: Optional[Dict[str, Any]]

    # Final synthesized report
    conflicts: List[Dict[str, str]]
    unavailable_agents: List[str]
    final_report: Dict[str, Any]


def _log_event(state: SupervisorState, actor: str, status: str, detail: str) -> List[Dict[str, Any]]:
    log = list(state.get("execution_log", []))
    log.append({
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "actor": actor,
        "status": status,
        "detail": detail,
    })
    return log


def _plan_from_query(user_query: str) -> List[str]:
    """Understand the user's research request and plan required agent steps."""
    q = (user_query or "").lower().strip()
    if not q or any(k in q for k in ("full", "complete", "all", "comprehensive", "research", "report")):
        return list(ALL_AGENTS)

    planned: List[str] = []
    if any(k in q for k in ("fundamental", "valuation", "pe", "roe", "profit", "financial")):
        planned.append("fundamental")
    if any(k in q for k in ("technical", "rsi", "sma", "trend", "chart", "momentum")):
        planned.append("technical")
    if any(k in q for k in ("forecast", "predict", "price", "target", "1w", "1m", "future")):
        planned.append("forecast")
    if any(k in q for k in ("news", "sentiment", "headline", "event", "media")):
        planned.append("news")
    if any(k in q for k in ("risk", "volatility", "drawdown", "conflict", "scenario")):
        planned.append("risk")

    # Always include risk at the end if 2+ agents are planned so conflicts are checked
    if len(planned) >= 2 and "risk" not in planned:
        planned.append("risk")

    return planned if planned else list(ALL_AGENTS)


def planner_node(state: SupervisorState) -> Dict[str, Any]:
    """Step 1: Parse request, resolve symbol, and build the execution plan."""
    symbol = state["symbol"].strip().upper()
    market = state.get("market", "NSE").strip().upper()
    user_query = state.get("user_query") or f"Full multi-agent research report for {symbol}"
    horizon = state.get("horizon", "1w")
    max_retries = int(state.get("max_retries", 2))

    # Infer horizon from query if user explicitly mentions 1 month
    if re.search(r"\b(1\s*month|1m|monthly|30\s*days)\b", user_query.lower()):
        horizon = "1m"

    resolved = resolve_symbol(symbol, market)
    plan = _plan_from_query(user_query)

    task_status = {step: "pending" for step in plan}
    retry_counts = {step: 0 for step in plan}

    log = _log_event(
        state,
        actor="supervisor_planner",
        status="planned",
        detail=f"Planned {len(plan)} step(s) for {resolved} ({horizon}): {', '.join(plan)} (max_retries={max_retries}).",
    )

    return {
        "symbol": symbol,
        "market": market,
        "resolved_symbol": resolved,
        "horizon": horizon,
        "max_retries": max_retries,
        "research_plan": plan,
        "task_status": task_status,
        "retry_counts": retry_counts,
        "validation_errors": {},
        "execution_log": log,
    }


def supervisor_node(state: SupervisorState) -> Dict[str, Any]:
    """Central Supervisor: tracks progress, retries failed steps up to limit, or triggers final report."""
    plan = state.get("research_plan", list(ALL_AGENTS))
    task_status = dict(state.get("task_status", {}))
    retry_counts = dict(state.get("retry_counts", {}))
    max_retries = int(state.get("max_retries", 2))
    log = list(state.get("execution_log", []))

    for step in plan:
        status = task_status.get(step, "pending")
        if status == "pending":
            log.append({
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "actor": "supervisor",
                "status": "dispatching",
                "detail": f"Assigning task to {step}_agent.",
            })
            return {"next_agent": step, "task_status": task_status, "execution_log": log}

        if status == "failed":
            attempts = retry_counts.get(step, 0)
            if attempts < max_retries:
                retry_counts[step] = attempts + 1
                log.append({
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "actor": "supervisor",
                    "status": "retrying",
                    "detail": f"Retrying {step}_agent (attempt {retry_counts[step]}/{max_retries}).",
                })
                return {
                    "next_agent": step,
                    "retry_counts": retry_counts,
                    "task_status": task_status,
                    "execution_log": log,
                }
            else:
                # Never invent data: explicitly mark as unavailable
                task_status[step] = "unavailable"
                log.append({
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "actor": "supervisor",
                    "status": "marked_unavailable",
                    "detail": f"{step}_agent exhausted {max_retries} retries. Marked unavailable (no synthetic data generated).",
                })

    log.append({
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "actor": "supervisor",
        "status": "ready_for_report",
        "detail": "All planned steps resolved. Triggering final_report_node.",
    })
    return {
        "next_agent": "final_report",
        "task_status": task_status,
        "retry_counts": retry_counts,
        "execution_log": log,
    }


def _route_from_supervisor(state: SupervisorState) -> str:
    return state.get("next_agent", "final_report")


# --- SPECIALIZED WORKER NODES WITH STRUCTURED VALIDATION ---

def fundamental_worker(state: SupervisorState) -> Dict[str, Any]:
    task_status = dict(state.get("task_status", {}))
    errors = dict(state.get("validation_errors", {}))
    try:
        res = fundamental_node({
            "symbol": state["symbol"],
            "market": state["market"],
            "execution_trace": [],
        })
        if not res or "fundamental_signal" not in res:
            raise ValueError("Missing fundamental_signal in structured output.")
        task_status["fundamental"] = "completed"
        log = _log_event(state, "fundamental_agent", "completed", f"Signal: {res['fundamental_signal']}")
        return {
            "company_name": res.get("company_name", state["symbol"]),
            "sector": res.get("sector", "General"),
            "currency": res.get("currency", "INR"),
            "fundamental_output": {
                "signal": res["fundamental_signal"],
                "data": res["fundamental_data"],
            },
            "task_status": task_status,
            "execution_log": log,
        }
    except Exception as exc:
        task_status["fundamental"] = "failed"
        errors["fundamental"] = str(exc)
        log = _log_event(state, "fundamental_agent", "failed", str(exc))
        return {"task_status": task_status, "validation_errors": errors, "execution_log": log}


def technical_worker(state: SupervisorState) -> Dict[str, Any]:
    task_status = dict(state.get("task_status", {}))
    errors = dict(state.get("validation_errors", {}))
    try:
        res = technical_node({
            "resolved_symbol": state["resolved_symbol"],
            "execution_trace": [],
        })
        if not res or "technical_signal" not in res:
            raise ValueError("Missing technical_signal in structured output.")
        task_status["technical"] = "completed"
        log = _log_event(state, "technical_agent", "completed", f"Signal: {res['technical_signal']}")
        return {
            "technical_output": {
                "signal": res["technical_signal"],
                "data": res["technical_data"],
            },
            "task_status": task_status,
            "execution_log": log,
        }
    except Exception as exc:
        task_status["technical"] = "failed"
        errors["technical"] = str(exc)
        log = _log_event(state, "technical_agent", "failed", str(exc))
        return {"task_status": task_status, "validation_errors": errors, "execution_log": log}


def forecast_worker(state: SupervisorState) -> Dict[str, Any]:
    task_status = dict(state.get("task_status", {}))
    errors = dict(state.get("validation_errors", {}))
    try:
        res = run_price_forecast(
            symbol=state["symbol"],
            market=state["market"],
            horizon=state.get("horizon", "1w"),
        )
        if not res or "forecast_summary" not in res:
            raise ValueError("Missing forecast_summary in structured output.")
        task_status["forecast"] = "completed"
        growth = res["forecast_summary"]["expected_growth_pct"]
        log = _log_event(state, "forecast_agent", "completed", f"Projected move: {growth}%")
        return {
            "forecast_output": res,
            "company_name": state.get("company_name") or res["metadata"]["company_name"],
            "currency": state.get("currency") or res["metadata"]["currency"],
            "task_status": task_status,
            "execution_log": log,
        }
    except Exception as exc:
        task_status["forecast"] = "failed"
        errors["forecast"] = str(exc)
        log = _log_event(state, "forecast_agent", "failed", str(exc))
        return {"task_status": task_status, "validation_errors": errors, "execution_log": log}


def news_worker(state: SupervisorState) -> Dict[str, Any]:
    task_status = dict(state.get("task_status", {}))
    errors = dict(state.get("validation_errors", {}))
    try:
        res = run_news_sentiment_analysis(
            symbol=state["symbol"],
            market=state["market"],
            max_articles=8,
        )
        if not res or "overall_sentiment" not in res:
            raise ValueError("Missing overall_sentiment in structured output.")
        if res.get("total_articles", 0) == 0:
            raise ValueError("No recent news articles retrieved for this symbol.")
        task_status["news"] = "completed"
        log = _log_event(
            state,
            "news_agent",
            "completed",
            f"Sentiment: {res['overall_sentiment']} ({res['total_articles']} articles)",
        )
        return {
            "news_output": res,
            "task_status": task_status,
            "execution_log": log,
        }
    except Exception as exc:
        task_status["news"] = "failed"
        errors["news"] = str(exc)
        log = _log_event(state, "news_agent", "failed", str(exc))
        return {"task_status": task_status, "validation_errors": errors, "execution_log": log}


def risk_worker(state: SupervisorState) -> Dict[str, Any]:
    task_status = dict(state.get("task_status", {}))
    errors = dict(state.get("validation_errors", {}))
    try:
        fund_sig = (state.get("fundamental_output") or {}).get("signal")
        tech_sig = (state.get("technical_output") or {}).get("signal")
        news_out = state.get("news_output") or {}
        news_sig = news_out.get("overall_sentiment")
        news_conflict = (news_out.get("conflicting_reports") or {}).get("has_conflict", False)
        news_count = news_out.get("total_articles")
        forecast_growth = (
            (state.get("forecast_output") or {})
            .get("forecast_summary", {})
            .get("expected_growth_pct")
        )

        res = run_risk_analysis(
            symbol=state["symbol"],
            market=state["market"],
            fundamental_signal=fund_sig,
            technical_signal=tech_sig,
            news_sentiment_signal=news_sig,
            forecast_growth_pct=forecast_growth,
            news_has_conflict=news_conflict,
            news_article_count=news_count,
        )
        if not res or "overall_risk_level" not in res:
            raise ValueError("Missing overall_risk_level in structured output.")
        task_status["risk"] = "completed"
        log = _log_event(
            state,
            "risk_agent",
            "completed",
            f"Risk: {res['overall_risk_level']} ({res['risk_score']}/100), Conflicts: {len(res['agent_conflicts'])}",
        )
        return {
            "risk_output": res,
            "task_status": task_status,
            "execution_log": log,
        }
    except Exception as exc:
        task_status["risk"] = "failed"
        errors["risk"] = str(exc)
        log = _log_event(state, "risk_agent", "failed", str(exc))
        return {"task_status": task_status, "validation_errors": errors, "execution_log": log}


def final_report_node(state: SupervisorState) -> Dict[str, Any]:
    """Synthesize validated agent outputs, flag conflicts, and report unavailable sections transparently."""
    task_status = state.get("task_status", {})
    unavailable = [k for k, v in task_status.items() if v == "unavailable"]
    completed = [k for k, v in task_status.items() if v == "completed"]

    risk_out = state.get("risk_output") or {}
    conflicts = list(risk_out.get("agent_conflicts", []))

    fund_sig = (state.get("fundamental_output") or {}).get("signal", "Unavailable")
    tech_sig = (state.get("technical_output") or {}).get("signal", "Unavailable")
    news_sig = (state.get("news_output") or {}).get("overall_sentiment", "Unavailable")
    forecast_summary = (state.get("forecast_output") or {}).get("forecast_summary")
    risk_level = risk_out.get("overall_risk_level", "Unavailable")

    # Determine synthesized stance
    bullish_votes = 0
    bearish_votes = 0
    if fund_sig == "Strong":
        bullish_votes += 1
    elif "Weak" in fund_sig:
        bearish_votes += 1

    if tech_sig == "Upward Trend":
        bullish_votes += 1
    elif tech_sig == "Downside Trend":
        bearish_votes += 1

    if "Positive" in news_sig:
        bullish_votes += 1
    elif "Negative" in news_sig:
        bearish_votes += 1

    if forecast_summary:
        if forecast_summary["expected_growth_pct"] >= 2.0:
            bullish_votes += 1
        elif forecast_summary["expected_growth_pct"] <= -2.0:
            bearish_votes += 1

    if conflicts:
        overall_stance = "Cautious / Mixed (Conflicting Signals)"
    elif bullish_votes >= 3:
        overall_stance = "Constructive / Bullish"
    elif bearish_votes >= 3:
        overall_stance = "Defensive / Bearish"
    else:
        overall_stance = "Neutral / Watch"

    company_name = state.get("company_name") or state["symbol"]
    unavail_note = (
        f" Unavailable modules (not fabricated): {', '.join(unavailable)}."
        if unavailable
        else " All planned agents completed and passed validation."
    )

    executive_summary = (
        f"Supervisor orchestrated {len(completed)}/{len(state.get('research_plan', []))} agents for "
        f"{company_name} ({state['resolved_symbol']}). Overall stance: {overall_stance}. "
        f"Fundamental: {fund_sig} | Technical: {tech_sig} | News: {news_sig} | Risk: {risk_level}."
        f"{unavail_note}"
    )

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "user_query": state.get("user_query"),
        "symbol": state["symbol"],
        "resolved_symbol": state["resolved_symbol"],
        "company_name": company_name,
        "market": state["market"],
        "sector": state.get("sector", "General"),
        "currency": state.get("currency", "INR"),
        "horizon": state.get("horizon", "1w"),
        "overall_stance": overall_stance,
        "executive_summary": executive_summary,
        "research_plan": state.get("research_plan", []),
        "task_status": task_status,
        "retry_counts": state.get("retry_counts", {}),
        "unavailable_agents": unavailable,
        "validation_errors": state.get("validation_errors", {}),
        "conflicts": conflicts,
        "sections": {
            "fundamental": state.get("fundamental_output"),
            "technical": state.get("technical_output"),
            "forecast": state.get("forecast_output"),
            "news": state.get("news_output"),
            "risk": state.get("risk_output"),
        },
        "execution_log": state.get("execution_log", []),
    }

    log = _log_event(state, "final_report_node", "completed", f"Final report generated ({overall_stance}).")
    report["execution_log"] = log

    return {
        "conflicts": conflicts,
        "unavailable_agents": unavailable,
        "final_report": report,
        "execution_log": log,
    }


def _build_supervisor_graph():
    builder = StateGraph(SupervisorState)

    builder.add_node("planner", planner_node)
    builder.add_node("supervisor", supervisor_node)
    builder.add_node("fundamental", fundamental_worker)
    builder.add_node("technical", technical_worker)
    builder.add_node("forecast", forecast_worker)
    builder.add_node("news", news_worker)
    builder.add_node("risk", risk_worker)
    builder.add_node("final_report", final_report_node)

    builder.add_edge(START, "planner")
    builder.add_edge("planner", "supervisor")

    builder.add_conditional_edges(
        "supervisor",
        _route_from_supervisor,
        {
            "fundamental": "fundamental",
            "technical": "technical",
            "forecast": "forecast",
            "news": "news",
            "risk": "risk",
            "final_report": "final_report",
        },
    )

    for worker in ALL_AGENTS:
        builder.add_edge(worker, "supervisor")

    builder.add_edge("final_report", END)
    return builder.compile()


SUPERVISOR_GRAPH = _build_supervisor_graph()


def run_supervisor_research(
    symbol: str,
    market: str = "NSE",
    user_query: str = "",
    horizon: str = "1w",
    max_retries: int = 2,
) -> Dict[str, Any]:
    """Run the full LangGraph Supervisor orchestration for a user research request."""
    initial_state: SupervisorState = {
        "symbol": symbol.strip().upper(),
        "market": market.strip().upper(),
        "user_query": user_query or f"Full multi-agent research report for {symbol.strip().upper()}",
        "horizon": horizon,
        "max_retries": max_retries,
        "execution_log": [],
    }
    final_state = SUPERVISOR_GRAPH.invoke(initial_state)
    return final_state["final_report"]