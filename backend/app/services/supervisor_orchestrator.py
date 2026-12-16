import logging
import time
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, TypedDict

from langgraph.graph import END, START, StateGraph

logger = logging.getLogger("stock_research.supervisor")


class SupervisorState(TypedDict, total=False):
    ticker: str
    market: str
    period: str
    research_goal: str
    current_price: float
    company_name: str
    max_retries: int
    requested_agents: List[str]
    plan_order: List[str]
    plan_steps: List[Dict[str, Any]]
    current_agent: Optional[str]
    next_action: str
    agent_statuses: Dict[str, str]
    attempts: Dict[str, int]
    agent_outputs: Dict[str, Dict[str, Any]]
    agent_errors: Dict[str, Optional[str]]
    validation_results: Dict[str, Dict[str, Any]]
    execution_log: List[Dict[str, Any]]
    conflicting_findings: List[Dict[str, Any]]
    limitations: List[str]
    final_report: Dict[str, Any]


class SupervisorOrchestrator:
    """
    Module 7: Supervisor Agent and Multi-Agent Orchestration using LangGraph.

    Graph workflow:
      START -> understand_and_plan -> supervisor_dispatch
      supervisor_dispatch --(conditional)--> [fundamental | technical | sentiment | risk] -> validate_and_recover -> supervisor_dispatch
      supervisor_dispatch --(when all complete/unavailable)--> final_synthesizer -> END
    """

    DEFAULT_AGENT_ORDER = ["fundamental", "technical", "sentiment", "risk"]

    AGENT_LABELS = {
        "fundamental": "Fundamental Agent",
        "technical": "Technical Agent",
        "sentiment": "News & Sentiment Agent",
        "risk": "Risk Management Agent",
    }

    REQUIRED_FIELDS: Dict[str, List[str]] = {
        "fundamental": ["agent_name", "health", "valuation_status", "summary"],
        "technical": ["agent_name", "overall_signal", "trend", "summary"],
        "sentiment": ["agent_name", "sentiment_score", "overall_sentiment", "summary"],
        "risk": ["agent_name", "risk_rating", "beta", "max_expected_drawdown", "summary"],
    }

    @classmethod
    def run(
        cls,
        ticker: str,
        market: str = "NSE",
        period: str = "6 Months",
        research_goal: Optional[str] = None,
        max_retries: int = 2,
        requested_agents: Optional[List[str]] = None,
        current_price: Optional[float] = None,
        company_name: Optional[str] = None,
        agent_runners: Optional[Dict[str, Callable[..., Dict[str, Any]]]] = None,
    ) -> Dict[str, Any]:
        """
        Compile and execute the LangGraph Supervisor StateGraph for a research request.
        Supports custom `agent_runners` injection for deterministic failure/retry testing.
        """
        from app.services.market_data_service import MASTER_EQUITY_CATALOG

        clean_ticker = ticker.strip().upper()
        clean_market = market.strip().upper()
        matched = next((s for s in MASTER_EQUITY_CATALOG if s["ticker"] == clean_ticker), None)
        resolved_price = (
            float(current_price)
            if current_price is not None and current_price > 0
            else float(matched["base_price"] if matched else 1500.0)
        )
        resolved_name = company_name or (matched["name"] if matched else f"{clean_ticker} Corporation")
        runners = agent_runners or {}

        graph = cls._build_graph(runners)
        initial_state: SupervisorState = {
            "ticker": clean_ticker,
            "market": clean_market,
            "period": period,
            "research_goal": (
                research_goal.strip()
                if research_goal and research_goal.strip()
                else f"Comprehensive multi-agent equity research on {clean_ticker} ({clean_market}) over {period}."
            ),
            "current_price": resolved_price,
            "company_name": resolved_name,
            "max_retries": max(0, min(int(max_retries), 5)),
            "requested_agents": requested_agents or list(cls.DEFAULT_AGENT_ORDER),
        }

        final_state = graph.invoke(initial_state, config={"recursion_limit": 50})
        return final_state["final_report"]

    @classmethod
    def _build_graph(
        cls, runners: Dict[str, Callable[..., Dict[str, Any]]]
    ):
        from app.services.agent_engine import (
            FundamentalAgent,
            TechnicalAgent,
            SentimentAgent,
            RiskAgent,
        )

        def _now_ts() -> str:
            return datetime.utcnow().isoformat() + "Z"

        def _log(
            state: SupervisorState,
            node: str,
            status: str,
            message: str,
            agent: Optional[str] = None,
            attempt: Optional[int] = None,
        ) -> List[Dict[str, Any]]:
            logs = list(state.get("execution_log") or [])
            logs.append({
                "step": len(logs) + 1,
                "timestamp": _now_ts(),
                "node": node,
                "agent": agent,
                "attempt": attempt,
                "status": status,
                "message": message,
            })
            return logs

        # --------------------------------------------------------------
        # NODE 1: Understand User Request & Plan Research Steps
        # --------------------------------------------------------------
        def understand_and_plan(state: SupervisorState) -> Dict[str, Any]:
            goal = state.get("research_goal", "")
            goal_lower = goal.lower()
            requested = [a.lower() for a in (state.get("requested_agents") or cls.DEFAULT_AGENT_ORDER)]

            # Always preserve canonical dependency order, keeping requested subset (plus risk if multi-agent)
            valid_agents = [a for a in cls.DEFAULT_AGENT_ORDER if a in requested]
            if not valid_agents:
                valid_agents = list(cls.DEFAULT_AGENT_ORDER)

            # Focus hint extracted from natural-language research goal
            focus_tags: List[str] = []
            if any(k in goal_lower for k in ["fundamental", "valuation", "earnings", "balance", "pe"]):
                focus_tags.append("Fundamental Valuation")
            if any(k in goal_lower for k in ["technical", "chart", "trend", "rsi", "macd", "momentum"]):
                focus_tags.append("Technical Momentum")
            if any(k in goal_lower for k in ["news", "sentiment", "announcement", "acquisition", "headline"]):
                focus_tags.append("News & Sentiment")
            if any(k in goal_lower for k in ["risk", "volatility", "drawdown", "conflict", "reliability"]):
                focus_tags.append("Risk & Reliability")
            if not focus_tags:
                focus_tags = ["Full 4-Agent Equity Coverage"]

            plan_steps = [
                {
                    "step_number": idx + 1,
                    "agent_key": ag,
                    "agent_name": cls.AGENT_LABELS[ag],
                    "objective": cls._describe_agent_objective(ag, state["ticker"], state["market"], state["period"]),
                    "max_attempts": state.get("max_retries", 2) + 1,
                }
                for idx, ag in enumerate(valid_agents)
            ]

            statuses = {ag: "Pending" for ag in valid_agents}
            attempts = {ag: 0 for ag in valid_agents}
            errors = {ag: None for ag in valid_agents}

            logs = _log(
                state,
                node="understand_and_plan",
                status="Planned",
                message=(
                    f"Parsed request for {state['ticker']} ({state['market']}, {state['period']}). "
                    f"Focus: {', '.join(focus_tags)}. Planned {len(valid_agents)} specialized agent steps "
                    f"(max_retries={state.get('max_retries', 2)})."
                ),
            )

            return {
                "plan_order": valid_agents,
                "plan_steps": plan_steps,
                "agent_statuses": statuses,
                "attempts": attempts,
                "agent_outputs": {},
                "agent_errors": errors,
                "validation_results": {},
                "conflicting_findings": [],
                "limitations": [],
                "execution_log": logs,
            }

        # --------------------------------------------------------------
        # NODE 2: Supervisor Router / Task Assignment
        # --------------------------------------------------------------
        def supervisor_dispatch(state: SupervisorState) -> Dict[str, Any]:
            statuses = state.get("agent_statuses", {})
            plan_order = state.get("plan_order", [])
            attempts = state.get("attempts", {})
            max_retries = state.get("max_retries", 2)

            next_agent: Optional[str] = None
            for ag in plan_order:
                st = statuses.get(ag)
                if st in ("Pending", "NeedsRetry"):
                    next_agent = ag
                    break

            if next_agent is None:
                logs = _log(
                    state,
                    node="supervisor_dispatch",
                    status="ReadyToSynthesize",
                    message="All planned agent steps reached terminal state (Completed or Unavailable). Triggering final report synthesis.",
                )
                return {"current_agent": None, "next_action": "synthesize", "execution_log": logs}

            next_attempt = attempts.get(next_agent, 0) + 1
            action_verb = "Retrying" if statuses.get(next_agent) == "NeedsRetry" else "Assigning"
            logs = _log(
                state,
                node="supervisor_dispatch",
                status="Dispatched",
                agent=next_agent,
                attempt=next_attempt,
                message=f"{action_verb} {cls.AGENT_LABELS[next_agent]} (attempt {next_attempt}/{max_retries + 1}).",
            )
            return {
                "current_agent": next_agent,
                "next_action": f"run_{next_agent}",
                "execution_log": logs,
            }

        # --------------------------------------------------------------
        # SPECIALIZED AGENT NODES (with error isolation, never crashing graph)
        # --------------------------------------------------------------
        def _execute_agent(state: SupervisorState, agent_key: str, fn: Callable[[], Dict[str, Any]]) -> Dict[str, Any]:
            attempts = dict(state.get("attempts") or {})
            attempts[agent_key] = attempts.get(agent_key, 0) + 1
            outputs = dict(state.get("agent_outputs") or {})
            errors = dict(state.get("agent_errors") or {})

            t0 = time.monotonic()
            try:
                result = fn()
                elapsed_ms = round((time.monotonic() - t0) * 1000, 1)
                if not isinstance(result, dict):
                    raise ValueError(f"{cls.AGENT_LABELS[agent_key]} returned non-dict payload ({type(result).__name__}).")
                outputs[agent_key] = result
                errors[agent_key] = None
                logs = _log(
                    state,
                    node=f"{agent_key}_node",
                    status="Executed",
                    agent=agent_key,
                    attempt=attempts[agent_key],
                    message=f"{cls.AGENT_LABELS[agent_key]} returned payload in {elapsed_ms} ms.",
                )
            except Exception as exc:
                elapsed_ms = round((time.monotonic() - t0) * 1000, 1)
                outputs[agent_key] = {}
                errors[agent_key] = str(exc)
                logs = _log(
                    state,
                    node=f"{agent_key}_node",
                    status="Error",
                    agent=agent_key,
                    attempt=attempts[agent_key],
                    message=f"{cls.AGENT_LABELS[agent_key]} failed on attempt {attempts[agent_key]} ({elapsed_ms} ms): {exc}",
                )

            return {
                "attempts": attempts,
                "agent_outputs": outputs,
                "agent_errors": errors,
                "execution_log": logs,
            }

        def fundamental_node(state: SupervisorState) -> Dict[str, Any]:
            runner = runners.get("fundamental") or (
                lambda t, m, p: FundamentalAgent.analyze(t, m, p)
            )
            return _execute_agent(
                state,
                "fundamental",
                lambda: runner(state["ticker"], state["market"], state["current_price"]),
            )

        def technical_node(state: SupervisorState) -> Dict[str, Any]:
            runner = runners.get("technical") or (
                lambda t, cp, per, m: TechnicalAgent.analyze(t, cp, per, market=m)
            )
            return _execute_agent(
                state,
                "technical",
                lambda: runner(state["ticker"], state["current_price"], state["period"], state["market"]),
            )

        def sentiment_node(state: SupervisorState) -> Dict[str, Any]:
            runner = runners.get("sentiment") or (
                lambda t, m: SentimentAgent.analyze(t, m)
            )
            return _execute_agent(
                state,
                "sentiment",
                lambda: runner(state["ticker"], state["market"]),
            )

        def risk_node(state: SupervisorState) -> Dict[str, Any]:
            outputs = state.get("agent_outputs") or {}
            statuses = state.get("agent_statuses") or {}

            # Pass upstream outputs only if available; otherwise pass explicit unavailable marker (no fabrication!)
            fund_arg = outputs.get("fundamental") if statuses.get("fundamental") == "Completed" else None
            tech_arg = outputs.get("technical") if statuses.get("technical") == "Completed" else None
            sent_arg = (
                outputs.get("sentiment")
                if statuses.get("sentiment") == "Completed"
                else {
                    "agent_name": "Sentiment Agent",
                    "overall_sentiment": "Unavailable",
                    "sentiment_score": "Unavailable",
                    "total_items_analyzed": 0,
                    "conflicts_and_uncertainties": [],
                }
            )

            runner = runners.get("risk") or (
                lambda t, cp, m, per, f, te, s: RiskAgent.analyze(
                    t, cp, m, period=per, fundamental=f, technical=te, sentiment=s
                )
            )
            return _execute_agent(
                state,
                "risk",
                lambda: runner(
                    state["ticker"],
                    state["current_price"],
                    state["market"],
                    state["period"],
                    fund_arg,
                    tech_arg,
                    sent_arg,
                ),
            )

        # --------------------------------------------------------------
        # NODE 4: Validate Structured Results & Handle Retries / Failures
        # --------------------------------------------------------------
        def validate_and_recover(state: SupervisorState) -> Dict[str, Any]:
            agent_key = state.get("current_agent")
            if not agent_key:
                return {}

            statuses = dict(state.get("agent_statuses") or {})
            attempts = state.get("attempts") or {}
            max_retries = state.get("max_retries", 2)
            outputs = dict(state.get("agent_outputs") or {})
            errors = dict(state.get("agent_errors") or {})
            validations = dict(state.get("validation_results") or {})
            limitations = list(state.get("limitations") or [])

            err = errors.get(agent_key)
            payload = outputs.get(agent_key) or {}

            is_valid, missing_keys, val_note = cls._validate_agent_output(agent_key, payload, err)

            attempt_num = attempts.get(agent_key, 1)
            max_attempts = max_retries + 1

            if is_valid:
                statuses[agent_key] = "Completed"
                validations[agent_key] = {
                    "is_valid": True,
                    "attempts_used": attempt_num,
                    "missing_fields": [],
                    "note": val_note,
                }
                logs = _log(
                    state,
                    node="validate_and_recover",
                    status="Validated",
                    agent=agent_key,
                    attempt=attempt_num,
                    message=f"{cls.AGENT_LABELS[agent_key]} passed structured validation on attempt {attempt_num}.",
                )
            elif attempt_num < max_attempts:
                statuses[agent_key] = "NeedsRetry"
                validations[agent_key] = {
                    "is_valid": False,
                    "attempts_used": attempt_num,
                    "missing_fields": missing_keys,
                    "note": val_note,
                }
                logs = _log(
                    state,
                    node="validate_and_recover",
                    status="RetryScheduled",
                    agent=agent_key,
                    attempt=attempt_num,
                    message=(
                        f"{cls.AGENT_LABELS[agent_key]} failed validation ({val_note}). "
                        f"Scheduling retry ({attempt_num}/{max_retries} retries used)."
                    ),
                )
            else:
                # Retries exhausted: mark Unavailable — NEVER invent fake data!
                statuses[agent_key] = "Unavailable"
                reason = err or val_note
                outputs[agent_key] = cls._build_unavailable_output(agent_key, reason, attempt_num)
                validations[agent_key] = {
                    "is_valid": False,
                    "attempts_used": attempt_num,
                    "missing_fields": missing_keys,
                    "note": f"Marked Unavailable after {attempt_num} attempt(s): {reason}",
                }
                limitations.append(
                    f"{cls.AGENT_LABELS[agent_key]} was unavailable after {attempt_num} attempt(s) ({reason}); "
                    f"no synthetic data was fabricated to fill this gap."
                )
                logs = _log(
                    state,
                    node="validate_and_recover",
                    status="MarkedUnavailable",
                    agent=agent_key,
                    attempt=attempt_num,
                    message=(
                        f"{cls.AGENT_LABELS[agent_key]} exhausted retry limit ({max_retries} retries). "
                        f"Marked Unavailable without fabricating data."
                    ),
                )

            return {
                "agent_statuses": statuses,
                "agent_outputs": outputs,
                "validation_results": validations,
                "limitations": limitations,
                "execution_log": logs,
            }

        # --------------------------------------------------------------
        # NODE 5: Conflict Aggregation & Final Report Synthesis
        # --------------------------------------------------------------
        def final_synthesizer(state: SupervisorState) -> Dict[str, Any]:
            ticker = state["ticker"]
            market = state["market"]
            period = state["period"]
            current_price = state["current_price"]
            outputs = state.get("agent_outputs") or {}
            statuses = state.get("agent_statuses") or {}
            attempts = state.get("attempts") or {}
            limitations = list(state.get("limitations") or [])

            fundamental = outputs.get("fundamental") or cls._build_unavailable_output("fundamental", "Not executed", 0)
            technical = outputs.get("technical") or cls._build_unavailable_output("technical", "Not executed", 0)
            sentiment = outputs.get("sentiment") or cls._build_unavailable_output("sentiment", "Not executed", 0)
            risk = outputs.get("risk") or cls._build_unavailable_output("risk", "Not executed", 0)

            conflicts = cls._collect_conflicts(ticker, statuses, fundamental, technical, sentiment, risk)

            # Algorithmic confidence score (adjusted honestly for Unavailable agents & conflicts)
            confidence = 86
            if statuses.get("fundamental") == "Completed" and "Undervalued" in str(fundamental.get("valuation_status", "")):
                confidence += 4
            if statuses.get("technical") == "Completed" and "Bullish" in str(technical.get("trend", "")):
                confidence += 3

            unavailable_agents = [cls.AGENT_LABELS[k] for k, v in statuses.items() if v == "Unavailable"]
            confidence -= len(unavailable_agents) * 8
            confidence -= sum(4 if c.get("severity") == "High" else 2 for c in conflicts)
            confidence = max(45, min(96, confidence))

            target_multiplier = 1.185 if confidence > 85 else (1.12 if confidence >= 72 else 1.05)
            target_price_val = round(current_price * target_multiplier, 2)
            upside_pct = round(((target_price_val - current_price) / current_price) * 100, 1) if current_price else 0.0

            if confidence >= 88 and not unavailable_agents:
                recommendation = "Strong Buy"
            elif confidence >= 70:
                recommendation = "Buy"
            else:
                recommendation = "Hold"

            # Add any Risk limitations without duplicates
            for lim in risk.get("uncertainty_and_limitations", []):
                if lim not in limitations:
                    limitations.append(lim)

            fund_health = fundamental.get("health", "Unavailable").lower()
            tech_trend = technical.get("trend", "Unavailable").lower()
            avail_note = (
                f" Note: {', '.join(unavailable_agents)} unavailable (not fabricated)."
                if unavailable_agents
                else ""
            )
            conflict_note = (
                f" Flagged {len(conflicts)} cross-agent conflict(s) for review."
                if conflicts
                else ""
            )

            executive_summary = (
                f"Multi-Agent consensus issues a {recommendation} on {ticker} ({market}) for a {period} horizon. "
                f"Underpinned by {fund_health} fundamentals and {tech_trend} momentum "
                f"with a 12-month target of {target_price_val} (+{upside_pct}% upside)."
                f"{conflict_note}{avail_note}"
            )

            logs = _log(
                state,
                node="final_synthesizer",
                status="Completed",
                message=(
                    f"Generated final report: {recommendation} (Confidence: {confidence}%, "
                    f"Conflicts: {len(conflicts)}, Unavailable: {len(unavailable_agents)})."
                ),
            )

            total_steps = len(state.get("plan_order") or [])
            completed_count = sum(1 for v in statuses.values() if v == "Completed")
            unavailable_count = sum(1 for v in statuses.values() if v == "Unavailable")
            total_retries = sum(max(0, attempts.get(k, 1) - 1) for k in (state.get("plan_order") or []))

            orchestration_meta = {
                "engine": "LangGraph StateGraph Supervisor",
                "research_goal": state.get("research_goal"),
                "max_retries_configured": state.get("max_retries", 2),
                "total_planned_agents": total_steps,
                "completed_agents_count": completed_count,
                "unavailable_agents_count": unavailable_count,
                "unavailable_agents": unavailable_agents,
                "total_retries_performed": total_retries,
                "progress_pct": 100.0,
                "plan_steps": state.get("plan_steps", []),
                "agent_statuses": statuses,
                "attempts": attempts,
                "validation_results": state.get("validation_results", {}),
                "conflicting_findings": conflicts,
                "limitations": limitations,
                "execution_log": logs,
                "completed_at": _now_ts(),
            }

            final_report = {
                "ticker": ticker,
                "company_name": state.get("company_name", ticker),
                "market": market,
                "period": period,
                "current_price": current_price,
                "recommendation": recommendation,
                "confidence_score": f"{confidence}%",
                "target_price": f"{target_price_val} (+{upside_pct}% upside)",
                "time_horizon": period,
                "executive_summary": executive_summary,
                "limitations": limitations,
                "conflicting_findings": conflicts,
                "orchestration": orchestration_meta,
                "agents": {
                    "FundamentalAgent": fundamental,
                    "TechnicalAgent": technical,
                    "SentimentAgent": sentiment,
                    "RiskAgent": risk,
                },
            }

            return {"final_report": final_report, "conflicting_findings": conflicts, "execution_log": logs}

        # Build & compile LangGraph StateGraph
        builder = StateGraph(SupervisorState)
        builder.add_node("understand_and_plan", understand_and_plan)
        builder.add_node("supervisor_dispatch", supervisor_dispatch)
        builder.add_node("fundamental_node", fundamental_node)
        builder.add_node("technical_node", technical_node)
        builder.add_node("sentiment_node", sentiment_node)
        builder.add_node("risk_node", risk_node)
        builder.add_node("validate_and_recover", validate_and_recover)
        builder.add_node("final_synthesizer", final_synthesizer)

        builder.add_edge(START, "understand_and_plan")
        builder.add_edge("understand_and_plan", "supervisor_dispatch")
        builder.add_conditional_edges(
            "supervisor_dispatch",
            lambda s: s.get("next_action", "synthesize"),
            {
                "run_fundamental": "fundamental_node",
                "run_technical": "technical_node",
                "run_sentiment": "sentiment_node",
                "run_risk": "risk_node",
                "synthesize": "final_synthesizer",
            },
        )
        builder.add_edge("fundamental_node", "validate_and_recover")
        builder.add_edge("technical_node", "validate_and_recover")
        builder.add_edge("sentiment_node", "validate_and_recover")
        builder.add_edge("risk_node", "validate_and_recover")
        builder.add_edge("validate_and_recover", "supervisor_dispatch")
        builder.add_edge("final_synthesizer", END)

        return builder.compile()

    # ------------------------------------------------------------------
    # Validation, Failure Representation & Conflict Helpers
    # ------------------------------------------------------------------
    @classmethod
    def _validate_agent_output(
        cls, agent_key: str, payload: Dict[str, Any], error: Optional[str]
    ) -> tuple[bool, List[str], str]:
        if error:
            return False, [], f"Execution error: {error}"
        if not payload:
            return False, cls.REQUIRED_FIELDS.get(agent_key, []), "Empty output returned"

        # Allow agents to self-report failed retrieval / unavailable status
        if str(payload.get("status", "")).lower() in ("failed", "error", "unavailable"):
            return False, [], payload.get("error") or "Agent reported failed/unavailable status"

        req = cls.REQUIRED_FIELDS.get(agent_key, [])
        missing = [k for k in req if payload.get(k) in (None, "", [])]
        if missing:
            return False, missing, f"Incomplete structured output; missing required field(s): {', '.join(missing)}"

        # For Sentiment / News Agent, verify retrieval produced usable articles or explicit summary
        if agent_key == "sentiment":
            total_items = payload.get("total_items_analyzed")
            has_news = bool(payload.get("news_articles") or payload.get("official_announcements") or payload.get("key_events"))
            if total_items == 0 and not has_news:
                return False, ["news_articles"], "News & Sentiment retrieval returned zero items"

        return True, [], "All required structured fields present and non-empty."

    @classmethod
    def _build_unavailable_output(cls, agent_key: str, reason: str, attempts_used: int) -> Dict[str, Any]:
        label = cls.AGENT_LABELS.get(agent_key, agent_key)
        base = {
            "agent_name": label,
            "status": "Unavailable",
            "available": False,
            "attempts_used": attempts_used,
            "error_reason": reason,
            "summary": f"{label} analysis is unavailable ({reason}). No fabricated data was generated.",
        }
        if agent_key == "fundamental":
            base.update({"health": "Unavailable", "valuation_status": "Unavailable", "pe_ratio": "N/A", "revenue_growth": "N/A"})
        elif agent_key == "technical":
            base.update({"trend": "Unavailable", "overall_signal": "Unavailable", "rsi_14": "N/A"})
        elif agent_key == "sentiment":
            base.update({
                "sentiment_score": "Unavailable",
                "overall_sentiment": "Unavailable",
                "institutional_flow": "Unavailable",
                "news_catalyst": f"News retrieval unavailable ({reason}).",
                "total_items_analyzed": 0,
                "news_articles": [],
                "official_announcements": [],
                "conflicts_and_uncertainties": [],
                "sources": [],
            })
        elif agent_key == "risk":
            base.update({
                "risk_rating": "Unavailable",
                "beta": "N/A",
                "max_expected_drawdown": "N/A",
                "conflicting_findings": [],
                "uncertainty_and_limitations": [f"Risk agent unavailable ({reason})."],
            })
        return base

    @staticmethod
    def _describe_agent_objective(agent_key: str, ticker: str, market: str, period: str) -> str:
        return {
            "fundamental": f"Evaluate financial health, ratios, and valuation for {ticker} ({market}).",
            "technical": f"Analyze {period} price trend, SMA/EMA, RSI, MACD, and volatility for {ticker}.",
            "sentiment": f"Retrieve permitted financial news, official announcements, and sentiment for {ticker}.",
            "risk": f"Compute volatility, max drawdown, cross-agent conflicts, and reliability for {ticker}.",
        }.get(agent_key, f"Run {agent_key} for {ticker}.")

    @staticmethod
    def _collect_conflicts(
        ticker: str,
        statuses: Dict[str, str],
        fundamental: Dict[str, Any],
        technical: Dict[str, Any],
        sentiment: Dict[str, Any],
        risk: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        if statuses.get("risk") == "Completed" and isinstance(risk.get("conflicting_findings"), list):
            return list(risk["conflicting_findings"])

        # Fallback cross-agent conflict check if Risk Agent itself was unavailable or skipped
        from app.services.risk_analyzer import RiskAnalysisEngine

        return RiskAnalysisEngine._detect_cross_agent_conflicts(
            ticker=ticker,
            fundamental=fundamental if statuses.get("fundamental") == "Completed" else {},
            technical=technical if statuses.get("technical") == "Completed" else {},
            sentiment=sentiment if statuses.get("sentiment") == "Completed" else {"overall_sentiment": "Neutral"},
        )
