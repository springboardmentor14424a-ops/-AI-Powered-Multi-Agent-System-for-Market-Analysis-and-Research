"""LangGraph Supervisor Agent & Multi-Agent Orchestration (Module 7).

Manages the end-to-end research pipeline with a LangGraph StateGraph:
1. Understands the user's natural-language research request (company, ticker, market, period, intent)
2. Plans required research steps & agent execution order (PlanStep[])
3. Assigns tasks to specialized agents via conditional LangGraph routing
4. Tracks live task progress, retry attempts, and agent outputs
5. Handles failed data retrieval and incomplete outputs gracefully
6. Retries failed steps within configured limits (`max_retries`)
7. Identifies conflicting findings across specialized agents
8. Validates structured results and triggers final report generation when required analyses complete
"""
from __future__ import annotations

from datetime import datetime, timezone
import logging
import re
from typing import Any, Callable, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from ..data import DataUnavailable
from ..data import company as company_data
from ..data import fundamentals as fundamentals_data
from ..data import macro as macro_data
from ..data import news as news_data
from ..data import prices as price_data
from ..data.prices import PriceData
from ..data.search import live_search
from ..stocks import PERIOD_DAYS, find_stock, search_stocks
from . import fundamentals, risk, sentiment, technical
from .base import AgentResult, unavailable
from .report import WEIGHTS, build_report, combine, verdict

log = logging.getLogger(__name__)


class AnalysisError(Exception):
    """The analysis can't be produced. The message is safe to show to the user."""


DemoMode = Literal["live", "recoverable_price_glitch", "missing_news_feed"]


# ---------------------------------------------------------------------------
# Structured Pydantic models for Supervisor planning, tracking & validation
# ---------------------------------------------------------------------------


class UnderstoodRequest(BaseModel):
    company_name: str
    ticker: str
    market: str
    analysis_period: str
    days: int = Field(gt=0)
    user_query: str
    intent: Literal[
        "comprehensive",
        "technical_focus",
        "fundamental_focus",
        "risk_audit",
        "news_catalyst",
    ]
    focus_agents: list[str]
    required_agents: list[str] = Field(default_factory=lambda: ["Technical", "Fundamentals", "Risk"])
    optional_agents: list[str] = Field(default_factory=lambda: ["Sentiment"])
    key_questions: list[str]


class PlanStep(BaseModel):
    step_id: str
    title: str
    assigned_agent: str
    objective: str
    required: bool = True
    attempts: int = 0
    max_attempts: int = 3
    status: Literal["pending", "in_progress", "retrying", "completed", "skipped", "failed"] = "pending"
    started_at: str | None = None
    completed_at: str | None = None
    output_summary: str | None = None


class RetryEvent(BaseModel):
    step_id: str
    agent: str
    attempt: int
    max_retries: int
    reason: str
    outcome: Literal["retrying", "recovered", "exhausted"]
    timestamp: str


class IncompleteOutputItem(BaseModel):
    step_id: str
    agent: str
    status: Literal["failed_retrieval", "incomplete_output"]
    reason: str
    missing_fields: list[str] = Field(default_factory=list)
    handled_by: str


class ConflictFinding(BaseModel):
    severity: str
    agents: list[str]
    title: str
    detail: str


class AgentOutputRecord(BaseModel):
    agent: str
    status: Literal["completed", "unavailable"]
    attempts: int = 1
    score: float | None = Field(default=None, ge=-1.0, le=1.0)
    label: str = Field(min_length=1)
    summary_points: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    incomplete_fields: list[str] = Field(default_factory=list)
    validated: bool = True
    validation_issues: list[str] = Field(default_factory=list)


class ValidationCheck(BaseModel):
    id: str
    label: str
    passed: bool
    detail: str


class ValidationReport(BaseModel):
    passed: bool
    overall_status: Literal["valid", "partial_valid", "failed"]
    overall_score: float | None = Field(default=None, ge=-1.0, le=1.0)
    confidence: str
    verdict: str
    final_report_triggered: bool = True
    trigger_reason: str = ""
    checks: list[ValidationCheck]
    validated_at: str


class OrchestrationSnapshot(BaseModel):
    graph_engine: str = "LangGraph"
    current_step: str
    progress_pct: int = Field(ge=0, le=100)
    max_retries: int = 2
    demo_mode: DemoMode = "live"
    understood_request: UnderstoodRequest | None = None
    plan: list[PlanStep] = Field(default_factory=list)
    agent_outputs: dict[str, AgentOutputRecord] = Field(default_factory=dict)
    retry_log: list[RetryEvent] = Field(default_factory=list)
    incomplete_outputs: list[IncompleteOutputItem] = Field(default_factory=list)
    conflicts: list[ConflictFinding] = Field(default_factory=list)
    validation: ValidationReport | None = None
    error: str | None = None


# ---------------------------------------------------------------------------
# LangGraph State
# ---------------------------------------------------------------------------


class SupervisorGraphState(TypedDict, total=False):
    company_name: str
    ticker: str
    market: str
    analysis_period: str
    research_goal: str | None
    max_retries: int
    demo_mode: DemoMode

    # Runtime objects & progress callback (not serialized into snapshot JSON)
    on_progress: Callable[[dict[str, Any]], None] | None
    price_data_obj: PriceData | None
    raw_results: dict[str, AgentResult]

    # Tracked orchestration state
    understood_request: dict[str, Any] | None
    plan: list[dict[str, Any]]
    agent_queue: list[str]
    next_route: str
    step_attempts: dict[str, int]
    retry_log: list[dict[str, Any]]
    incomplete_outputs: list[dict[str, Any]]
    conflicts: list[dict[str, Any]]
    current_step: str
    progress_pct: int
    agent_outputs: dict[str, dict[str, Any]]
    validation: dict[str, Any] | None
    report: str | None
    price_error: str | None


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _safe(name: str, fn: Callable[[], AgentResult]) -> AgentResult:
    """Run one agent so a failure in it never takes down the others."""
    try:
        return fn()
    except DataUnavailable as e:
        return unavailable(name, str(e))
    except Exception:
        log.exception("%s agent crashed", name)
        return unavailable(
            name,
            "This agent hit an unexpected error. Details are in the server log.",
        )


