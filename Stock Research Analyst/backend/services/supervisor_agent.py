"""
Module 7 Service: Supervisor Agent & Multi-Agent Orchestration (LangGraph)
Coordinates specialized research agents via a cyclic conditional LangGraph StateGraph:
  understand_request -> plan_research -> supervisor_router <-> specialized agents -> validate_step
                                               |
                                               v
                                      conflict_detector -> report_generator -> END

Capabilities:
  - Understands natural-language or structured stock research requests
  - Plans ordered execution steps based on research intent & dependencies
  - Dispatches tasks to specialized agents (Market Data, Fundamental, Technical, News & Sentiment, Risk)
  - Tracks live task status, timing, validation status, and retry counters
  - Validates structured agent outputs (valid / partial / failed)
  - Retries failed retrievals up to `max_retries`, or marks steps `unavailable` without fabricating data
  - Identifies cross-agent conflicts and missing/degraded signals
  - Generates the final Markdown Research Report once required analyses conclude
"""
from __future__ import annotations

import asyncio
import math
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy.ext.asyncio import AsyncSession

from routers.fundamental_agent import analyze_company_fundamentals
from routers.stocks import search_stocks
from services.news_sentiment import analyze_company_news_and_sentiment
from services.ohlcv_loader import fetch_and_preprocess_ohlcv
from services.risk_analysis import (
    audit_missing_and_outdated_info,
    build_alternative_scenarios,
    build_uncertainty_and_limitations,
    compute_drawdown_analysis,
    compute_historical_volatility_analysis,
    detect_cross_agent_conflicts,
    identify_financial_and_sector_risks,
    _compute_overall_risk,
)
from services.technical_analysis import (
    PERIOD_BAR_COUNTS,
    analyze_historical_trend,
    build_indicator_summaries,
    compute_technical_indicators,
    evaluate_technical_conditions,
    predict_future_stock_prices,
)

# Transient runtime registry (holds non-serializable DB sessions & shared DataFrames per run_id)
_RUNTIME_CTX: Dict[str, Dict[str, Any]] = {}

ALL_AGENT_KEYS = ("market_data", "fundamental", "technical", "news", "risk")

AGENT_LABELS = {
    "market_data": "Market Data & Preprocessing Agent",
    "fundamental": "Fundamental Analysis Agent",
    "technical": "Technical Analysis Agent",
    "news": "News & Sentiment Agent",
    "risk": "Risk Analysis Agent",
}

_COMPANY_ALIASES: Dict[str, Tuple[str, str, str]] = {
    "apple": ("AAPL", "Apple Inc.", "NASDAQ"),
    "microsoft": ("MSFT", "Microsoft Corporation", "NASDAQ"),
    "nvidia": ("NVDA", "NVIDIA Corporation", "NASDAQ"),
    "tesla": ("TSLA", "Tesla, Inc.", "NASDAQ"),
    "google": ("GOOGL", "Alphabet Inc.", "NASDAQ"),
    "alphabet": ("GOOGL", "Alphabet Inc.", "NASDAQ"),
    "amazon": ("AMZN", "Amazon.com, Inc.", "NASDAQ"),
    "meta": ("META", "Meta Platforms, Inc.", "NASDAQ"),
    "boeing": ("BA", "The Boeing Company", "NYSE"),
    "stellantis": ("STLA", "Stellantis N.V.", "NYSE"),
    "plug power": ("PLUG", "Plug Power Inc.", "NASDAQ"),
    "plug": ("PLUG", "Plug Power Inc.", "NASDAQ"),
    "super micro": ("SMCI", "Super Micro Computer, Inc.", "NASDAQ"),
    "reliance": ("RELIANCE.NS", "Reliance Industries Limited", "NSE"),
    "reliance industries": ("RELIANCE.NS", "Reliance Industries Limited", "NSE"),
    "tcs": ("TCS.NS", "Tata Consultancy Services Limited", "NSE"),
    "tata consultancy": ("TCS.NS", "Tata Consultancy Services Limited", "NSE"),
    "infosys": ("INFY.NS", "Infosys Limited", "NSE"),
    "wipro": ("WIPRO.NS", "Wipro Limited", "NSE"),
    "hdfc": ("HDFCBANK.NS", "HDFC Bank Limited", "NSE"),
    "hdfc bank": ("HDFCBANK.NS", "HDFC Bank Limited", "NSE"),
    "icici": ("ICICIBANK.NS", "ICICI Bank Limited", "NSE"),
    "sbi": ("SBIN.NS", "State Bank of India", "NSE"),
    "yes bank": ("YESBANK.NS", "Yes Bank Limited", "NSE"),
    "zee": ("ZEEL.NS", "Zee Entertainment Enterprises Limited", "NSE"),
    "zeel": ("ZEEL.NS", "Zee Entertainment Enterprises Limited", "NSE"),
}

_STOP_UPPER = {
    "AI", "ML", "US", "UK", "EU", "NSE", "BSE", "NYSE", "NASDAQ", "API", "OHLCV",
    "SMA", "EMA", "RSI", "MACD", "PE", "PB", "ROE", "ROA", "FCF", "EPS", "SEC",
    "VAR", "CVAR", "MA", "AND", "FOR", "THE", "WITH", "FROM", "OVER", "RUN",
    "FULL", "DEEP", "CHECK", "RISK", "NEWS", "STOCK", "SHARE", "SHARES",
}


class SupervisorState(TypedDict):
    run_id: str
    raw_query: str
    ticker_hint: Optional[str]
    market_hint: Optional[str]
    period_hint: Optional[str]
    requested_agents: Optional[List[str]]
    max_retries: int
    simulate_failure_agent: Optional[str]
    simulate_failure_mode: str

    parsed_request: Dict[str, Any]
    plan: List[Dict[str, Any]]
    current_step_index: int
    last_executed_agent: Optional[str]
    last_step_status: Optional[str]
    last_step_error: Optional[str]
    next_route: str

    agent_outputs: Dict[str, Any]
    validation_results: Dict[str, Any]
    conflicting_findings: Dict[str, Any]
    report_triggered: bool
    final_report: Dict[str, Any]
    execution_log: List[Dict[str, Any]]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _log_event(
    log: List[Dict[str, Any]],
    node: str,
    event_type: str,
    message: str,
    agent: Optional[str] = None,
    status: Optional[str] = None,
) -> List[Dict[str, Any]]:
    return [
        *log,
        {
            "seq": len(log) + 1,
            "timestamp": _utc_now(),
            "node": node,
            "event_type": event_type,
            "agent": agent,
            "status": status,
            "message": message,
        },
    ]


# ─── Request Parsing & Intent Understanding ──────────────────────────────────
def _extract_period_and_market(text: str, period_hint: Optional[str], market_hint: Optional[str]) -> Tuple[str, Optional[str]]:
    low = (text or "").lower()
    period = (period_hint or "").strip().lower()
    if period not in PERIOD_BAR_COUNTS:
        if re.search(r"\b(5\s*y|5\s*years?|five\s*years?|long[\s\-]term)\b", low):
            period = "5y"
        elif re.search(r"\b(2\s*y|2\s*years?|two\s*years?)\b", low):
            period = "2y"
        elif re.search(r"\b(6\s*m|6\s*months?|six\s*months?)\b", low):
            period = "6mo"
        elif re.search(r"\b(3\s*m|3\s*months?)\b", low):
            period = "3mo"
        elif re.search(r"\b(max|all[\s\-]time)\b", low):
            period = "max"
        else:
            period = "1y"

    market = (market_hint or "").strip().upper() or None
    if not market or market == "ALL":
        for m in ("NSE", "BSE", "NASDAQ", "NYSE"):
            if re.search(rf"\b{m}\b", text or "", re.IGNORECASE):
                market = m
                break
        else:
            market = None
    return period, market


