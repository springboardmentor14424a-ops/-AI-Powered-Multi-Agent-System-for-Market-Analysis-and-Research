from __future__ import annotations

import inspect
import asyncio
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, TypedDict

from ..agents.specialist_agents import (
    run_fundamental_agent,
    run_news_agent,
    run_risk_agent,
    run_technical_agent,
)
from ..analytics.financial_math import validate_and_normalize_ohlcv
from ..providers.market_provider import (
    fetch_company_financials,
    fetch_market_history,
    fetch_permitted_news,
)

try:
    from langgraph.graph import END, StateGraph
except Exception:
    END = None
    StateGraph = None


class ResearchGraphState(TypedDict, total=False):
    taskId: str
    userId: str
    instrument: dict[str, Any]
    period: str
    dataSourceMode: str
    customBars: list[dict[str, Any]] | None
    status: str
    agentStatuses: dict[str, str]
    bars: list[dict[str, Any]]
    validation: dict[str, Any]
    financials: dict[str, Any]
    newsItems: list[dict[str, Any]]
    newsProvider: str
    newsWarnings: list[str]
    agentResults: dict[str, dict[str, Any]]
    conflicts: list[dict[str, Any]]
    scenarios: dict[str, str]
    report: dict[str, Any] | None
    errorSummary: str


ProgressCallback = Callable[[ResearchGraphState, str], Awaitable[None] | None]


def _format_market_cap(cap: float | None, ccy: str) -> str:
    if cap is None:
        return "Unavailable"
    if cap >= 1e12:
        return f"{ccy} {cap / 1e12:.2f}T"
    if cap >= 1e9:
        return f"{ccy} {cap / 1e9:.2f}B"
    if cap >= 1e6:
        return f"{ccy} {cap / 1e6:.2f}M"
    return f"{ccy} {cap:,.0f}"


async def _emit(cb: ProgressCallback | None, state: ResearchGraphState, message: str) -> None:
    if cb is None:
        return
    res = cb(state, message)
    if res is not None:
        await res




async def _run_agent_safely(
    name: str,
    fn: Callable[..., Any],
    **kwargs: Any,
) -> dict[str, Any]:
    """Run one specialist independently; convert unexpected errors into a failed result."""
    try:
        if inspect.iscoroutinefunction(fn):
            result = await fn(**kwargs)
        else:
            result = await asyncio.to_thread(fn, **kwargs)

        # Handle sync wrappers that return a coroutine too.
        if inspect.isawaitable(result):
            result = await result

        if not isinstance(result, dict) or not result.get("status"):
            raise ValueError("Agent returned an invalid result payload.")

        return result

    except Exception as exc:
        return {
            "agent": name,
            "status": "failed",
            "trendBias": "unavailable",
            "findings": [],
            "dataGaps": [
                f"{name} agent failed unexpectedly: {type(exc).__name__}."
            ],
            "limitations": [
                f"{name} agent output is unavailable; the report may be partial."
            ],
            "error": f"{type(exc).__name__}: {str(exc)[:300]}",
        }


