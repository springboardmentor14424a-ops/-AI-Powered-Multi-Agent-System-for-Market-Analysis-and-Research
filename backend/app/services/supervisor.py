import hashlib
import json
import operator
import time
from datetime import datetime, timezone
from typing import Annotated, Callable, TypedDict, TypeVar

import pandas as pd
from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError
from sqlalchemy.orm import Session

from ..analysis.forecast import ForecastSummary, forecast_all
from ..analysis.momentum import analyze_momentum
from ..analysis.risk import analyze_risk
from ..analysis.signals import analyze_signals
from ..analysis.trend import analyze_trend
from ..models import AgentResult, ResearchTask, SourceDocument
from ..schemas import AgentOutput
from . import market_data
from .fundamental_agent import analyze_fundamentals
from .market_data import NoDataError, ProviderError
from .news_agent import analyze_company_news
from .report_generator import generate_and_persist_report

MAX_RETRIES = 2
T = TypeVar("T")


class ResearchState(TypedDict):
    task_id: int
    user_id: int
    ticker: str
    market: str
    period: str
    simulate_mode: str
    fundamental_result: dict | None
    technical_result: dict | None
    news_result: dict | None
    risk_result: dict | None
    conflicts: list[dict]
    missing_flags: Annotated[list[str], operator.add]
    errors: Annotated[list[str], operator.add]
    task_status: str


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _yahoo_url(symbol: str, page: str = "") -> str:
    return f"https://finance.yahoo.com/quote/{symbol}{page}"


def _run_with_retries(
    fn: Callable[[], T],
    max_retries: int = MAX_RETRIES,
) -> tuple[T | None, str | None, str | None, int]:
    """Run fn with bounded retries on transient errors.

    Returns (value, status_on_error, error_message, attempts).
    NoDataError is treated as non-transient ('unavailable') without retrying.
    """
    attempts = 0
    last_error: str | None = None
    for attempt in range(max_retries + 1):
        attempts = attempt + 1
        try:
            return fn(), None, None, attempts
        except NoDataError as exc:
            return None, "unavailable", str(exc), attempts
        except Exception as exc:
            last_error = str(exc) or exc.__class__.__name__
    return None, "failed", last_error, attempts


def _validate_agent_output(raw: dict) -> dict:
    validated = AgentOutput.model_validate(raw)
    return validated.model_dump(mode="json")


def _fundamental_node(state: ResearchState) -> dict:
    t0 = time.perf_counter()
    ticker = state["ticker"]
    market = state["market"]

    data, err_status, err_msg, attempts = _run_with_retries(
        lambda: analyze_fundamentals(ticker, market)
    )
    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    if data is None:
        out = _validate_agent_output(
            {
                "agent_name": "fundamental",
                "status": err_status or "failed",
                "data": None,
                "sources": [],
                "limitations": [f"Fundamental analysis {err_status}: {err_msg}"],
                "error_message": err_msg,
                "attempts": attempts,
                "duration_ms": elapsed_ms,
                "generated_at": _now(),
            }
        )
        return {
            "fundamental_result": out,
            "missing_flags": [f"Fundamental agent {err_status}: {err_msg}"],
            "errors": [f"fundamental: {err_msg}"] if err_msg else [],
        }

    symbol = data.get("symbol", ticker)
    retrieved_at = data.get("analyzed_at") or _now()
    sources = [
        {
            "source_type": "financial_statements",
            "title": f"{symbol} fundamental profile & financial statements",
            "source_url": _yahoo_url(symbol, "/financials"),
            "published_at": None,
            "retrieved_at": retrieved_at,
        }
    ]
    limitations = list(data.get("data_quality_flags") or [])
    out = _validate_agent_output(
        {
            "agent_name": "fundamental",
            "status": "ok",
            "data": data,
            "sources": sources,
            "limitations": limitations,
            "error_message": None,
            "attempts": attempts,
            "duration_ms": elapsed_ms,
            "generated_at": _now(),
        }
    )
    return {
        "fundamental_result": out,
        "missing_flags": [f"Fundamental data flag: {flag}" for flag in limitations],
        "errors": [],
    }