def _infer_requested_agents(text: str, explicit: Optional[List[str]]) -> Tuple[List[str], str, str]:
    if explicit:
        cleaned = [a for a in ALL_AGENT_KEYS if a in explicit]
        if any(a in cleaned for a in ("fundamental", "technical", "risk")) and "market_data" not in cleaned:
            cleaned.insert(0, "market_data")
        if "risk" in cleaned:
            for dep in ("market_data", "fundamental", "technical", "news"):
                if dep not in cleaned:
                    cleaned.append(dep)
            cleaned = [a for a in ALL_AGENT_KEYS if a in cleaned]
        return cleaned or list(ALL_AGENT_KEYS), "custom_selection", "Custom agent selection provided by user"

    low = (text or "").lower()
    has_full = bool(re.search(r"\b(full|complete|comprehensive|everything|all\s+agents|due\s+diligence|invest(?:ment)?\s+(?:research|report)|research\s+report)\b", low))
    wants_fund = bool(re.search(r"\b(fundamental\w*|financial\w*|profit\w*|margin\w*|debt|balance\s*sheet|ratio\w*|valuation|p/e|roe)\b", low))
    wants_tech = bool(re.search(r"\b(technical\w*|chart\w*|sma|ema|rsi|macd|trend\w*|forecast\w*|predict\w*|momentum)\b", low))
    wants_news = bool(re.search(r"\b(news|sentiment\w*|headline\w*|announcement\w*|sec\s+filing|8-k|acquisition\w*|merger\w*)\b", low))
    wants_risk = bool(re.search(r"\b(risk\w*|volatil\w*|drawdown\w*|conflict\w*|uncertain\w*|downside|stress|safe\w*)\b", low))

    if has_full or not any((wants_fund, wants_tech, wants_news, wants_risk)):
        return (
            list(ALL_AGENT_KEYS),
            "comprehensive_research",
            "Full multi-agent research requested (Market Data, Fundamental, Technical, News Sentiment, and Risk)",
        )

    chosen: List[str] = ["market_data"]
    if wants_risk:
        # Risk synthesizes Fundamental, Technical & News findings
        return (
            list(ALL_AGENT_KEYS),
            "risk_and_cross_agent_audit",
            "Risk analysis requested; scheduling upstream Fundamental, Technical, and News agents as dependencies",
        )
    if wants_fund:
        chosen.append("fundamental")
    if wants_tech:
        chosen.append("technical")
    if wants_news:
        chosen.append("news")

    return (
        chosen,
        "targeted_research",
        f"Focused pipeline targeting {', '.join(AGENT_LABELS[k] for k in chosen)}",
    )


async def _resolve_target_equity(
    raw_query: str,
    ticker_hint: Optional[str],
    market_hint: Optional[str],
    db: Optional[AsyncSession],
) -> Tuple[str, str, str]:
    # 1. Explicit ticker hint
    if ticker_hint and ticker_hint.strip():
        sym = ticker_hint.strip().upper()
        low_sym = sym.lower()
        if low_sym in _COMPANY_ALIASES:
            t, cname, mkt = _COMPANY_ALIASES[low_sym]
            return t, cname, market_hint or mkt
        inferred_mkt = market_hint or ("NSE" if sym.endswith(".NS") else "BSE" if sym.endswith(".BO") else "NASDAQ")
        try:
            hits = await search_stocks(q=sym, market=inferred_mkt, db=db)
            if hits:
                first = hits[0]
                return first.ticker, first.company_name, first.market
        except Exception:
            pass
        return sym, sym, inferred_mkt

    text = (raw_query or "").strip()
    # 2. Match explicit ticker token like RELIANCE.NS, INFY.BO, or standalone uppercase symbol
    suffix_match = re.search(r"\b([A-Z0-9&-]{2,15}\.(?:NS|BO))\b", text)
    if suffix_match:
        sym = suffix_match.group(1)
        mkt = "NSE" if sym.endswith(".NS") else "BSE"
        return sym, sym, mkt

    upper_tokens = re.findall(r"\b([A-Z]{2,5})\b", text)
    for tok in upper_tokens:
        if tok not in _STOP_UPPER:
            try:
                hits = await search_stocks(q=tok, market=market_hint, db=db)
                if hits:
                    first = hits[0]
                    return first.ticker, first.company_name, market_hint or first.market
            except Exception:
                return tok, tok, market_hint or "NASDAQ"

    # 3. Check known company aliases inside prose
    low = text.lower()
    for alias in sorted(_COMPANY_ALIASES.keys(), key=len, reverse=True):
        if re.search(rf"\b{re.escape(alias)}\b", low):
            t, cname, mkt = _COMPANY_ALIASES[alias]
            return t, cname, market_hint or mkt

    # 4. Strip filler words & query search_stocks
    phrase = re.sub(
        r"\b(analyze|analysis|research|comprehensive|complete|full|detailed|evaluate|check|show|me|the|stock|company|"
        r"shares|for|of|on|over|in|with|and|or|to|please|risk|sentiment|news|technical|fundamental|forecast|"
        r"volatility|drawdown|report|due|diligence|past|last|year|years|month|months|1y|2y|5y|6m|6mo)\b",
        " ",
        text,
        flags=re.IGNORECASE,
    )
    phrase = re.sub(r"\s+", " ", phrase).strip(" .,?!:-")
    if phrase:
        try:
            hits = await search_stocks(q=phrase, market=market_hint, db=db)
            if hits:
                first = hits[0]
                return first.ticker, first.company_name, market_hint or first.market
        except Exception:
            pass
        return phrase.upper().split()[0], phrase, market_hint or "NASDAQ"

    return "AAPL", "Apple Inc.", "NASDAQ"


# ─── Validation Helper ───────────────────────────────────────────────────────
def _validate_agent_output(agent: str, payload: Optional[Dict[str, Any]], error: Optional[str]) -> Dict[str, Any]:
    """Validate structured schema & completeness for an executed agent output."""
    if error:
        return {
            "status": "failed",
            "valid": False,
            "checks_passed": [],
            "issues": [error],
            "missing_fields": [f"{agent}.execution_failed"],
        }

    if not isinstance(payload, dict) or not payload:
        return {
            "status": "failed",
            "valid": False,
            "checks_passed": [],
            "issues": ["Agent returned empty or non-dictionary payload."],
            "missing_fields": [f"{agent}.empty_payload"],
        }

    checks: List[str] = []
    issues: List[str] = []
    missing: List[str] = []

    if agent == "market_data":
        sessions = int(payload.get("sessions_analyzed") or 0)
        close = payload.get("latest_close")
        if sessions >= 10:
            checks.append(f"{sessions} validated OHLCV trading sessions retrieved")
        else:
            issues.append(f"Insufficient OHLCV sessions ({sessions} < 10)")
        if close is not None and float(close) > 0:
            checks.append(f"Valid positive latest close ({close})")
        else:
            issues.append("Missing positive closing price")
        if not payload.get("data_source"):
            missing.append("market_data.data_source")
        status = "failed" if issues else ("partial" if missing else "valid")

    elif agent == "fundamental":
        prof = payload.get("profitability_analysis") or {}
        debt = payload.get("debt_and_financial_stability_analysis") or {}
        dq = payload.get("missing_or_inconsistent_financial_info") or {}
        comp_pct = float(dq.get("data_completeness_pct") or 0.0)
        if prof.get("profitability_range") and prof["profitability_range"] != "Data Unavailable":
            checks.append(f"Profitability classified ({prof['profitability_range']})")
        else:
            missing.append("fundamental.profitability_range")
        if debt.get("financial_stability_score") is not None:
            checks.append(f"Debt & stability scored ({debt['financial_stability_score']}/100)")
        else:
            missing.append("fundamental.stability_score")
        checks.append(f"Data completeness audited ({comp_pct:.1f}%)")
        if comp_pct < 35.0 and len(missing) >= 2:
            issues.append("Severely incomplete fundamental coverage (<35%)")
        status = "failed" if issues else ("partial" if (missing or comp_pct < 75.0) else "valid")

    elif agent == "technical":
        cond = payload.get("technical_conditions") or {}
        fc = payload.get("price_forecast") or {}
        if cond.get("overall_signal"):
            checks.append(f"Technical conditions evaluated ({cond['overall_signal']})")
        else:
            issues.append("Missing technical condition verdict")
        if fc.get("available"):
            checks.append(f"ML price forecast generated ({fc.get('predicted_change_pct'):+.2f}% over {fc.get('horizon_short')})")
        else:
            missing.append("technical.ml_price_forecast")
        status = "failed" if issues else ("partial" if missing else "valid")

    elif agent == "news":
        tot = int(payload.get("total_articles") or 0)
        ov = payload.get("overall_sentiment") or {}
        if tot >= 1:
            checks.append(f"Retrieved {tot} permitted news/disclosure item(s)")
        else:
            issues.append("Zero relevant financial news or announcements retrieved")
        if ov.get("label"):
            checks.append(f"ML sentiment classified ({ov['label']}, score {ov.get('score')})")
        else:
            issues.append("Missing overall sentiment verdict")
        articles = payload.get("articles") or []
        missing_links = sum(1 for a in articles if not a.get("source_url"))
        if missing_links > 0:
            missing.append(f"news.source_links ({missing_links} missing)")
        status = "failed" if issues else ("partial" if tot < 4 or missing else "valid")

    elif agent == "risk":
        ov = payload.get("overall_risk") or {}
        mdd = payload.get("maximum_drawdown") or {}
        alt = payload.get("alternative_scenarios") or {}
        if ov.get("composite_risk_score") is not None:
            checks.append(f"Composite risk scored ({ov['composite_risk_score']}/100 - {ov.get('risk_level')})")
        else:
            issues.append("Missing composite risk score")
        if mdd.get("max_drawdown_pct") is not None:
            checks.append(f"Maximum drawdown calculated ({mdd['max_drawdown_pct']}%)")
        else:
            missing.append("risk.max_drawdown")
        if (alt.get("opposite_scenario") or {}).get("target_close") is not None:
            checks.append("Counter-forecast scenario modeled")
        else:
            missing.append("risk.opposite_scenario")
        status = "failed" if issues else ("partial" if missing else "valid")

    else:
        status = "valid"

    return {
        "status": status,
        "valid": status in ("valid", "partial"),
        "checks_passed": checks,
        "issues": issues,
        "missing_fields": missing,
    }