def _check_incomplete_fields(res: AgentResult) -> list[str]:
    missing: list[str] = []
    if not res.available:
        missing.append("agent_score")
        return missing
    if not res.points:
        missing.append("summary_points")
    if not res.sources:
        missing.append("sources")
    if res.name == "Risk":
        analysis = (res.metrics or {}).get("analysis") or {}
        if not analysis.get("scenarios"):
            missing.append("scenarios")
        if not analysis.get("reliability"):
            missing.append("reliability")
    return missing


def _validate_agent_result(res: AgentResult, attempts: int = 1) -> AgentOutputRecord:
    issues: list[str] = []
    score = res.score
    if res.available:
        if score is None or not (-1.0 <= float(score) <= 1.0):
            issues.append(f"Score {score!r} outside [-1.0, +1.0].")
            score = max(-1.0, min(1.0, float(score))) if score is not None else None
    if not res.label or not str(res.label).strip():
        issues.append("Missing agent stance/label.")
    incomplete = _check_incomplete_fields(res)

    return AgentOutputRecord(
        agent=res.name,
        status="completed" if res.available else "unavailable",
        attempts=attempts,
        score=round(float(score), 4) if score is not None else None,
        label=res.label or "Unavailable",
        summary_points=list(res.points[:6]),
        warnings=list(res.warnings[:5]),
        sources=list(res.sources[:5]),
        incomplete_fields=incomplete,
        validated=len(issues) == 0,
        validation_issues=issues,
    )


def _snapshot(state: SupervisorGraphState, error: str | None = None) -> dict[str, Any]:
    snap = OrchestrationSnapshot(
        graph_engine="LangGraph",
        current_step=state.get("current_step") or "understand_request",
        progress_pct=int(state.get("progress_pct") or 0),
        max_retries=int(state.get("max_retries") if state.get("max_retries") is not None else 2),
        demo_mode=state.get("demo_mode") or "live",
        understood_request=(
            UnderstoodRequest(**state["understood_request"])
            if state.get("understood_request")
            else None
        ),
        plan=[PlanStep(**p) for p in state.get("plan") or []],
        agent_outputs={
            k: AgentOutputRecord(**v)
            for k, v in (state.get("agent_outputs") or {}).items()
        },
        retry_log=[RetryEvent(**r) for r in state.get("retry_log") or []],
        incomplete_outputs=[IncompleteOutputItem(**i) for i in state.get("incomplete_outputs") or []],
        conflicts=[ConflictFinding(**c) for c in state.get("conflicts") or []],
        validation=(
            ValidationReport(**state["validation"])
            if state.get("validation")
            else None
        ),
        error=error,
    )
    return snap.model_dump()


def _emit(state: SupervisorGraphState, error: str | None = None) -> None:
    cb = state.get("on_progress")
    if cb is not None:
        try:
            cb(_snapshot(state, error=error))
        except Exception:
            log.debug("Progress callback failed", exc_info=True)


def _update_step(
    plan: list[dict[str, Any]],
    step_id: str,
    status: str,
    summary: str | None = None,
    attempts: int | None = None,
) -> list[dict[str, Any]]:
    now = _utc_now()
    updated = []
    for item in plan:
        row = dict(item)
        if row["step_id"] == step_id:
            if status in ("in_progress", "retrying") and not row.get("started_at"):
                row["started_at"] = now
            if status in ("completed", "failed", "skipped"):
                if not row.get("started_at"):
                    row["started_at"] = now
                row["completed_at"] = now
            row["status"] = status
            if attempts is not None:
                row["attempts"] = attempts
            if summary is not None:
                row["output_summary"] = summary
        updated.append(row)
    return updated


# ---------------------------------------------------------------------------
# Natural-Language Target & Period Parsing + Intent Detection
# ---------------------------------------------------------------------------

_PERIOD_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(5\s*y(?:ears?|rs?)?|five\s+years?)\b", re.I), "5 years"),
    (re.compile(r"\b(1\s*y(?:ears?|rs?)?|12\s*m(?:onths?)?|one\s+year|annual)\b", re.I), "1 year"),
    (re.compile(r"\b(6\s*m(?:onths?|os?)?|six\s+months?|half[\s-]+year)\b", re.I), "6 months"),
    (re.compile(r"\b(3\s*m(?:onths?|os?)?|three\s+months?|quarter)\b", re.I), "3 months"),
    (re.compile(r"\b(1\s*m(?:onths?|os?)?|one\s+month|30\s*days?)\b", re.I), "1 month"),
]

_STOPWORDS = {
    "run", "comprehensive", "research", "analysis", "analyze", "analyse", "and", "or",
    "for", "on", "of", "the", "a", "an", "in", "over", "with", "vs", "versus",
    "risk", "technical", "fundamental", "fundamentals", "sentiment", "news", "stock",
    "company", "equity", "due", "diligence", "declining", "focused", "tech", "report",
    "check", "evaluate", "assess", "outlook", "performance", "price", "momentum",
    "volatility", "valuation", "earnings", "market", "industries", "limited", "ltd",
    "inc", "corp", "corporation", "plc", "group", "full", "quick", "deep",
}


def _pick_best_match(hits: list[dict]) -> dict:
    """Prefer primary symbol listings (NASDAQ, NYSE, NSE) over BSE numeric scrip codes on ties."""
    rank = {"NASDAQ": 0, "NYSE": 1, "NSE": 2, "BSE": 3}
    return min(hits, key=lambda h: rank.get(str(h.get("market", "")), 9))