def _technical_node(state: ResearchState) -> dict:
    t0 = time.perf_counter()
    ticker = state["ticker"]
    market = state["market"]
    period = state["period"]

    def _compute():
        history = market_data.fetch_history(ticker, market, "5Y")
        symbol = history["symbol"]
        analysis, df = analyze_trend(history, ticker.strip().upper(), symbol, market)
        momentum, df = analyze_momentum(df)
        signals, df = analyze_signals(df)
        try:
            forecast = forecast_all(df)
        except Exception:
            forecast = ForecastSummary(
                available=False,
                note="The forecast could not be calculated for this stock.",
            )
        return {
            "period": period,
            "symbol": symbol,
            "retrieved_at": history.get("retrieved_at") or _now(),
            "analysis": analysis.model_dump(mode="json"),
            "momentum": momentum.model_dump(mode="json"),
            "signals": signals.model_dump(mode="json"),
            "forecast": forecast.model_dump(mode="json"),
        }

    data, err_status, err_msg, attempts = _run_with_retries(_compute)
    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    if data is None:
        out = _validate_agent_output(
            {
                "agent_name": "technical",
                "status": err_status or "failed",
                "data": None,
                "sources": [],
                "limitations": [f"Technical analysis {err_status}: {err_msg}"],
                "error_message": err_msg,
                "attempts": attempts,
                "duration_ms": elapsed_ms,
                "generated_at": _now(),
            }
        )
        return {
            "technical_result": out,
            "missing_flags": [f"Technical agent {err_status}: {err_msg}"],
            "errors": [f"technical: {err_msg}"] if err_msg else [],
        }

    symbol = data["symbol"]
    limitations = list(data["analysis"].get("limitations") or [])
    sources = [
        {
            "source_type": "price_data",
            "title": f"{symbol} 5Y OHLCV price history (for {period} technical analysis)",
            "source_url": _yahoo_url(symbol, "/history"),
            "published_at": None,
            "retrieved_at": data["retrieved_at"],
        }
    ]
    out = _validate_agent_output(
        {
            "agent_name": "technical",
            "status": "ok",
            "data": data,
            "sources": sources,
            "limitations": limitations,
            "error_message": None,
            "attempts": attempts,
            "duration_ms": elapsed_ms,
            "generated_at": _now(),
        }
    )
    return {
        "technical_result": out,
        "missing_flags": [],
        "errors": [],
    }


def _news_node(state: ResearchState) -> dict:
    t0 = time.perf_counter()
    ticker = state["ticker"]
    market = state["market"]
    simulate_mode = state.get("simulate_mode", "none")
    sim_calls = {"n": 0}

    def _run_news():
        sim_calls["n"] += 1
        if simulate_mode == "missing_news":
            raise NoDataError("Simulated missing news feed (demo mode)")
        if simulate_mode == "transient_news_retry" and sim_calls["n"] == 1:
            raise ProviderError("Simulated transient Yahoo news timeout (demo mode)")
        return analyze_company_news(ticker, market, db=None, user_id=None)

    news_out, err_status, err_msg, attempts = _run_with_retries(_run_news)
    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    if news_out is None:
        out = _validate_agent_output(
            {
                "agent_name": "news",
                "status": err_status or "failed",
                "data": None,
                "sources": [],
                "limitations": [f"News analysis {err_status}: {err_msg}"],
                "error_message": err_msg,
                "attempts": attempts,
                "duration_ms": elapsed_ms,
                "generated_at": _now(),
            }
        )
        return {
            "news_result": out,
            "missing_flags": [f"News agent {err_status}: {err_msg}"],
            "errors": [f"news: {err_msg}"] if err_msg else [],
        }

    data = news_out.model_dump(mode="json")
    status = "ok" if news_out.available else "unavailable"
    sources = [
        {
            "source_type": "news_article",
            "title": art.title[:300],
            "source_url": art.url[:500] if art.url else None,
            "published_at": art.published_at,
            "retrieved_at": data["retrieved_at"],
        }
        for art in news_out.articles[:10]
        if art.url
    ]
    missing = []
    if not news_out.available:
        missing.append(f"News unavailable for {news_out.symbol}: no recent articles returned.")

    out = _validate_agent_output(
        {
            "agent_name": "news",
            "status": status,
            "data": data,
            "sources": sources,
            "limitations": list(news_out.limitations),
            "error_message": None if news_out.available else news_out.summary,
            "attempts": attempts,
            "duration_ms": elapsed_ms,
            "generated_at": _now(),
        }
    )
    return {
        "news_result": out,
        "missing_flags": missing,
        "errors": [],
    }