def _should_simulate_failure(state: SupervisorState, agent: str, attempt_no: int) -> Optional[str]:
    sim_agent = (state.get("simulate_failure_agent") or "").strip().lower()
    if sim_agent != agent:
        return None
    mode = (state.get("simulate_failure_mode") or "persistent").strip().lower()
    if mode == "transient" and attempt_no > 1:
        return None
    return (
        f"Simulated live retrieval timeout/failure in {AGENT_LABELS[agent]} "
        f"(attempt {attempt_no}; mode={mode})."
    )


# ─── LangGraph Nodes ─────────────────────────────────────────────────────────
async def node_understand_request(state: SupervisorState) -> Dict[str, Any]:
    ctx = _RUNTIME_CTX.get(state["run_id"], {})
    db = ctx.get("db")
    raw_query = state["raw_query"]

    period, market = _extract_period_and_market(
        raw_query, state.get("period_hint"), state.get("market_hint")
    )
    requested, intent, intent_rationale = _infer_requested_agents(
        raw_query, state.get("requested_agents")
    )
    ticker, company_name, resolved_market = await _resolve_target_equity(
        raw_query, state.get("ticker_hint"), market, db
    )

    parsed = {
        "raw_query": raw_query,
        "ticker": ticker,
        "company_name": company_name,
        "market": resolved_market,
        "period": period,
        "intent": intent,
        "intent_rationale": intent_rationale,
        "requested_agents": requested,
    }
    log = _log_event(
        state["execution_log"],
        node="understand_request",
        event_type="parse_request",
        status="completed",
        message=f"Resolved request -> {company_name} ({ticker}, {resolved_market}) over {period.upper()} | Intent: {intent}.",
    )
    return {"parsed_request": parsed, "execution_log": log}


async def node_plan_research(state: SupervisorState) -> Dict[str, Any]:
    parsed = state["parsed_request"]
    max_retries = int(state.get("max_retries", 2))
    req_agents: List[str] = parsed["requested_agents"]

    plan: List[Dict[str, Any]] = []
    for idx, ag in enumerate(req_agents, start=1):
        plan.append({
            "step_no": idx,
            "agent": ag,
            "label": AGENT_LABELS[ag],
            "required": ag == "market_data",
            "status": "pending",
            "attempts": 0,
            "max_retries": max_retries,
            "validation_status": None,
            "last_error": None,
            "missing_fields": [],
            "duration_ms": None,
        })

    log = _log_event(
        state["execution_log"],
        node="plan_research",
        event_type="create_plan",
        status="completed",
        message=f"Created {len(plan)}-step research execution plan (max_retries={max_retries}): {', '.join(req_agents)}.",
    )
    return {
        "plan": plan,
        "current_step_index": 0,
        "execution_log": log,
    }


async def node_supervisor_router(state: SupervisorState) -> Dict[str, Any]:
    plan = [dict(step) for step in state["plan"]]
    log = state["execution_log"]

    for idx, step in enumerate(plan):
        st = step["status"]
        if st in ("pending", "retry_scheduled"):
            step["status"] = "running"
            step["attempts"] += 1
            plan[idx] = step
            ag = step["agent"]
            is_retry = step["attempts"] > 1
            msg = (
                f"Re-assigning failed task to {step['label']} (retry attempt {step['attempts'] - 1}/{step['max_retries']})."
                if is_retry
                else f"Assigning task step {step['step_no']}/{len(plan)} to {step['label']}."
            )
            log = _log_event(
                log,
                node="supervisor_router",
                event_type="retry_dispatch" if is_retry else "assign_task",
                agent=ag,
                status="running",
                message=msg,
            )
            return {
                "plan": plan,
                "current_step_index": idx,
                "next_route": f"{ag}_agent",
                "execution_log": log,
            }

    log = _log_event(
        log,
        node="supervisor_router",
        event_type="plan_complete",
        status="completed",
        message="All planned agent tasks reached terminal state; routing to conflict detection & validation gate.",
    )
    return {"plan": plan, "next_route": "conflict_detector", "execution_log": log}


def _route_from_supervisor(state: SupervisorState) -> str:
    return state["next_route"]


async def node_market_data_agent(state: SupervisorState) -> Dict[str, Any]:
    t0 = time.time()
    ctx = _RUNTIME_CTX[state["run_id"]]
    parsed = state["parsed_request"]
    step = state["plan"][state["current_step_index"]]
    attempt_no = step["attempts"]

    try:
        sim_err = _should_simulate_failure(state, "market_data", attempt_no)
        if sim_err:
            raise RuntimeError(sim_err)

        df_clean, prep_report, meta = await fetch_and_preprocess_ohlcv(
            parsed["ticker"],
            requested_period=parsed["period"],
            market=parsed["market"],
            source_mode="auto",
            db=ctx.get("db"),
            enrich_company_name=True,
        )
        ctx["df_clean"] = df_clean
        ctx["prep_report"] = prep_report
        ctx["meta"] = meta

        # Update resolved canonical company name & ticker
        parsed_updated = dict(parsed)
        parsed_updated["ticker"] = meta["ticker"]
        parsed_updated["company_name"] = meta["company_name"]
        parsed_updated["market"] = meta["market"]

        closes = df_clean["Close"].astype(float)
        period_ret = round(((float(closes.iloc[-1]) - float(closes.iloc[0])) / max(float(closes.iloc[0]), 1e-6)) * 100.0, 2)
        summary_out = {
            "ticker": meta["ticker"],
            "company_name": meta["company_name"],
            "market": meta["market"],
            "currency": meta["currency"],
            "currency_symbol": meta["currency_symbol"],
            "data_source": meta["data_source"],
            "sessions_analyzed": int(len(df_clean)),
            "start_date": str(df_clean["Date"].iloc[0])[:10],
            "latest_date": str(df_clean["Date"].iloc[-1])[:10],
            "latest_close": round(float(closes.iloc[-1]), 2),
            "period_return_pct": period_ret,
            "preprocessing_report": prep_report,
        }
        return {
            "parsed_request": parsed_updated,
            "agent_outputs": {**state["agent_outputs"], "market_data": summary_out},
            "last_executed_agent": "market_data",
            "last_step_error": None,
            "plan": _update_step_duration(state["plan"], state["current_step_index"], t0),
        }
    except Exception as exc:
        return {
            "last_executed_agent": "market_data",
            "last_step_error": str(exc),
            "plan": _update_step_duration(state["plan"], state["current_step_index"], t0),
        }