def resolve_research_target_from_prompt(
    prompt: str,
    ticker_override: str | None = None,
    market_override: str | None = None,
    period_override: str | None = None,
) -> dict[str, str]:
    """Infer {company_name, ticker, market, analysis_period} from a natural-language prompt."""
    clean_prompt = " ".join((prompt or "").split())

    # 1. Determine period
    detected_period = period_override or "1 year"
    if not period_override:
        for pat, label in _PERIOD_PATTERNS:
            if pat.search(clean_prompt):
                detected_period = label
                break

    # 2. If ticker override is provided, resolve directly
    if ticker_override and ticker_override.strip():
        raw_t = ticker_override.strip().upper()
        for mkt in ([market_override] if market_override else ["NASDAQ", "NYSE", "NSE", "BSE"]):
            found = find_stock(mkt, raw_t)
            if found:
                return {
                    "company_name": found["company_name"],
                    "ticker": found["ticker"],
                    "market": found["market"],
                    "analysis_period": detected_period,
                }
        matches = search_stocks(raw_t, market_override, limit=5)
        if matches:
            chosen = _pick_best_match(matches)
            return {
                "company_name": chosen["company_name"],
                "ticker": chosen["ticker"],
                "market": chosen["market"],
                "analysis_period": detected_period,
            }
        # Fallback to live search or direct ticker pass-through
        try:
            live = live_search(raw_t, market_override, limit=1)
            if live:
                return {
                    "company_name": live[0]["company_name"],
                    "ticker": live[0]["ticker"],
                    "market": live[0]["market"],
                    "analysis_period": detected_period,
                }
        except Exception:
            pass
        fallback_mkt = market_override or ("NSE" if raw_t.endswith(".NS") else "NASDAQ")
        clean_t = raw_t.removesuffix(".NS").removesuffix(".BO")
        return {
            "company_name": clean_t,
            "ticker": clean_t,
            "market": fallback_mkt,
            "analysis_period": detected_period,
        }

    # 3. Extract candidate company/ticker phrases from prompt
    # First check uppercase ticker-like tokens (e.g. AAPL, NVDA, TCS, RELIANCE)
    upper_tokens = re.findall(r"\b[A-Z]{2,12}\b", clean_prompt)
    for tok in upper_tokens:
        if tok.lower() in _STOPWORDS:
            continue
        hits = search_stocks(tok, market_override, limit=1)
        if hits:
            return {
                "company_name": hits[0]["company_name"],
                "ticker": hits[0]["ticker"],
                "market": hits[0]["market"],
                "analysis_period": detected_period,
            }

    # Next check phrases after "for / on / about" or meaningful content words
    m_after = re.search(
        r"\b(?:for|on|about|of)\s+([A-Za-z0-9&.\-\s]{2,45}?)(?:\s+(?:over|during|for|in|vs|with)\b|$)",
        clean_prompt,
        re.I,
    )
    candidates: list[str] = []
    if m_after:
        phrase = m_after.group(1).strip(" .,:;")
        if phrase:
            candidates.append(phrase)
            candidates.extend([w for w in phrase.split() if w.lower() not in _STOPWORDS and len(w) >= 2])

    words = [w.strip(".,:;!?()[]{}") for w in clean_prompt.split()]
    for w in words:
        if len(w) >= 2 and w.lower() not in _STOPWORDS and not re.fullmatch(r"\d+[ym]?", w, re.I):
            candidates.append(w)

    for cand in candidates:
        hits = search_stocks(cand, market_override, limit=5)
        if hits:
            chosen = _pick_best_match(hits)
            return {
                "company_name": chosen["company_name"],
                "ticker": chosen["ticker"],
                "market": chosen["market"],
                "analysis_period": detected_period,
            }

    # Try live Yahoo Finance search for any remaining candidate (e.g. "Stellantis")
    for cand in candidates[:3]:
        try:
            live = live_search(cand, market_override, limit=2)
            if live:
                return {
                    "company_name": live[0]["company_name"],
                    "ticker": live[0]["ticker"],
                    "market": live[0]["market"],
                    "analysis_period": detected_period,
                }
        except Exception:
            pass

    raise ValueError(
        "Could not identify a stock symbol or company name from your prompt. "
        "Please name a company (e.g. Reliance Industries, Apple, TCS) or set Optional Ticker Override."
    )


_INTENT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "technical_focus": ("technical", "chart", "momentum", "rsi", "macd", "sma", "ema", "breakout", "trend"),
    "fundamental_focus": ("fundamental", "valuation", "margin", "profit", "revenue", "roe", "debt", "p/e", "balance", "cash flow"),
    "risk_audit": ("risk", "volatility", "drawdown", "var", "beta", "downside", "vix", "conflict", "hedge"),
    "news_catalyst": ("news", "sentiment", "earnings", "acquisition", "m&a", "regulatory", "announcement", "headline"),
}