def _risk_node(state: ResearchState) -> dict:
    t0 = time.perf_counter()
    ticker = state["ticker"]
    market = state["market"]

    fund_res = state.get("fundamental_result") or {}
    tech_res = state.get("technical_result") or {}
    news_res = state.get("news_result") or {}

    fund_data = fund_res.get("data") if fund_res.get("status") == "ok" else None
    tech_analysis = (
        (tech_res.get("data") or {}).get("analysis")
        if tech_res.get("status") == "ok"
        else None
    )
    news_data = news_res.get("data") if news_res.get("status") in ("ok", "unavailable") else None

    def _compute_risk():
        close_df = None
        symbol = ticker.strip().upper()
        try:
            history = market_data.fetch_history(ticker, market, "5Y")
            symbol = history["symbol"]
            df = pd.DataFrame(history["prices"])
            if not df.empty:
                df["date"] = pd.to_datetime(df["date"])
                close_df = df.sort_values("date").set_index("date")
        except NoDataError:
            close_df = None

        return analyze_risk(
            close_df=close_df,
            ticker=ticker,
            symbol=symbol,
            market=market,
            fundamental=fund_data,
            technical=tech_analysis,
            news=news_data,
        )

    risk_out, err_status, err_msg, attempts = _run_with_retries(_compute_risk)
    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    if risk_out is None:
        out = _validate_agent_output(
            {
                "agent_name": "risk",
                "status": err_status or "failed",
                "data": None,
                "sources": [],
                "limitations": [f"Risk analysis {err_status}: {err_msg}"],
                "error_message": err_msg,
                "attempts": attempts,
                "duration_ms": elapsed_ms,
                "generated_at": _now(),
            }
        )
        return {
            "risk_result": out,
            "conflicts": [],
            "missing_flags": [f"Risk agent {err_status}: {err_msg}"],
            "errors": [f"risk: {err_msg}"] if err_msg else [],
        }

    data = risk_out.model_dump(mode="json")
    status = "ok" if risk_out.risk_level != "unknown" else "unavailable"
    out = _validate_agent_output(
        {
            "agent_name": "risk",
            "status": status,
            "data": data,
            "sources": [],
            "limitations": list(risk_out.limitations),
            "error_message": None if status == "ok" else "Insufficient data for risk scoring.",
            "attempts": attempts,
            "duration_ms": elapsed_ms,
            "generated_at": _now(),
        }
    )
    return {
        "risk_result": out,
        "conflicts": data.get("conflicts") or [],
        "missing_flags": list(risk_out.missing_or_outdated),
        "errors": [],
    }


def _validate_and_summarize(state: ResearchState) -> dict:
    results = [
        state.get("fundamental_result"),
        state.get("technical_result"),
        state.get("news_result"),
        state.get("risk_result"),
    ]
    valid_count = 0
    validation_errors: list[str] = []
    for res in results:
        if not res:
            continue
        try:
            AgentOutput.model_validate(res)
        except ValidationError as exc:
            validation_errors.append(str(exc))
        if res.get("status") == "ok":
            valid_count += 1

    task_status = "Completed" if valid_count > 0 else "Failed"
    return {
        "task_status": task_status,
        "errors": validation_errors,
    }