async def node_fundamental_agent(state: SupervisorState) -> Dict[str, Any]:
    t0 = time.time()
    ctx = _RUNTIME_CTX[state["run_id"]]
    parsed = state["parsed_request"]
    step = state["plan"][state["current_step_index"]]

    try:
        sim_err = _should_simulate_failure(state, "fundamental", step["attempts"])
        if sim_err:
            raise RuntimeError(sim_err)

        res = await analyze_company_fundamentals(
            ticker=parsed["ticker"],
            market=parsed["market"],
            db=ctx.get("db"),
        )
        ctx["fundamental_full"] = res
        return {
            "agent_outputs": {**state["agent_outputs"], "fundamental": res},
            "last_executed_agent": "fundamental",
            "last_step_error": None,
            "plan": _update_step_duration(state["plan"], state["current_step_index"], t0),
        }
    except Exception as exc:
        return {
            "last_executed_agent": "fundamental",
            "last_step_error": str(exc),
            "plan": _update_step_duration(state["plan"], state["current_step_index"], t0),
        }


async def node_technical_agent(state: SupervisorState) -> Dict[str, Any]:
    t0 = time.time()
    ctx = _RUNTIME_CTX[state["run_id"]]
    parsed = state["parsed_request"]
    step = state["plan"][state["current_step_index"]]

    try:
        sim_err = _should_simulate_failure(state, "technical", step["attempts"])
        if sim_err:
            raise RuntimeError(sim_err)

        df_clean = ctx.get("df_clean")
        meta = ctx.get("meta")
        if df_clean is None or meta is None:
            df_clean, prep_report, meta = await fetch_and_preprocess_ohlcv(
                parsed["ticker"], requested_period=parsed["period"], market=parsed["market"],
                source_mode="auto", db=ctx.get("db"), enrich_company_name=True,
            )
            ctx["df_clean"] = df_clean
            ctx["prep_report"] = prep_report
            ctx["meta"] = meta

        params = {
            "sma_short": 20, "sma_long": 50, "sma_trend": 200,
            "ema_short": 12, "ema_medium": 20, "ema_long": 26, "ema_trend": 50,
            "rsi_period": 14, "vol_window": 20,
        }
        df_ind = compute_technical_indicators(df_clean, **params)
        bar_limit = PERIOD_BAR_COUNTS.get(parsed["period"])
        df_window = df_ind.tail(bar_limit).reset_index(drop=True) if bar_limit else df_ind.reset_index(drop=True)

        hist_trend = analyze_historical_trend(df_window)
        ind_summaries = build_indicator_summaries(df_window, params)
        tech_conditions = evaluate_technical_conditions(
            trend=hist_trend,
            indicators=ind_summaries,
            selected_indicators=["sma", "ema", "rsi", "macd", "volatility"],
            latest_close=float(df_window["Close"].iloc[-1]),
            currency_symbol=meta["currency_symbol"],
        )
        price_forecast = predict_future_stock_prices(df_clean, df_window)

        ctx["df_window"] = df_window
        ctx["ind_summaries"] = ind_summaries
        ctx["tech_conditions"] = tech_conditions
        ctx["price_forecast"] = price_forecast

        out = {
            "ticker": meta["ticker"],
            "period": parsed["period"],
            "chart_points": int(len(df_window)),
            "historical_trend": hist_trend,
            "indicators": ind_summaries,
            "technical_conditions": tech_conditions,
            "price_forecast": price_forecast,
        }
        return {
            "agent_outputs": {**state["agent_outputs"], "technical": out},
            "last_executed_agent": "technical",
            "last_step_error": None,
            "plan": _update_step_duration(state["plan"], state["current_step_index"], t0),
        }
    except Exception as exc:
        return {
            "last_executed_agent": "technical",
            "last_step_error": str(exc),
            "plan": _update_step_duration(state["plan"], state["current_step_index"], t0),
        }


async def node_news_agent(state: SupervisorState) -> Dict[str, Any]:
    t0 = time.time()
    ctx = _RUNTIME_CTX[state["run_id"]]
    parsed = state["parsed_request"]
    step = state["plan"][state["current_step_index"]]

    try:
        sim_err = _should_simulate_failure(state, "news", step["attempts"])
        if sim_err:
            raise RuntimeError(sim_err)

        fund_data = state["agent_outputs"].get("fundamental") or {}
        sector = fund_data.get("sector") if fund_data.get("sector") not in (None, "N/A") else None

        res = await analyze_company_news_and_sentiment(
            ticker=parsed["ticker"],
            company_name=parsed["company_name"],
            market=parsed["market"],
            sector=sector,
        )
        ctx["news_full"] = res
        return {
            "agent_outputs": {**state["agent_outputs"], "news": res},
            "last_executed_agent": "news",
            "last_step_error": None,
            "plan": _update_step_duration(state["plan"], state["current_step_index"], t0),
        }
    except Exception as exc:
        return {
            "last_executed_agent": "news",
            "last_step_error": str(exc),
            "plan": _update_step_duration(state["plan"], state["current_step_index"], t0),
        }


async def node_risk_agent(state: SupervisorState) -> Dict[str, Any]:
    t0 = time.time()
    ctx = _RUNTIME_CTX[state["run_id"]]
    parsed = state["parsed_request"]
    step = state["plan"][state["current_step_index"]]

    try:
        sim_err = _should_simulate_failure(state, "risk", step["attempts"])
        if sim_err:
            raise RuntimeError(sim_err)

        df_clean = ctx.get("df_clean")
        df_window = ctx.get("df_window")
        meta = ctx.get("meta")
        prep_report = ctx.get("prep_report") or {}
        ind_summaries = ctx.get("ind_summaries")
        tech_conditions = ctx.get("tech_conditions")
        ml_forecast = ctx.get("price_forecast")

        if df_clean is None or meta is None:
            raise RuntimeError("Market Data is unavailable; Risk Analysis Agent cannot compute volatility or drawdown.")

        if df_window is None or ind_summaries is None or tech_conditions is None or ml_forecast is None:
            params = {
                "sma_short": 20, "sma_long": 50, "sma_trend": 200,
                "ema_short": 12, "ema_medium": 20, "ema_long": 26, "ema_trend": 50,
                "rsi_period": 14, "vol_window": 20,
            }
            df_ind = compute_technical_indicators(df_clean, **params)
            bar_limit = PERIOD_BAR_COUNTS.get(parsed["period"])
            df_window = df_ind.tail(bar_limit).reset_index(drop=True) if bar_limit else df_ind.reset_index(drop=True)
            hist_trend = analyze_historical_trend(df_window)
            ind_summaries = build_indicator_summaries(df_window, params)
            tech_conditions = evaluate_technical_conditions(
                trend=hist_trend, indicators=ind_summaries,
                selected_indicators=["sma", "ema", "rsi", "macd", "volatility"],
                latest_close=float(df_window["Close"].iloc[-1]),
                currency_symbol=meta["currency_symbol"],
            )
            ml_forecast = predict_future_stock_prices(df_clean, df_window)

        fundamental = state["agent_outputs"].get("fundamental") or {}
        news = state["agent_outputs"].get("news") or {}

        fund_err = None
        if not fundamental:
            f_step = next((s for s in state["plan"] if s["agent"] == "fundamental"), None)
            fund_err = f_step.get("last_error") if f_step else "Fundamental analysis did not run."

        news_err = None
        if not news:
            n_step = next((s for s in state["plan"] if s["agent"] == "news"), None)
            news_err = n_step.get("last_error") if n_step else "News & sentiment analysis unavailable."

        sector = fundamental.get("sector") if fundamental.get("sector") not in (None, "N/A", "") else None
        industry = fundamental.get("industry") if fundamental.get("industry") not in (None, "N/A", "") else None

        vol_analysis = compute_historical_volatility_analysis(df_clean, df_window, ind_summaries["volatility"])
        drawdown = compute_drawdown_analysis(df_window)
        fin_sector = identify_financial_and_sector_risks(fundamental, news, sector, industry)
        conflicts = detect_cross_agent_conflicts(fundamental, tech_conditions, ml_forecast, news)
        missing_audit = audit_missing_and_outdated_info(
            df_window, meta, prep_report, fundamental, news, fund_err, news_err
        )
        alt_scenarios = build_alternative_scenarios(df_window, ml_forecast, vol_analysis, drawdown, fin_sector)
        uncertainty = build_uncertainty_and_limitations(ml_forecast, vol_analysis, missing_audit, news, conflicts)
        overall = _compute_overall_risk(
            vol_analysis, drawdown, fin_sector, conflicts, missing_audit,
            parsed["company_name"], parsed["ticker"]
        )

        risk_out = {
            "overall_risk": overall,
            "historical_volatility": vol_analysis,
            "maximum_drawdown": drawdown,
            "financial_and_sector_risks": fin_sector,
            "conflicting_findings": conflicts,
            "missing_or_outdated_information": missing_audit,
            "alternative_scenarios": alt_scenarios,
            "uncertainty_and_limitations": uncertainty,
        }
        return {
            "agent_outputs": {**state["agent_outputs"], "risk": risk_out},
            "last_executed_agent": "risk",
            "last_step_error": None,
            "plan": _update_step_duration(state["plan"], state["current_step_index"], t0),
        }
    except Exception as exc:
        return {
            "last_executed_agent": "risk",
            "last_step_error": str(exc),
            "plan": _update_step_duration(state["plan"], state["current_step_index"], t0),
        }