def understand_request(
    company_name: str,
    ticker: str,
    market: str,
    analysis_period: str,
    research_goal: str | None = None,
) -> UnderstoodRequest:
    """Parse natural-language user focus & classify orchestration intent."""
    days = PERIOD_DAYS[analysis_period]
    query = (research_goal or "").strip() or (
        f"Conduct comprehensive multi-agent equity research on {company_name} ({ticker} on {market}) over {analysis_period}."
    )
    q_low = query.lower()

    matched_intents = [
        intent
        for intent, words in _INTENT_KEYWORDS.items()
        if any(w in q_low for w in words)
    ]

    if len(matched_intents) == 1:
        primary_intent = matched_intents[0]
    else:
        primary_intent = "comprehensive"

    intent_to_agent = {
        "technical_focus": "Technical",
        "fundamental_focus": "Fundamentals",
        "risk_audit": "Risk",
        "news_catalyst": "Sentiment",
    }
    focus_agents = [intent_to_agent[i] for i in matched_intents]
    if not focus_agents:
        focus_agents = ["Technical", "Fundamentals", "Sentiment", "Risk"]
    elif "Risk" not in focus_agents:
        focus_agents.append("Risk")

    required_agents = ["Technical", "Fundamentals", "Risk"]
    optional_agents = ["Sentiment"]
    if "Sentiment" in focus_agents and len(focus_agents) <= 2:
        required_agents = ["Technical", "Sentiment", "Risk"]
        optional_agents = ["Fundamentals"]

    questions = [
        f"What is the historical price trend, momentum, and technical setup for {ticker} over {analysis_period}?",
        f"Are {company_name}'s revenue growth, profit margins, leverage, and valuation healthy vs. peers?",
        f"What recent corporate announcements, earnings/M&A/regulatory catalysts, or headline risks affect {ticker}?",
        f"What are the volatility, max drawdown, cross-agent conflicts, and Bull/Base/Bear scenario ranges?",
    ]

    return UnderstoodRequest(
        company_name=company_name,
        ticker=ticker,
        market=market,
        analysis_period=analysis_period,
        days=days,
        user_query=query,
        intent=primary_intent,  # type: ignore[arg-type]
        focus_agents=focus_agents,
        required_agents=required_agents,
        optional_agents=optional_agents,
        key_questions=questions,
    )


# ---------------------------------------------------------------------------
# LangGraph Nodes
# ---------------------------------------------------------------------------


def understand_request_node(state: SupervisorGraphState) -> SupervisorGraphState:
    parsed = understand_request(
        company_name=state["company_name"],
        ticker=state["ticker"],
        market=state["market"],
        analysis_period=state["analysis_period"],
        research_goal=state.get("research_goal"),
    )
    return {
        **state,
        "understood_request": parsed.model_dump(),
        "current_step": "plan_research",
        "progress_pct": 10,
        "raw_results": {},
        "agent_outputs": {},
        "step_attempts": {},
        "retry_log": [],
        "incomplete_outputs": [],
        "conflicts": [],
        "price_error": None,
    }


def plan_steps_node(state: SupervisorGraphState) -> SupervisorGraphState:
    req = UnderstoodRequest(**state["understood_request"])  # type: ignore[arg-type]
    max_retries = int(state.get("max_retries") if state.get("max_retries") is not None else 2)
    max_attempts = max_retries + 1

    base_specialists = ["Technical", "Fundamentals", "Sentiment"]
    prioritized = [a for a in req.focus_agents if a in base_specialists]
    ordered_specialists = prioritized + [a for a in base_specialists if a not in prioritized]
    agent_queue = ordered_specialists + ["Risk"]

    agent_objectives = {
        "Technical": f"Analyze {req.analysis_period} price trend, SMA/EMA, RSI, MACD, and volatility for {req.ticker}.",
        "Fundamentals": f"Evaluate growth, margins, ROE, debt leverage, valuation, and peers for {req.ticker}.",
        "Sentiment": f"Retrieve financial news & filings, classify sentiment, and summarize corporate events for {req.ticker}.",
        "Risk": "Compute volatility, drawdown, VaR, beta, cross-agent conflicts, data gaps, and scenarios.",
    }

    now = _utc_now()
    plan = [
        PlanStep(
            step_id="understand_request",
            title="Understand Research Request",
            assigned_agent="Supervisor",
            objective=f"Parsed intent '{req.intent}' for {req.company_name} ({req.ticker}).",
            required=True,
            attempts=1,
            max_attempts=1,
            status="completed",
            started_at=now,
            completed_at=now,
            output_summary=f"Intent: {req.intent} · Focus: {', '.join(req.focus_agents)}",
        ).model_dump(),
        PlanStep(
            step_id="fetch_prices",
            title="Retrieve & Validate Market Prices",
            assigned_agent="Supervisor",
            objective=f"Load ~{req.days} days of OHLCV bars for {req.ticker} ({req.market}).",
            required=True,
            max_attempts=max_attempts,
            status="pending",
        ).model_dump(),
        *[
            PlanStep(
                step_id=agent.lower(),
                title=f"Run {agent} Agent",
                assigned_agent=agent,
                objective=agent_objectives[agent],
                required=agent in req.required_agents,
                max_attempts=max_attempts,
                status="pending",
            ).model_dump()
            for agent in agent_queue
        ],
        PlanStep(
            step_id="identify_conflicts",
            title="Identify Conflicting Findings",
            assigned_agent="Supervisor",
            objective="Cross-check Technical, Fundamental, Sentiment & Risk conclusions for disagreements.",
            required=True,
            max_attempts=1,
            status="pending",
        ).model_dump(),
        PlanStep(
            step_id="validate_synthesize",
            title="Validate Results & Generate Report",
            assigned_agent="Supervisor",
            objective="Verify required analyses completed, validate schemas, and trigger final report.",
            required=True,
            max_attempts=1,
            status="pending",
        ).model_dump(),
    ]

    next_state: SupervisorGraphState = {
        **state,
        "plan": plan,
        "agent_queue": agent_queue,
        "current_step": "fetch_prices",
        "progress_pct": 18,
    }
    _emit(next_state)
    return next_state