async def execute_supervisor_workflow(
    *,
    initial_state: ResearchGraphState,
    is_cancelled: Callable[[], bool],
    on_progress: ProgressCallback | None = None,
) -> ResearchGraphState:
    state: ResearchGraphState = dict(initial_state)
    state["agentStatuses"] = dict(initial_state.get("agentStatuses") or {
        "fundamental": "pending",
        "technical": "pending",
        "news": "pending",
        "risk": "pending",
        "report": "pending",
    })
    state["agentResults"] = dict(initial_state.get("agentResults") or {})

    async def node_collect_data(st: ResearchGraphState) -> ResearchGraphState:
        st["status"] = "running"
        inst = st["instrument"]
        await _emit(on_progress, st, f"Supervisor initialized workflow for {inst['exchange']}:{inst['ticker']}")
        if is_cancelled():
            st["status"] = "cancelled"
            return st

        mode = st.get("dataSourceMode", "live")
        if mode == "csv_import":
            custom = st.get("customBars") or []
            if len(custom) < 2:
                st["status"] = "failed"
                st["errorSummary"] = "User-imported CSV/Excel dataset contains fewer than 2 valid OHLCV bars."
                await _emit(on_progress, st, st["errorSummary"])
                return st
            normalized = validate_and_normalize_ohlcv(
                custom,
                provider="user-csv-import",
                provenance="user_imported",
                price_basis="unadjusted",
            )
            st["bars"] = normalized["bars"]
            st["validation"] = normalized["summary"]
            st["financials"] = {
                "provider": "unavailable-in-csv-import",
                "retrievedAt": datetime.now(timezone.utc).isoformat(),
                "currency": inst["currency"],
                "reportingPeriod": None,
                "asOfDate": normalized["summary"].get("dateTo") or None,
                "currentPrice": normalized["bars"][-1]["close"] if normalized["bars"] else None,
                "marketCap": None,
                "sharesOutstanding": None,
                "revenue": None,
                "revenuePrior": None,
                "netIncome": None,
                "netIncomePrior": None,
                "eps": None,
                "bookValuePerShare": None,
                "shareholdersEquity": None,
                "shareholdersEquityPrior": None,
                "totalDebt": None,
                "freeCashFlow": None,
                "operatingMarginPct": None,
                "netMarginPct": None,
                "sector": inst.get("sector"),
                "industry": inst.get("industry"),
                "description": None,
                "dataGaps": [
                    "CSV/Excel import supplies price/volume history only; financial statements are marked unavailable unless live provider lookup is selected."
                ],
            }
            st["newsItems"] = []
            st["newsProvider"] = "unavailable-in-csv-import"
            st["newsWarnings"] = ["CSV import runs technical and risk price analytics without fabricating news."]
            await _emit(on_progress, st, f"Validated {len(st['bars'])} user-imported OHLCV sessions.")
            return st

        fetch_mode = "demo" if mode == "demo" else "live"
        await _emit(on_progress, st, f"Collecting OHLCV price history ({fetch_mode} mode)...")
        history_payload = await fetch_market_history(inst, st["period"], fetch_mode)
        st["bars"] = history_payload["bars"]
        st["validation"] = history_payload["validation"]
        inst["currency"] = history_payload["currency"]
        await _emit(
            on_progress,
            st,
            f"Validated {len(st['bars'])} OHLCV sessions ({st['validation']['dateFrom']} to {st['validation']['dateTo']}).",
        )
        latest_close = st["bars"][-1]["close"] if st["bars"] else None
        fin_res, news_res = await asyncio.gather(
            fetch_company_financials(inst, latest_close, fetch_mode),
            fetch_permitted_news(inst, fetch_mode),
        )
        st["financials"] = fin_res
        st["newsItems"] = news_res["items"]
        st["newsProvider"] = news_res["provider"]
        st["newsWarnings"] = news_res["warnings"]
        return st

    async def node_specialists(st: ResearchGraphState) -> ResearchGraphState:
        if st.get("status") in {"failed", "cancelled"} or is_cancelled():
            if is_cancelled():
                st["status"] = "cancelled"
            return st

        st["agentStatuses"]["fundamental"] = "running"
        st["agentStatuses"]["technical"] = "running"
        st["agentStatuses"]["news"] = "running"
        await _emit(on_progress, st, "Supervisor dispatched Fundamental, Technical, and News & Sentiment agents in parallel.")

        inst = st["instrument"]
        mode = st.get("dataSourceMode", "live")
        fund_out, tech_out, news_out = await asyncio.gather(
            _run_agent_safely(
                "fundamental", run_fundamental_agent,
                instrument=inst, financials=st["financials"],
                data_source_mode=mode,
            ),
            _run_agent_safely(
                "technical", run_technical_agent,
                instrument=inst, bars=st["bars"],
                validation=st["validation"], data_source_mode=mode,
            ),
            _run_agent_safely(
                "news", run_news_agent,
                instrument=inst, news_items=st.get("newsItems") or [],
                provider=st.get("newsProvider") or "unavailable",
                provider_warnings=st.get("newsWarnings") or [],
                data_source_mode=mode,
            ),
        )

        st["agentResults"]["fundamental"] = fund_out
        st["agentResults"]["technical"] = tech_out
        st["agentResults"]["news"] = news_out
        st["agentStatuses"]["fundamental"] = fund_out["status"]
        st["agentStatuses"]["technical"] = tech_out["status"]
        st["agentStatuses"]["news"] = news_out["status"]
        await _emit(
            on_progress,
            st,
            f"Specialists finished — Fundamental: {fund_out['status']}, Technical: {tech_out['status']}, News: {news_out['status']}.",
        )
        return st

    async def node_risk_and_report(st: ResearchGraphState) -> ResearchGraphState:
        if st.get("status") in {"failed", "cancelled"} or is_cancelled():
            if is_cancelled():
                st["status"] = "cancelled"
            return st

        st["agentStatuses"]["risk"] = "running"
        await _emit(on_progress, st, "Supervisor dispatched Risk Analysis Agent for drawdown and cross-agent conflict checks.")

        fund_out = st["agentResults"]["fundamental"]
        tech_out = st["agentResults"]["technical"]
        news_out = st["agentResults"]["news"]

        try:
            risk_res = await asyncio.to_thread(
                run_risk_agent,
                instrument=st["instrument"],
                bars=st["bars"],
                validation=st["validation"],
                fundamental_output=fund_out,
                technical_output=tech_out,
                news_output=news_out,
                data_source_mode=st.get("dataSourceMode", "live"),
            )
            risk_out = risk_res["output"]
        except Exception as exc:
            risk_out = {
                "status": "failed",
                "trendBias": "unavailable",
                "findings": [],
                "dataGaps": [f"Risk agent failed unexpectedly: {type(exc).__name__}."],
                "limitations": ["Risk analysis is unavailable; the report may be partial."],
                "error": f"{type(exc).__name__}: {str(exc)[:300]}",
            }
            risk_res = {
                "output": risk_out,
                "conflicts": [],
                "scenarios": {},
            }
        st["agentResults"]["risk"] = risk_out
        st["agentStatuses"]["risk"] = risk_out["status"]
        st["conflicts"] = risk_res["conflicts"]
        st["scenarios"] = risk_res["scenarios"]

        validation = st["validation"]
        if not validation.get("isValid") or tech_out.get("status") == "failed":
            st["status"] = "failed"
            st["agentStatuses"]["report"] = "failed"
            st["errorSummary"] = "Minimum evidence gate failed: essential historical OHLCV data or technical computation failed."
            await _emit(on_progress, st, st["errorSummary"])
            return st

        st["agentStatuses"]["report"] = "running"
        await _emit(on_progress, st, "Supervisor compiling consolidated research report...")

        all_completed = all(
            out.get("status") == "completed"
            for out in (fund_out, tech_out, news_out, risk_out)
        )
        report_status = "final" if all_completed else "partial"
        bars = st["bars"]
        closes = [float(b["close"]) for b in bars]
        first_close = closes[0]
        last_close = closes[-1]
        period_return_pct = round(((last_close - first_close) / first_close) * 100.0, 2)
        period_high = max(float(b["high"]) for b in bars)
        period_low = min(float(b["low"]) for b in bars)
        avg_vol = round(sum(float(b["volume"]) for b in bars) / len(bars))
        inst = st["instrument"]
        mode = st.get("dataSourceMode", "live")
        fin = st["financials"]

        exec_summary = (
            f"{inst['companyName']} ({inst['exchange']}: {inst['ticker']}) posted a "
            f"{'+' if period_return_pct >= 0 else ''}{period_return_pct}% cumulative price change "
            f"from {validation['dateFrom']} to {validation['dateTo']}. "
            f"Technical conditions appear {tech_out.get('trendBias', 'mixed')}, fundamental status is {fund_out['status']}, "
            f"news sentiment is {news_out.get('trendBias') if news_out['status'] == 'completed' else 'unavailable'}, "
            f"and {len(st['conflicts'])} cross-agent conflict or coverage gap item(s) were flagged. "
            "This synthesis summarizes historical evidence and analytical interpretations without constituting investment advice."
        )

        sources = [
            {
                "title": f"{inst['ticker']} Historical OHLCV Market Data",
                "provider": validation["provider"],
                "retrievedAt": validation["retrievedAt"],
                "sourceType": "demo_sample" if mode == "demo" else "user_csv" if mode == "csv_import" else "market_data",
            },
            {
                "title": f"{inst['companyName']} Financial Statements & Profile",
                "provider": fin.get("provider") or "unavailable",
                "retrievedAt": fin.get("retrievedAt") or datetime.now(timezone.utc).isoformat(),
                "sourceType": "demo_sample" if mode == "demo" else "financials",
            },
        ]
        for n in (news_out.get("newsItems") or []):
            sources.append({
                "title": n["headline"],
                "provider": n["publisher"],
                "url": n["url"],
                "publishedAt": n.get("publishedAt"),
                "retrievedAt": n["retrievedAt"],
                "sourceType": "demo_sample" if mode == "demo" else "news_rss",
                "contentHash": n.get("contentHash"),
            })

        missing_info = list(dict.fromkeys(
            list(fund_out.get("dataGaps") or [])
            + list(tech_out.get("dataGaps") or [])
            + list(news_out.get("dataGaps") or [])
            + list(risk_out.get("dataGaps") or [])
        ))
        limitations = list(dict.fromkeys(
            list(fund_out.get("limitations") or [])
            + list(tech_out.get("limitations") or [])
            + list(news_out.get("limitations") or [])
            + list(risk_out.get("limitations") or [])
            + (
                ["OFFLINE DEMO MODE: Market prices, financial statements, and news headlines are deterministic demo fixtures for testing and education only."]
                if mode == "demo"
                else []
            )
        ))

        report = {
            "version": 1,
            "status": report_status,
            "title": f"{inst['companyName']} ({inst['exchange']}: {inst['ticker']}) — Multi-Agent Research Report",
            "generatedAt": datetime.now(timezone.utc).isoformat(),
            "taskId": st["taskId"],
            "instrument": inst,
            "period": st["period"],
            "dataSourceMode": mode,
            "validationSummary": validation,
            "executiveSummary": exec_summary,
            "companyOverview": {
                "summary": fin.get("description") or f"{inst['companyName']} trades on {inst['exchange']} under ticker {inst['ticker']} ({inst['currency']}).",
                "sector": fin.get("sector") or inst.get("sector"),
                "industry": fin.get("industry") or inst.get("industry"),
                "marketCapFormatted": _format_market_cap(fin.get("marketCap"), inst["currency"]),
                "currency": inst["currency"],
                "provenanceNote": (
                    "Demo Sample Fixture"
                    if mode == "demo"
                    else "User-Imported Historical Dataset"
                    if mode == "csv_import"
                    else f"Provider-Fetched ({fin.get('provider') or 'yahoo-finance'})"
                ),
            },
            "historicalPriceSummary": {
                "latestClose": last_close,
                "periodReturnPct": period_return_pct,
                "periodHigh": period_high,
                "periodLow": period_low,
                "avgDailyVolume": avg_vol,
                "observations": len(bars),
                "dateFrom": validation["dateFrom"],
                "dateTo": validation["dateTo"],
            },
            "fundamentalSection": fund_out,
            "technicalSection": tech_out,
            "newsSection": news_out,
            "riskSection": risk_out,
            "conflicts": st["conflicts"],
            "missingInformation": missing_info,
            "scenarios": st["scenarios"],
            "uncertaintyAndLimitations": limitations,
            "sources": sources,
            "methodologyNotes": [
                "Orchestration: LangGraph typed StateGraph supervisor running data collection, specialist agents, risk conflict synthesis, and report gate.",
                "Calculations: Deterministic Python engine for P/E, P/B, ROE, SMA(20/50), EMA(12/26), Wilder RSI(14), MACD(12,26,9), Annualized Volatility (252d), and Maximum Drawdown.",
                "Claim Provenance: Findings are tagged as source_fact, calculated_metric, or ai_interpretation.",
                "Security: External news headlines/snippets are fenced as untrusted data to prevent prompt injection.",
            ],
            "disclaimer": "RESEARCH & EDUCATIONAL USE ONLY: StockPilot is an analytical research workspace, not a licensed financial advisor, brokerage, or trading terminal. Outputs distinguish retrieved facts, deterministic calculations, and AI interpretations; none constitute buy/sell recommendations or guaranteed future performance.",
            "priceSeries": tech_out.get("chartSeries") or [],
        }

        st["report"] = report
        st["agentStatuses"]["report"] = "completed"
        st["status"] = "completed" if report_status == "final" else "partial"
        await _emit(on_progress, st, f"Report persisted ({report_status}). Workflow finished with status: {st['status']}.")
        return st

    if StateGraph is not None and END is not None:
        graph = StateGraph(ResearchGraphState)
        graph.add_node("collect_data", node_collect_data)
        graph.add_node("specialists", node_specialists)
        graph.add_node("risk_and_report", node_risk_and_report)
        graph.set_entry_point("collect_data")
        graph.add_edge("collect_data", "specialists")
        graph.add_edge("specialists", "risk_and_report")
        graph.add_edge("risk_and_report", END)
        compiled = graph.compile()
        return await compiled.ainvoke(state)

    state = await node_collect_data(state)
    state = await node_specialists(state)
    state = await node_risk_and_report(state)
    return state