def _update_step_duration(plan: List[Dict[str, Any]], idx: int, start_t: float) -> List[Dict[str, Any]]:
    updated = [dict(s) for s in plan]
    updated[idx]["duration_ms"] = round((time.time() - start_t) * 1000.0, 1)
    return updated


async def node_validate_step(state: SupervisorState) -> Dict[str, Any]:
    idx = state["current_step_index"]
    agent = state["last_executed_agent"] or state["plan"][idx]["agent"]
    err = state.get("last_step_error")
    payload = state["agent_outputs"].get(agent)

    val = _validate_agent_output(agent, payload if err is None else None, err)

    plan = [dict(s) for s in state["plan"]]
    step = plan[idx]
    log = state["execution_log"]
    agent_outputs = dict(state["agent_outputs"])

    if val["status"] in ("valid", "partial"):
        step["status"] = "completed" if val["status"] == "valid" else "partial"
        step["validation_status"] = val["status"]
        step["last_error"] = None
        step["missing_fields"] = val["missing_fields"]
        log = _log_event(
            log,
            node="validate_step",
            event_type="validation_passed" if val["status"] == "valid" else "validation_partial",
            agent=agent,
            status=step["status"],
            message=(
                f"Validated {step['label']} ({val['status']}; {len(val['checks_passed'])} check(s) passed"
                + (f", {len(val['missing_fields'])} gap(s) flagged" if val["missing_fields"] else "")
                + ")."
            ),
        )
    else:
        reason = "; ".join(val["issues"]) or "Structured validation failed"
        step["last_error"] = reason
        step["validation_status"] = "failed"
        step["missing_fields"] = val["missing_fields"]

        # Retry within configured limit (attempts counts 1 initial + up to max_retries retries)
        if step["attempts"] <= step["max_retries"]:
            step["status"] = "retry_scheduled"
            # Remove stale invalid output before retry
            agent_outputs.pop(agent, None)
            log = _log_event(
                log,
                node="validate_step",
                event_type="validation_retry",
                agent=agent,
                status="retry_scheduled",
                message=f"{step['label']} failed validation ({reason}). Scheduling retry {step['attempts']}/{step['max_retries']}.",
            )
            await asyncio.sleep(0.15)
        else:
            # Exhausted retries: explicitly mark unavailable without inventing placeholder data
            step["status"] = "unavailable"
            step["validation_status"] = "unavailable"
            agent_outputs[agent] = {
                "status": "unavailable",
                "reason": reason,
                "fabricated_data": False,
                "note": f"{step['label']} failed after {step['attempts']} attempt(s) and is marked unavailable without inventing data.",
            }
            log = _log_event(
                log,
                node="validate_step",
                event_type="marked_unavailable",
                agent=agent,
                status="unavailable",
                message=f"{step['label']} exhausted {step['max_retries']} retries ({reason}). Marked unavailable; no data invented.",
            )

    plan[idx] = step
    return {
        "plan": plan,
        "agent_outputs": agent_outputs,
        "validation_results": {**state["validation_results"], agent: val},
        "last_step_status": step["status"],
        "execution_log": log,
    }


async def node_conflict_detector(state: SupervisorState) -> Dict[str, Any]:
    outputs = state["agent_outputs"]
    fund = outputs.get("fundamental") if _is_usable(outputs.get("fundamental")) else {}
    tech = outputs.get("technical") if _is_usable(outputs.get("technical")) else {}
    news = outputs.get("news") if _is_usable(outputs.get("news")) else {}
    risk = outputs.get("risk") if _is_usable(outputs.get("risk")) else {}

    if risk and risk.get("conflicting_findings"):
        conflicts = dict(risk["conflicting_findings"])
    else:
        cond = tech.get("technical_conditions") or {}
        fc = tech.get("price_forecast") or {}
        conflicts = detect_cross_agent_conflicts(fund, cond, fc, news)

    degraded = [
        f"{s['label']} ({s['status']}: {s.get('last_error') or ', '.join(s.get('missing_fields') or ['partial'])})"
        for s in state["plan"]
        if s["status"] in ("unavailable", "partial")
    ]
    conflicts["degraded_or_unavailable_steps"] = degraded

    log = _log_event(
        state["execution_log"],
        node="conflict_detector",
        event_type="conflict_check",
        status="completed",
        message=(
            f"Supervisor conflict audit complete: {conflicts.get('conflict_count', 0)} conflict(s), "
            f"Agreement={conflicts.get('agreement_score_pct', 100)}%, Unavailable/Partial steps={len(degraded)}."
        ),
    )
    return {"conflicting_findings": conflicts, "execution_log": log}


def _is_usable(payload: Optional[Dict[str, Any]]) -> bool:
    return bool(isinstance(payload, dict) and payload and payload.get("status") != "unavailable")