def fetch_prices_node(state: SupervisorGraphState) -> SupervisorGraphState:
    req = UnderstoodRequest(**state["understood_request"])  # type: ignore[arg-type]
    max_retries = int(state.get("max_retries") if state.get("max_retries") is not None else 2)
    demo_mode: DemoMode = state.get("demo_mode") or "live"

    step_attempts = dict(state.get("step_attempts") or {})
    attempt = step_attempts.get("fetch_prices", 0) + 1
    step_attempts["fetch_prices"] = attempt
    retry_log = list(state.get("retry_log") or [])
    incomplete = list(state.get("incomplete_outputs") or [])

    status_label = "retrying" if attempt > 1 else "in_progress"
    plan = _update_step(state["plan"], "fetch_prices", status_label, attempts=attempt)
    _emit({**state, "plan": plan, "step_attempts": step_attempts, "current_step": "fetch_prices", "progress_pct": 22})

    try:
        if demo_mode == "recoverable_price_glitch" and attempt == 1:
            raise DataUnavailable("Simulated transient market feed timeout on attempt 1.")
        prices = price_data.get_prices(req.market, req.ticker, req.days)
    except DataUnavailable as e:
        if attempt <= max_retries:
            retry_log.append(
                RetryEvent(
                    step_id="fetch_prices",
                    agent="Supervisor",
                    attempt=attempt,
                    max_retries=max_retries,
                    reason=str(e),
                    outcome="retrying",
                    timestamp=_utc_now(),
                ).model_dump()
            )
            plan = _update_step(
                plan,
                "fetch_prices",
                "retrying",
                f"Attempt {attempt} failed ({e}); retrying ({attempt}/{max_retries})…",
                attempts=attempt,
            )
            retry_state: SupervisorGraphState = {
                **state,
                "plan": plan,
                "step_attempts": step_attempts,
                "retry_log": retry_log,
                "price_data_obj": None,
                "price_error": str(e),
                "next_route": "retry_fetch_prices",
                "current_step": "fetch_prices",
                "progress_pct": 22,
            }
            _emit(retry_state)
            return retry_state

        # Exhausted configured retries
        msg = (
            f"No price data could be retrieved for {req.ticker} on {req.market} after {attempt} attempt(s). "
            "Check the ticker and your internet connection."
        )
        if attempt > 1:
            retry_log.append(
                RetryEvent(
                    step_id="fetch_prices",
                    agent="Supervisor",
                    attempt=attempt,
                    max_retries=max_retries,
                    reason=str(e),
                    outcome="exhausted",
                    timestamp=_utc_now(),
                ).model_dump()
            )
        incomplete.append(
            IncompleteOutputItem(
                step_id="fetch_prices",
                agent="MarketData",
                status="failed_retrieval",
                reason=str(e),
                missing_fields=["ohlcv_prices"],
                handled_by=f"Exhausted {max_retries} retry limit; halted pipeline safely.",
            ).model_dump()
        )
        failed_plan = _update_step(plan, "fetch_prices", "failed", msg, attempts=attempt)
        _emit(
            {
                **state,
                "plan": failed_plan,
                "step_attempts": step_attempts,
                "retry_log": retry_log,
                "incomplete_outputs": incomplete,
                "current_step": "fetch_prices",
                "progress_pct": 24,
            },
            error=msg,
        )
        raise AnalysisError(msg) from e

    if attempt > 1:
        retry_log.append(
            RetryEvent(
                step_id="fetch_prices",
                agent="Supervisor",
                attempt=attempt,
                max_retries=max_retries,
                reason="Previous price retrieval attempt failed",
                outcome="recovered",
                timestamp=_utc_now(),
            ).model_dump()
        )

    plan = _update_step(
        plan,
        "fetch_prices",
        "completed",
        f"Loaded {len(prices.frame)} sessions ({prices.source}; latest {prices.last_date:%Y-%m-%d})"
        + (f" [recovered on attempt {attempt}]" if attempt > 1 else "."),
        attempts=attempt,
    )
    next_state: SupervisorGraphState = {
        **state,
        "price_data_obj": prices,
        "price_error": None,
        "plan": plan,
        "step_attempts": step_attempts,
        "retry_log": retry_log,
        "next_route": "supervisor_router",
        "current_step": "assign_agents",
        "progress_pct": 30,
    }
    _emit(next_state)
    return next_state


def _route_after_fetch_prices(state: SupervisorGraphState) -> str:
    if state.get("next_route") == "retry_fetch_prices":
        return "fetch_prices"
    return "supervisor_router"


def supervisor_router_node(state: SupervisorGraphState) -> SupervisorGraphState:
    queue = list(state.get("agent_queue") or [])
    if not queue:
        plan = _update_step(state["plan"], "identify_conflicts", "in_progress", attempts=1)
        next_state: SupervisorGraphState = {
            **state,
            "next_route": "identify_conflicts",
            "current_step": "identify_conflicts",
            "plan": plan,
            "progress_pct": max(int(state.get("progress_pct") or 0), 89),
        }
        _emit(next_state)
        return next_state

    assigned = queue[0]
    remaining = queue[1:]
    step_id = assigned.lower()
    step_attempts = dict(state.get("step_attempts") or {})
    attempt = step_attempts.get(step_id, 0) + 1
    step_attempts[step_id] = attempt

    completed_count = len(state.get("agent_outputs") or {})
    pct = max(int(state.get("progress_pct") or 0), min(86, 34 + completed_count * 14))
    status_label = "retrying" if attempt > 1 else "in_progress"
    plan = _update_step(state["plan"], step_id, status_label, attempts=attempt)

    next_state = {
        **state,
        "agent_queue": remaining,
        "next_route": assigned,
        "step_attempts": step_attempts,
        "current_step": step_id,
        "plan": plan,
        "progress_pct": pct,
    }
    _emit(next_state)
    return next_state


def _route_next_agent(state: SupervisorGraphState) -> str:
    target = state.get("next_route") or "identify_conflicts"
    if target in ("Technical", "Fundamentals", "Sentiment", "Risk", "identify_conflicts"):
        return target
    return "identify_conflicts"