def build_research_graph():
    graph = StateGraph(ResearchState)
    graph.add_node("run_fundamental", _fundamental_node)
    graph.add_node("run_technical", _technical_node)
    graph.add_node("run_news", _news_node)
    graph.add_node("run_risk", _risk_node)
    graph.add_node("validate_and_summarize", _validate_and_summarize)

    # Fan out independent agents in parallel
    graph.add_edge(START, "run_fundamental")
    graph.add_edge(START, "run_technical")
    graph.add_edge(START, "run_news")

    # Fan in to risk agent so it receives all three outputs
    graph.add_edge("run_fundamental", "run_risk")
    graph.add_edge("run_technical", "run_risk")
    graph.add_edge("run_news", "run_risk")

    graph.add_edge("run_risk", "validate_and_summarize")
    graph.add_edge("validate_and_summarize", END)
    return graph.compile()


research_graph = build_research_graph()


def _persist_sources(db: Session, task: ResearchTask, sources: list[dict]) -> None:
    seen: set[tuple[str, str]] = set()
    for src in sources:
        title = (src.get("title") or "")[:300]
        if not title:
            continue
        source_type = (src.get("source_type") or "unknown")[:50]
        dedup_key = (source_type, title)
        if dedup_key in seen:
            continue
        seen.add(dedup_key)

        retrieved_raw = src.get("retrieved_at")
        if isinstance(retrieved_raw, str):
            try:
                retrieved_at = datetime.fromisoformat(retrieved_raw.replace("Z", "+00:00"))
            except ValueError:
                retrieved_at = _now()
        elif isinstance(retrieved_raw, datetime):
            retrieved_at = retrieved_raw
        else:
            retrieved_at = _now()

        pub_raw = src.get("published_at")
        published_at = None
        if isinstance(pub_raw, str) and pub_raw:
            try:
                published_at = datetime.fromisoformat(pub_raw.replace("Z", "+00:00"))
            except ValueError:
                published_at = None
        elif isinstance(pub_raw, datetime):
            published_at = pub_raw

        digest = hashlib.sha256(
            json.dumps(src, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()

        db.add(
            SourceDocument(
                task_id=task.task_id,
                user_id=task.user_id,
                source_type=source_type,
                title=title,
                source_url=(src.get("source_url") or "")[:500] or None,
                published_at=published_at,
                retrieved_at=retrieved_at,
                content_hash=digest,
            )
        )


def execute_research_task(
    db: Session,
    task: ResearchTask,
    simulate_mode: str = "none",
) -> ResearchTask:
    task.status = "Processing"
    db.commit()

    initial_state: ResearchState = {
        "task_id": task.task_id,
        "user_id": task.user_id,
        "ticker": task.ticker,
        "market": task.market,
        "period": task.requested_period,
        "simulate_mode": simulate_mode,
        "fundamental_result": None,
        "technical_result": None,
        "news_result": None,
        "risk_result": None,
        "conflicts": [],
        "missing_flags": [],
        "errors": [],
        "task_status": "Processing",
    }

    final_state = research_graph.invoke(initial_state)

    agent_outputs = [
        final_state.get("fundamental_result"),
        final_state.get("technical_result"),
        final_state.get("news_result"),
        final_state.get("risk_result"),
    ]

    all_sources: list[dict] = []
    for out in agent_outputs:
        if not out:
            continue
        db.add(
            AgentResult(
                task_id=task.task_id,
                agent_name=out["agent_name"],
                status=out["status"],
                output_json=out,
                error_message=out.get("error_message"),
            )
        )
        all_sources.extend(out.get("sources") or [])

    _persist_sources(db, task, all_sources)

    task.status = final_state.get("task_status") or "Failed"
    task.completed_at = _now()
    db.commit()
    db.refresh(task)
    generate_and_persist_report(db, task)
    return task