def _synthesize_supervisor_verdict(state: SupervisorState) -> Tuple[str, str]:
    outputs = state["agent_outputs"]
    fund = outputs.get("fundamental") if _is_usable(outputs.get("fundamental")) else {}
    tech = outputs.get("technical") if _is_usable(outputs.get("technical")) else {}
    news = outputs.get("news") if _is_usable(outputs.get("news")) else {}
    risk = outputs.get("risk") if _is_usable(outputs.get("risk")) else {}
    conflicts = state.get("conflicting_findings") or {}

    bullish_signals = 0
    bearish_signals = 0

    prof_range = (fund.get("profitability_analysis") or {}).get("profitability_range")
    if prof_range == "Highly Profitable":
        bullish_signals += 1
    elif prof_range == "Not Profitable":
        bearish_signals += 1

    tech_sig = (tech.get("technical_conditions") or {}).get("overall_signal")
    if tech_sig == "Upward Trend":
        bullish_signals += 1
    elif tech_sig == "Downward Trend":
        bearish_signals += 1

    news_lbl = (news.get("overall_sentiment") or {}).get("label")
    if news_lbl == "Positive":
        bullish_signals += 1
    elif news_lbl == "Negative":
        bearish_signals += 1

    risk_lvl = (risk.get("overall_risk") or {}).get("risk_level", "Moderate Risk")
    has_conflicts = bool(conflicts.get("conflicts_detected"))

    if risk_lvl in ("High Risk", "Severe Risk") and bearish_signals >= bullish_signals:
        rec = "CAUTIOUS / AVOID (HIGH RISK)"
    elif has_conflicts:
        rec = "HOLD / CAUTIOUS REVIEW (CONFLICTING SIGNALS)"
    elif bullish_signals >= 2 and bearish_signals == 0:
        rec = "CONSTRUCTIVE / ACCUMULATE"
    elif bearish_signals >= 2 and bullish_signals == 0:
        rec = "UNDERPERFORM / DEFENSIVE STANCE"
    else:
        rec = "NEUTRAL / MONITOR CATALYSTS"

    completed = [s["agent"] for s in state["plan"] if s["status"] == "completed"]
    unavailable = [s["agent"] for s in state["plan"] if s["status"] == "unavailable"]
    confidence = "High" if (len(completed) >= 4 and not unavailable and not has_conflicts) else ("Moderate" if len(completed) >= 2 else "Limited")
    return rec, confidence


def _build_agent_verdicts(state: SupervisorState, sym: str) -> List[Dict[str, Any]]:
    """Produce a concise structured verdict and supporting evidence for each specialized agent."""
    outputs = state["agent_outputs"]
    plan = state["plan"]
    period = (state.get("parsed_request") or {}).get("period", "1y")
    verdicts: List[Dict[str, Any]] = []

    for step in plan:
        ag = step["agent"]
        label = step["label"]
        st = step["status"]
        payload = outputs.get(ag)

        if st == "unavailable" or not _is_usable(payload):
            reason = (payload or {}).get("reason") if isinstance(payload, dict) else step.get("last_error")
            verdicts.append({
                "agent": ag,
                "label": label,
                "status": st,
                "verdict": "Unavailable (Not Fabricated)",
                "tone": "unavailable",
                "rationale": (
                    f"{label} failed retrieval/validation ({reason or 'data unavailable'}); "
                    "no synthetic metrics were generated."
                ),
            })
            continue

        if ag == "market_data":
            ret = float(payload.get("period_return_pct") or 0.0)
            close_p = payload.get("latest_close")
            sessions = payload.get("sessions_analyzed")
            src = payload.get("data_source") or "Live Feed"
            if ret >= 5.0:
                v, tone = f"Positive Momentum ({ret:+.2f}%)", "positive"
            elif ret <= -5.0:
                v, tone = f"Negative Drift ({ret:+.2f}%)", "negative"
            else:
                v, tone = f"Range-Bound ({ret:+.2f}%)", "neutral"
            rat = f"Latest close {sym}{close_p:,.2f} over {sessions} clean sessions ({period.upper()}; {src})."

        elif ag == "fundamental":
            prof = payload.get("profitability_analysis") or {}
            debt = payload.get("debt_and_financial_stability_analysis") or {}
            rev = payload.get("revenue_and_earnings_analysis") or {}
            ratios = payload.get("financial_ratios_calculation") or {}
            prof_tier = prof.get("profitability_range", "Data Unavailable")
            stab = debt.get("financial_stability_score")
            ni_g = rev.get("earnings_yoy_growth_pct")
            rev_g = rev.get("revenue_yoy_growth_pct")
            net_m = prof.get("net_profit_margin_pct")
            pe = ratios.get("pe_ratio")

            if prof_tier == "Not Profitable" or (stab is not None and stab < 45) or (ni_g is not None and ni_g <= -15.0):
                v, tone = "Weak / Declining Fundamentals", "negative"
            elif prof_tier == "Highly Profitable" and (stab is None or stab >= 65) and (ni_g is None or ni_g > -5.0):
                v, tone = "Fundamentally Strong", "positive"
            elif prof_tier == "Data Unavailable":
                v, tone = "Incomplete Financial Coverage", "neutral"
            else:
                v, tone = "Moderately Healthy / Mixed", "neutral"

            bits = [f"{prof_tier}"]
            if net_m is not None:
                bits.append(f"Net Margin {net_m:.1f}%")
            if rev_g is not None:
                bits.append(f"Rev YoY {rev_g:+.1f}%")
            if ni_g is not None:
                bits.append(f"Earnings YoY {ni_g:+.1f}%")
            if stab is not None:
                bits.append(f"Stability {stab}/100")
            if pe is not None:
                bits.append(f"P/E {pe:.1f}x")
            rat = " · ".join(bits) + "."

        elif ag == "technical":
            tc = payload.get("technical_conditions") or {}
            fc = payload.get("price_forecast") or {}
            ind = payload.get("indicators") or {}
            sig = tc.get("overall_signal", "Mixed Signals")
            rsi_val = (ind.get("rsi") or {}).get("rsi_14")
            fc_chg = fc.get("predicted_change_pct") if fc.get("available") else None
            fc_target = fc.get("predicted_target_close") if fc.get("available") else None

            if sig == "Upward Trend":
                tone = "positive"
            elif sig == "Downward Trend":
                tone = "negative"
            else:
                tone = "neutral"

            v = sig + (f" (ML {fc_chg:+.2f}%)" if fc_chg is not None else "")
            fc_bit = (
                f"ML {fc.get('horizon_short')} target {sym}{fc_target} ({fc_chg:+.2f}%)."
                if fc.get("available")
                else "ML forecast unavailable."
            )
            rsi_bit = f"RSI-14={rsi_val}. " if rsi_val is not None else ""
            rat = f"{rsi_bit}{fc_bit}"

        elif ag == "news":
            ov = payload.get("overall_sentiment") or {}
            ev = payload.get("event_counts") or {}
            lbl = ov.get("label", "Neutral")
            score = float(ov.get("score") or 0.0)
            cnts = ov.get("counts") or {}
            if lbl == "Positive" or (score >= 8.0 and cnts.get("positive", 0) > cnts.get("negative", 0)):
                v, tone = f"Positive Sentiment ({score:+.1f})", "positive"
            elif lbl == "Negative" or (score <= -5.0 and cnts.get("negative", 0) > cnts.get("positive", 0)):
                v, tone = f"Negative Sentiment ({score:+.1f})", "negative"
            else:
                v, tone = f"Neutral Sentiment ({score:+.1f})", "neutral"
            rat = (
                f"{payload.get('total_articles', 0)} items ({cnts.get('positive', 0)} Pos / "
                f"{cnts.get('neutral', 0)} Neu / {cnts.get('negative', 0)} Neg); "
                f"Events: {ev.get('earnings', 0)} Earnings, {ev.get('acquisitions', 0)} M&A, "
                f"{ev.get('regulatory', 0)} Regulatory."
            )

        elif ag == "risk":
            ov_r = payload.get("overall_risk") or {}
            vol = payload.get("historical_volatility") or {}
            mdd = payload.get("maximum_drawdown") or {}
            alt = payload.get("alternative_scenarios") or {}
            opp = alt.get("opposite_scenario") or {}
            rlvl = ov_r.get("risk_level", "Moderate Risk")
            rscore = ov_r.get("composite_risk_score")
            if rlvl in ("High Risk", "Severe Risk"):
                tone = "negative"
            elif rlvl == "Low Risk":
                tone = "positive"
            else:
                tone = "neutral"
            v = f"{rlvl} ({rscore}/100)"
            opp_txt = (
                f" Counter-ML scenario: {opp.get('direction')} {opp.get('expected_change_pct'):+.2f}%."
                if opp.get("expected_change_pct") is not None
                else ""
            )
            rat = (
                f"20D Vol {vol.get('vol_20d_ann_pct')}%, Max Drawdown {mdd.get('max_drawdown_pct')}%, "
                f"Data Reliability {((payload.get('missing_or_outdated_information') or {}).get('reliability_score'))}/100.{opp_txt}"
            )
        else:
            v, tone, rat = st.title(), "neutral", "Completed execution."

        verdicts.append({
            "agent": ag,
            "label": label,
            "status": st,
            "verdict": v,
            "tone": tone,
            "rationale": rat,
        })

    return verdicts