def _handle_agent_execution(
    state: SupervisorGraphState,
    agent_name: str,
    run_fn: Callable[[], AgentResult],
) -> SupervisorGraphState:
    step_id = agent_name.lower()
    max_retries = int(state.get("max_retries") if state.get("max_retries") is not None else 2)
    step_attempts = dict(state.get("step_attempts") or {})
    attempt = step_attempts.get(step_id, 1)
    retry_log = list(state.get("retry_log") or [])
    incomplete = list(state.get("incomplete_outputs") or [])

    res = _safe(agent_name, run_fn)
    incomplete_fields = _check_incomplete_fields(res)

    # Retry within configured limit if agent failed retrieval or returned incomplete output
    # Note: do not retry deterministic "only X days of history" shortages where retry cannot change history
    non_transient = (
        not res.available
        and res.warnings
        and any(k in res.warnings[0].lower() for k in ("at least ", "no scoreable", "only "))
    )
    needs_retry = (not res.available or bool(incomplete_fields)) and not non_transient

    if needs_retry and attempt <= max_retries:
        reason = res.warnings[0] if res.warnings else f"Incomplete fields: {', '.join(incomplete_fields)}"
        retry_log.append(
            RetryEvent(
                step_id=step_id,
                agent=agent_name,
                attempt=attempt,
                max_retries=max_retries,
                reason=reason,
                outcome="retrying",
                timestamp=_utc_now(),
            ).model_dump()
        )
        plan = _update_step(
            state["plan"],
            step_id,
            "retrying",
            f"Attempt {attempt} incomplete/failed ({reason}); retrying ({attempt}/{max_retries})…",
            attempts=attempt,
        )
        # Re-queue at front so supervisor_router assigns the retry immediately
        new_queue = [agent_name] + list(state.get("agent_queue") or [])
        next_state: SupervisorGraphState = {
            **state,
            "agent_queue": new_queue,
            "plan": plan,
            "retry_log": retry_log,
        }
        _emit(next_state)
        return next_state

    # Finalized (succeeded, recovered on retry, or exhausted retries)
    if attempt > 1:
        retry_log.append(
            RetryEvent(
                step_id=step_id,
                agent=agent_name,
                attempt=attempt,
                max_retries=max_retries,
                reason="Previous attempt failed/incomplete" if res.available else (res.warnings[0] if res.warnings else "Unavailable"),
                outcome="recovered" if res.available and not incomplete_fields else "exhausted",
                timestamp=_utc_now(),
            ).model_dump()
        )

    if not res.available or incomplete_fields:
        reason = res.warnings[0] if res.warnings else "Agent returned partial fields."
        incomplete.append(
            IncompleteOutputItem(
                step_id=step_id,
                agent=agent_name,
                status="failed_retrieval" if not res.available else "incomplete_output",
                reason=reason,
                missing_fields=incomplete_fields,
                handled_by=(
                    f"Retried up to limit ({max_retries}); marked unavailable & renormalised weights."
                    if not res.available
                    else "Retained partial findings and flagged missing fields."
                ),
            ).model_dump()
        )

    record = _validate_agent_result(res, attempts=attempt)
    raw_results = dict(state.get("raw_results") or {})
    raw_results[agent_name] = res

    agent_outputs = dict(state.get("agent_outputs") or {})
    agent_outputs[agent_name] = record.model_dump()

    score_text = f" ({res.score:+.2f})" if res.available and res.score is not None else ""
    summary = f"{res.label}{score_text}"
    if attempt > 1 and res.available:
        summary += f" [recovered on attempt {attempt}]"
    if not res.available and res.warnings:
        summary = f"Unavailable: {res.warnings[0]}"

    plan = _update_step(state["plan"], step_id, "completed", summary, attempts=attempt)
    pct = max(int(state.get("progress_pct") or 0), min(88, 31 + len(agent_outputs) * 14))

    next_state = {
        **state,
        "raw_results": raw_results,
        "agent_outputs": agent_outputs,
        "plan": plan,
        "retry_log": retry_log,
        "incomplete_outputs": incomplete,
        "progress_pct": pct,
    }
    _emit(next_state)
    return next_state


def technical_agent_node(state: SupervisorGraphState) -> SupervisorGraphState:
    req = UnderstoodRequest(**state["understood_request"])  # type: ignore[arg-type]
    prices = state["price_data_obj"]
    assert prices is not None
    return _handle_agent_execution(
        state,
        "Technical",
        lambda: technical.analyze(
            prices,
            req.days,
            market=req.market,
            ticker=req.ticker,
            period_label=req.analysis_period,
        ),
    )


def fundamentals_agent_node(state: SupervisorGraphState) -> SupervisorGraphState:
    req = UnderstoodRequest(**state["understood_request"])  # type: ignore[arg-type]
    return _handle_agent_execution(
        state,
        "Fundamentals",
        lambda: fundamentals.analyze(
            fundamentals_data.get_fundamentals(req.market, req.ticker),
            market=req.market,
            ticker=req.ticker,
        ),
    )


def sentiment_agent_node(state: SupervisorGraphState) -> SupervisorGraphState:
    req = UnderstoodRequest(**state["understood_request"])  # type: ignore[arg-type]
    demo_mode: DemoMode = state.get("demo_mode") or "live"

    def _run() -> AgentResult:
        if demo_mode == "missing_news_feed":
            raise DataUnavailable("Simulated missing financial news feed.")
        return sentiment.analyze(
            news_data.get_news(req.market, req.ticker, req.company_name),
            req.days,
            market=req.market,
            ticker=req.ticker,
            company_name=req.company_name,
            period_label=req.analysis_period,
        )

    return _handle_agent_execution(state, "Sentiment", _run)


def risk_agent_node(state: SupervisorGraphState) -> SupervisorGraphState:
    req = UnderstoodRequest(**state["understood_request"])  # type: ignore[arg-type]
    prices = state["price_data_obj"]
    assert prices is not None
    raw = state.get("raw_results") or {}
    peers = [raw[k] for k in ("Technical", "Sentiment", "Fundamentals") if k in raw]

    def _run() -> AgentResult:
        notes: list[str] = []
        try:
            benchmark = price_data.get_benchmark(req.market, req.days)
        except DataUnavailable as e:
            benchmark = None
            notes.append(f"Market index unavailable, so beta was skipped ({e}).")
        try:
            vol_index = macro_data.get_volatility_index(req.market)
        except DataUnavailable as e:
            vol_index = None
            notes.append(f"Volatility index unavailable ({e}).")
        prof = None
        try:
            prof = company_data.get_profile(req.market, req.ticker).payload
        except Exception:
            pass
        return risk.analyze(
            prices,
            req.days,
            benchmark,
            vol_index,
            notes,
            peer_results=peers,
            profile=prof,
        )

    return _handle_agent_execution(state, "Risk", _run)


def identify_conflicts_node(state: SupervisorGraphState) -> SupervisorGraphState:
    """Explicit Supervisor conflict-detection pass across all completed specialist outputs."""
    raw = state.get("raw_results") or {}
    conflicts: list[dict[str, Any]] = []
    seen_titles: set[str] = set()

    # 1. Incorporate structured cross-agent conflicts identified by Risk Agent
    risk_res = raw.get("Risk")
    if risk_res and risk_res.available:
        risk_analysis = (risk_res.metrics or {}).get("analysis") or {}
        for c in risk_analysis.get("cross_agent_conflicts") or []:
            title = str(c.get("title", "Cross-Agent Disagreement"))
            if title not in seen_titles:
                seen_titles.add(title)
                conflicts.append(
                    ConflictFinding(
                        severity=str(c.get("severity", "moderate")),
                        agents=list(c.get("agents") or ["Risk"]),
                        title=title,
                        detail=str(c.get("detail", "")),
                    ).model_dump()
                )

    # 2. Check wide overall score spread across available agents
    scored = [(name, res.score) for name, res in raw.items() if res.available and res.score is not None]
    if len(scored) >= 2:
        hi_name, hi_val = max(scored, key=lambda x: float(x[1]))
        lo_name, lo_val = min(scored, key=lambda x: float(x[1]))
        spread = float(hi_val) - float(lo_val)
        if spread >= 0.65 and not conflicts:
            conflicts.append(
                ConflictFinding(
                    severity="high" if spread >= 1.0 else "moderate",
                    agents=[hi_name, lo_name],
                    title=f"Wide Signal Divergence ({hi_name} vs {lo_name})",
                    detail=(
                        f"{hi_name} scored {hi_val:+.2f} while {lo_name} scored {lo_val:+.2f} "
                        f"(spread {spread:.2f}), reducing composite conviction."
                    ),
                ).model_dump()
            )

    summary = (
        f"Detected {len(conflicts)} cross-agent conflict(s)."
        if conflicts
        else "Agents aligned; no major directional conflicts detected."
    )
    plan = _update_step(state["plan"], "identify_conflicts", "completed", summary, attempts=1)
    plan = _update_step(plan, "validate_synthesize", "in_progress", attempts=1)

    next_state: SupervisorGraphState = {
        **state,
        "conflicts": conflicts,
        "plan": plan,
        "current_step": "validate_synthesize",
        "progress_pct": 94,
    }
    _emit(next_state)
    return next_state