async def node_report_generator(state: SupervisorState) -> Dict[str, Any]:
    parsed = state["parsed_request"]
    outputs = state["agent_outputs"]
    conflicts = state.get("conflicting_findings") or {}
    plan = state["plan"]

    ticker = parsed["ticker"]
    cname = parsed["company_name"]
    mkt = parsed["market"]
    period = parsed["period"]
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    rec, confidence = _synthesize_supervisor_verdict(state)

    completed_agents = [s["label"] for s in plan if s["status"] == "completed"]
    partial_agents = [s["label"] for s in plan if s["status"] == "partial"]
    unavailable_agents = [
        f"{s['label']} ({s.get('last_error') or 'failed validation'})"
        for s in plan
        if s["status"] == "unavailable"
    ]

    md = outputs.get("market_data") if _is_usable(outputs.get("market_data")) else None
    fund = outputs.get("fundamental") if _is_usable(outputs.get("fundamental")) else None
    tech = outputs.get("technical") if _is_usable(outputs.get("technical")) else None
    news = outputs.get("news") if _is_usable(outputs.get("news")) else None
    risk = outputs.get("risk") if _is_usable(outputs.get("risk")) else None

    sym = (md or {}).get("currency_symbol") or ("₹" if ticker.endswith((".NS", ".BO")) else "$")
    agent_verdicts = _build_agent_verdicts(state, sym)

    lines: List[str] = [
        f"# Supervised Multi-Agent Investment Research Report: {cname} ({ticker})",
        f"**Market:** {mkt} | **Window:** {period.upper()} | **Generated:** {now_str}",
        f"**User Research Request:** _{parsed['raw_query']}_",
        f"**Supervisor Verdict:** **{rec}** (Confidence: {confidence})",
        "",
        "---",
        "",
        "## Executive Orchestration Summary",
        f"- **Agents Completed:** {len(completed_agents)}/{len(plan)}"
        + (f" ({', '.join(completed_agents)})" if completed_agents else ""),
    ]
    if partial_agents:
        lines.append(f"- **Agents Partial:** {', '.join(partial_agents)}")
    if unavailable_agents:
        lines.append(
            f"- **Agents Unavailable (Not Fabricated):** {', '.join(unavailable_agents)}"
        )
    lines.append(
        f"- **Cross-Agent Agreement:** {conflicts.get('agreement_score_pct', 100)}% "
        f"({conflicts.get('conflict_count', 0)} disagreement(s) identified)"
    )
    lines.append("")

    # Per-Agent Verdicts Summary
    lines.append("## Agent-by-Agent Verdicts")
    for av in agent_verdicts:
        lines.append(f"- **{av['label']}:** **{av['verdict']}** — {av['rationale']}")
    lines.append("")

    # Section 1: Market Data
    lines.append("## 1. Market Data & OHLCV Preprocessing")
    if md:
        lines.extend([
            f"- **Latest Close ({md.get('latest_date')}):** {sym}{md.get('latest_close'):,.2f}",
            f"- **Period Price Return ({period.upper()}):** {md.get('period_return_pct'):+.2f}% across {md.get('sessions_analyzed')} sessions",
            f"- **Data Source:** {md.get('data_source')}",
            "",
        ])
    else:
        lines.append("_Market Data Agent unavailable — no synthetic pricing data generated._\n")

    # Section 2: Fundamental
    lines.append("## 2. Fundamental Analysis Findings")
    if fund:
        rev = fund.get("revenue_and_earnings_analysis") or {}
        prof = fund.get("profitability_analysis") or {}
        debt = fund.get("debt_and_financial_stability_analysis") or {}
        ratios = fund.get("financial_ratios_calculation") or {}
        dq = fund.get("missing_or_inconsistent_financial_info") or {}
        lines.extend([
            f"- **Sector / Industry:** {fund.get('sector', 'N/A')} / {fund.get('industry', 'N/A')}",
            f"- **Profitability Tier:** {prof.get('profitability_range', 'N/A')} (Net Margin: {prof.get('net_profit_margin_pct')}%, ROE: {prof.get('roe_pct')}%)",
            f"- **Growth YoY:** Revenue {rev.get('revenue_yoy_growth_pct')}% | Earnings {rev.get('earnings_yoy_growth_pct')}%",
            f"- **Debt & Stability:** {debt.get('stability_category', 'N/A')} (Stability Score: {debt.get('financial_stability_score')}/100, D/E: {debt.get('debt_to_equity_ratio')})",
            f"- **Valuation Multiples:** P/E {ratios.get('pe_ratio')}x | P/B {ratios.get('pb_ratio')}x ({ratios.get('valuation_tier', 'N/A')})",
            f"- **Data Completeness:** {dq.get('data_completeness_pct')}% ({dq.get('reliability_status')})",
            "",
        ])
    elif any(s["agent"] == "fundamental" for s in plan):
        reason = (outputs.get("fundamental") or {}).get("reason", "Retrieval failed")
        lines.append(f"_Fundamental Analysis Agent marked **unavailable** ({reason}). No financial metrics were invented._\n")
    else:
        lines.append("_Fundamental Analysis was not included in this focused query plan._\n")

    # Section 3: Technical & ML Forecast
    lines.append("## 3. Technical Analysis & ML Price Forecast")
    if tech:
        tc = tech.get("technical_conditions") or {}
        fc = tech.get("price_forecast") or {}
        ind = tech.get("indicators") or {}
        rsi = (ind.get("rsi") or {}).get("rsi_14")
        macd_sig = (ind.get("macd") or {}).get("signal")
        lines.extend([
            f"- **Technical Condition Verdict:** {tc.get('overall_signal', 'N/A')} — {tc.get('narrative_explanation', '')}",
            f"- **Key Indicators:** RSI-14 = {rsi} | MACD Histogram = {(ind.get('macd') or {}).get('histogram')}",
        ])
        if fc.get("available"):
            lines.append(
                f"- **ML Forecast ({fc.get('horizon_label')}):** {sym}{fc.get('predicted_target_close')} "
                f"({fc.get('predicted_change_pct'):+.2f}%; 80% CI {sym}{fc.get('lower_target_close')}–{sym}{fc.get('upper_target_close')})"
            )
        lines.append("")
    elif any(s["agent"] == "technical" for s in plan):
        reason = (outputs.get("technical") or {}).get("reason", "Computation failed")
        lines.append(f"_Technical Analysis Agent marked **unavailable** ({reason})._\n")
    else:
        lines.append("_Technical Analysis was not included in this focused query plan._\n")

    # Section 4: News & Sentiment
    lines.append("## 4. Financial News & Sentiment Analysis")
    if news:
        ov = news.get("overall_sentiment") or {}
        ev = news.get("event_counts") or {}
        lines.extend([
            f"- **Overall News Sentiment:** {ov.get('label')} (Net Score: {ov.get('score')}, Confidence: {ov.get('confidence_pct')}% across {news.get('total_articles')} items)",
            f"- **Corporate Events:** Earnings ({ev.get('earnings', 0)}), Acquisitions/M&A ({ev.get('acquisitions', 0)}), Regulatory ({ev.get('regulatory', 0)}), Official Filings ({ev.get('official_announcements', 0)})",
            f"- **Summary:** {news.get('executive_summary', '')}",
            "",
        ])
    elif any(s["agent"] == "news" for s in plan):
        reason = (outputs.get("news") or {}).get("reason", "Retrieval failed")
        lines.append(
            f"_**News & Sentiment Analysis Unavailable:** {reason}. "
            "Per supervisor policy, no synthetic headlines or sentiment scores were invented to fill the gap._\n"
        )
    else:
        lines.append("_News & Sentiment Analysis was not included in this focused query plan._\n")

    # Section 5: Risk & Alternative Scenarios
    lines.append("## 5. Risk Evaluation & Counter-Forecast Scenarios")
    if risk:
        ov_r = risk.get("overall_risk") or {}
        vol = risk.get("historical_volatility") or {}
        mdd = risk.get("maximum_drawdown") or {}
        alt = risk.get("alternative_scenarios") or {}
        opp = alt.get("opposite_scenario") or {}
        lines.extend([
            f"- **Composite Risk Level:** {ov_r.get('risk_level')} ({ov_r.get('composite_risk_score')}/100)",
            f"- **Volatility & Tail Risk:** 20D Vol {vol.get('vol_20d_ann_pct')}% | Downside Dev {vol.get('downside_deviation_ann_pct')}% | 95% CVaR {vol.get('cvar_95_daily_pct')}%",
            f"- **Maximum Drawdown:** {mdd.get('max_drawdown_pct')}% (Peak {mdd.get('peak_date')} -> Trough {mdd.get('trough_date')})",
            f"- **Opposite Counter-Scenario ({opp.get('title')}):** {sym}{opp.get('target_close')} ({opp.get('expected_change_pct'):+.2f}%, {opp.get('probability_band')})",
            "",
        ])
    elif any(s["agent"] == "risk" for s in plan):
        reason = (outputs.get("risk") or {}).get("reason", "Risk assessment unavailable")
        lines.append(f"_Risk Analysis Agent marked **unavailable** ({reason})._\n")
    else:
        lines.append("_Risk Analysis was not included in this focused query plan._\n")

    # Section 6: Conflicting Findings
    lines.append("## 6. Conflicting Findings Across Agents")
    if conflicts.get("conflicts"):
        for c in conflicts["conflicts"]:
            lines.append(f"- **[{c.get('severity')}] {c.get('pair')} ({c.get('type')}):** {c.get('implication')}")
    else:
        lines.append("- No major inter-agent contradictions detected across available analyses.")
    lines.extend([
        "",
        "---",
        "*Disclaimer: Generated by an automated LangGraph Multi-Agent Research Supervisor for research evaluation only; not financial advice.*",
    ])

    exec_summary = (
        f"Supervisor orchestrated {len(plan)} agent stage(s) for {cname} ({ticker}): "
        f"{len(completed_agents)} completed, {len(partial_agents)} partial, {len(unavailable_agents)} unavailable. "
        f"Verdict: {rec} ({confidence} confidence)."
    )

    report_obj = {
        "title": f"Multi-Agent Stock Research Report — {cname} ({ticker})",
        "generated_at": _utc_now(),
        "recommendation": rec,
        "confidence": confidence,
        "executive_summary": exec_summary,
        "agent_verdicts": agent_verdicts,
        "completed_agents": completed_agents,
        "partial_agents": partial_agents,
        "unavailable_agents": unavailable_agents,
        "markdown_content": "\n".join(lines),
    }

    log = _log_event(
        state["execution_log"],
        node="report_generator",
        event_type="report_generated",
        status="completed",
        message=f"Final multi-agent report compiled ({rec}; {len(lines)} lines).",
    )
    return {
        "report_triggered": True,
        "final_report": report_obj,
        "execution_log": log,
    }