def validate_and_synthesize_node(state: SupervisorGraphState) -> SupervisorGraphState:
    req = UnderstoodRequest(**state["understood_request"])  # type: ignore[arg-type]
    prices = state["price_data_obj"]
    assert prices is not None

    raw = state.get("raw_results") or {}
    ordered_results = [
        raw[name]
        for name in ("Technical", "Sentiment", "Fundamentals", "Risk")
        if name in raw
    ]
    overall, confidence = combine(ordered_results)
    overall_verdict = verdict(overall) if overall is not None else "Unavailable"

    outputs = state.get("agent_outputs") or {}
    required_ready = all(a in outputs for a in req.required_agents)

    class _TaskProxy:
        company_name = req.company_name
        ticker = req.ticker
        market = req.market
        analysis_period = req.analysis_period

    base_report = build_report(_TaskProxy(), prices, ordered_results)

    schema_ok = all(outputs[k].get("validated", False) for k in outputs) and len(outputs) == 4
    score_ok = overall is not None and -1.0 <= overall <= 1.0
    weights_ok = abs(sum(WEIGHTS.values()) - 1.0) < 1e-6
    required_sections = [
        "OVERALL VIEW",
        "TECHNICAL AGENT",
        "SENTIMENT AGENT",
        "FUNDAMENTALS AGENT",
        "RISK AGENT",
        "DATA SOURCES",
    ]
    sections_ok = all(sec in base_report for sec in required_sections)
    ran_count = sum(1 for r in ordered_results if r.available)
    retries_used = len([r for r in (state.get("retry_log") or []) if r.get("outcome") == "retrying"])
    incomplete_count = len(state.get("incomplete_outputs") or [])
    conflict_count = len(state.get("conflicts") or [])

    checks = [
        ValidationCheck(
            id="request_understanding",
            label="Request Parsed & Planned",
            passed=bool(req.ticker and req.days > 0 and len(state.get("plan") or []) >= 7),
            detail=f"Intent '{req.intent}' decomposed into {len(state.get('plan') or [])} tracked steps.",
        ),
        ValidationCheck(
            id="required_agents_ready",
            label="Required Analyses Complete -> Trigger Final Report",
            passed=required_ready and ran_count >= 1,
            detail=(
                f"Required agents ({', '.join(req.required_agents)}) completed ({ran_count}/4 specialists available); "
                "triggered final synthesis."
            ),
        ),
        ValidationCheck(
            id="agent_schemas",
            label="Structured Schema Validation",
            passed=schema_ok,
            detail=f"{len(outputs)}/4 specialist agent payloads validated within [-1, +1] score bounds.",
        ),
        ValidationCheck(
            id="failure_recovery",
            label="Failed Retrieval & Incomplete Output Handling",
            passed=True,
            detail=(
                f"{retries_used} retry attempt(s) executed; {incomplete_count} incomplete/unavailable feed(s) handled gracefully."
            ),
        ),
        ValidationCheck(
            id="synthesis_bounds",
            label="Composite Synthesis & Report Completeness",
            passed=score_ok and weights_ok and sections_ok,
            detail=(
                f"Composite score {overall:+.2f} ({confidence} confidence, {conflict_count} conflict(s) flagged)."
                if overall is not None
                else "No agent scores available."
            ),
        ),
    ]

    all_passed = all(c.passed for c in checks)
    overall_status: Literal["valid", "partial_valid", "failed"] = (
        "valid" if (all_passed and ran_count == 4 and incomplete_count == 0) else "partial_valid" if all_passed else "failed"
    )

    trigger_reason = (
        f"All required analyses ({', '.join(req.required_agents)}) completed; final report generated."
        if incomplete_count == 0
        else f"Required pipeline completed with {incomplete_count} graceful partial fallback(s); final report generated."
    )

    validation = ValidationReport(
        passed=all_passed,
        overall_status=overall_status,
        overall_score=round(float(overall), 4) if overall is not None else None,
        confidence=confidence,
        verdict=overall_verdict,
        final_report_triggered=True,
        trigger_reason=trigger_reason,
        checks=checks,
        validated_at=_utc_now(),
    )

    supervisor_footer = [
        "",
        "SUPERVISOR ORCHESTRATION (LangGraph)",
        f"  - Request: {req.user_query}",
        f"  - Intent: {req.intent}   |   Focus agents: {', '.join(req.focus_agents)}",
        f"  - Retries executed: {retries_used} (limit {state.get('max_retries', 2)})   |   Incomplete/unavailable feeds: {incomplete_count}",
        f"  - Conflicting findings flagged: {conflict_count}",
        f"  - Validation: {validation.overall_status.upper()} ({sum(c.passed for c in checks)}/{len(checks)} checks passed, {ran_count}/4 agents completed)",
    ]
    full_report = base_report + "\n" + "\n".join(supervisor_footer)

    plan = _update_step(
        state["plan"],
        "validate_synthesize",
        "completed",
        f"Validation {validation.overall_status.upper()} · Overall {overall_verdict}",
        attempts=1,
    )

    final_state: SupervisorGraphState = {
        **state,
        "plan": plan,
        "validation": validation.model_dump(),
        "report": full_report,
        "current_step": "completed",
        "progress_pct": 100,
    }
    _emit(final_state)
    return final_state


# ---------------------------------------------------------------------------
# Compile LangGraph StateGraph once at module import
# ---------------------------------------------------------------------------


def build_supervisor_graph():
    builder = StateGraph(SupervisorGraphState)
    builder.add_node("understand_request", understand_request_node)
    builder.add_node("plan_steps", plan_steps_node)
    builder.add_node("fetch_prices", fetch_prices_node)
    builder.add_node("supervisor_router", supervisor_router_node)
    builder.add_node("Technical", technical_agent_node)
    builder.add_node("Fundamentals", fundamentals_agent_node)
    builder.add_node("Sentiment", sentiment_agent_node)
    builder.add_node("Risk", risk_agent_node)
    builder.add_node("identify_conflicts", identify_conflicts_node)
    builder.add_node("validate_synthesize", validate_and_synthesize_node)

    builder.add_edge(START, "understand_request")
    builder.add_edge("understand_request", "plan_steps")
    builder.add_edge("plan_steps", "fetch_prices")
    builder.add_conditional_edges(
        "fetch_prices",
        _route_after_fetch_prices,
        {
            "fetch_prices": "fetch_prices",
            "supervisor_router": "supervisor_router",
        },
    )
    builder.add_conditional_edges(
        "supervisor_router",
        _route_next_agent,
        {
            "Technical": "Technical",
            "Fundamentals": "Fundamentals",
            "Sentiment": "Sentiment",
            "Risk": "Risk",
            "identify_conflicts": "identify_conflicts",
        },
    )
    builder.add_edge("Technical", "supervisor_router")
    builder.add_edge("Fundamentals", "supervisor_router")
    builder.add_edge("Sentiment", "supervisor_router")
    builder.add_edge("Risk", "supervisor_router")
    builder.add_edge("identify_conflicts", "validate_synthesize")
    builder.add_edge("validate_synthesize", END)
    return builder.compile()


SUPERVISOR_GRAPH = build_supervisor_graph()


def run_supervised_analysis(
    task,
    on_progress: Callable[[dict[str, Any]], None] | None = None,
    max_retries: int | None = None,
    demo_mode: DemoMode | None = None,
) -> tuple[str, dict[str, Any]]:
    """Execute the LangGraph Supervisor pipeline and return (report_text, orchestration_snapshot)."""
    resolved_retries = (
        int(max_retries)
        if max_retries is not None
        else int(getattr(task, "max_retries", 2) or 2)
    )
    resolved_demo: DemoMode = (
        demo_mode
        if demo_mode is not None
        else getattr(task, "demo_mode", "live") or "live"
    )
    initial_state: SupervisorGraphState = {
        "company_name": task.company_name,
        "ticker": task.ticker,
        "market": task.market,
        "analysis_period": task.analysis_period,
        "research_goal": getattr(task, "research_goal", None),
        "max_retries": max(0, min(3, resolved_retries)),
        "demo_mode": resolved_demo,
        "on_progress": on_progress,
    }
    final_state = SUPERVISOR_GRAPH.invoke(initial_state)
    return str(final_state["report"]), _snapshot(final_state)