def _build_supervisor_graph():
    wf = StateGraph(SupervisorState)
    wf.add_node("understand_request", node_understand_request)
    wf.add_node("plan_research", node_plan_research)
    wf.add_node("supervisor_router", node_supervisor_router)
    wf.add_node("market_data_agent", node_market_data_agent)
    wf.add_node("fundamental_agent", node_fundamental_agent)
    wf.add_node("technical_agent", node_technical_agent)
    wf.add_node("news_agent", node_news_agent)
    wf.add_node("risk_agent", node_risk_agent)
    wf.add_node("validate_step", node_validate_step)
    wf.add_node("conflict_detector", node_conflict_detector)
    wf.add_node("report_generator", node_report_generator)

    wf.add_edge(START, "understand_request")
    wf.add_edge("understand_request", "plan_research")
    wf.add_edge("plan_research", "supervisor_router")

    wf.add_conditional_edges(
        "supervisor_router",
        _route_from_supervisor,
        {
            "market_data_agent": "market_data_agent",
            "fundamental_agent": "fundamental_agent",
            "technical_agent": "technical_agent",
            "news_agent": "news_agent",
            "risk_agent": "risk_agent",
            "conflict_detector": "conflict_detector",
        },
    )

    for worker in ("market_data_agent", "fundamental_agent", "technical_agent", "news_agent", "risk_agent"):
        wf.add_edge(worker, "validate_step")

    wf.add_edge("validate_step", "supervisor_router")
    wf.add_edge("conflict_detector", "report_generator")
    wf.add_edge("report_generator", END)

    return wf.compile()


_SUPERVISOR_GRAPH = _build_supervisor_graph()


def get_langgraph_topology() -> Dict[str, Any]:
    """Return the compiled LangGraph nodes and directed/conditional edges for UI visualization."""
    g = _SUPERVISOR_GRAPH.get_graph()
    nodes = [
        {"id": str(nid), "label": str(nid).replace("_", " ").title()}
        for nid in g.nodes.keys()
    ]
    edges = [
        {
            "source": str(e.source),
            "target": str(e.target),
            "conditional": bool(getattr(e, "conditional", False)),
            "label": str(e.data) if getattr(e, "data", None) is not None else "",
        }
        for e in g.edges
    ]
    return {"framework": "LangGraph", "nodes": nodes, "edges": edges}


async def run_supervisor_orchestration(
    *,
    query: str = "",
    ticker: Optional[str] = None,
    market: Optional[str] = None,
    period: Optional[str] = None,
    requested_agents: Optional[List[str]] = None,
    max_retries: int = 2,
    simulate_failure_agent: Optional[str] = None,
    simulate_failure_mode: str = "persistent",
    db: Optional[AsyncSession] = None,
) -> Dict[str, Any]:
    """Execute the full LangGraph Supervisor workflow cleanly and return structured state + final report."""
    run_id = uuid.uuid4().hex[:12]
    _RUNTIME_CTX[run_id] = {"db": db}

    safe_query = (query or "").strip() or (f"Run full stock research on {ticker}" if ticker else "Run full stock research on AAPL")
    clamped_retries = max(0, min(int(max_retries), 3))

    initial_state: SupervisorState = {
        "run_id": run_id,
        "raw_query": safe_query,
        "ticker_hint": ticker,
        "market_hint": market,
        "period_hint": period,
        "requested_agents": requested_agents,
        "max_retries": clamped_retries,
        "simulate_failure_agent": simulate_failure_agent,
        "simulate_failure_mode": simulate_failure_mode,
        "parsed_request": {},
        "plan": [],
        "current_step_index": 0,
        "last_executed_agent": None,
        "last_step_status": None,
        "last_step_error": None,
        "next_route": "conflict_detector",
        "agent_outputs": {},
        "validation_results": {},
        "conflicting_findings": {},
        "report_triggered": False,
        "final_report": {},
        "execution_log": [],
    }

    t_start = time.time()
    try:
        final_state = await _SUPERVISOR_GRAPH.ainvoke(
            initial_state,
            config={"recursion_limit": 60},
        )
    finally:
        _RUNTIME_CTX.pop(run_id, None)

    total_ms = round((time.time() - t_start) * 1000.0, 1)

    return {
        "run_id": run_id,
        "orchestrator": "LangGraph Supervisor Agent",
        "total_duration_ms": total_ms,
        "parsed_request": final_state["parsed_request"],
        "plan": final_state["plan"],
        "validation_results": final_state["validation_results"],
        "conflicting_findings": final_state["conflicting_findings"],
        "agent_outputs": final_state["agent_outputs"],
        "report_triggered": final_state["report_triggered"],
        "final_report": final_state["final_report"],
        "execution_log": final_state["execution_log"],
        "graph_topology": get_langgraph_topology(),
    }
