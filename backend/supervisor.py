"""Module 7: Supervisor Agent (LangGraph).

The Supervisor is the manager of the other agents. It plans the steps, runs the
agents one by one, checks each result, retries a failed step a limited number of
times, marks what stays unavailable (it never invents data), looks for conflicting
findings and finally builds the report.
"""
import re
import time
from datetime import datetime, timezone
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

import fundamental_analysis
import marketdata
import news_analysis
import risk_analysis
import technical_analysis

MAX_RETRIES = 2  # a failed step is tried again at most 2 more times
WAIT_SECONDS = 1  # short pause before a retry

AGENT_LABELS = {
    "technical": "Technical Analysis Agent",
    "fundamental": "Fundamental Analysis Agent",
    "news": "News and Sentiment Agent",
    "risk": "Risk Analysis Agent",
}

# Words that tell the Supervisor which agent the question is about
FOCUS_WORDS = {
    "fundamental": ["profit", "revenue", "debt", "margin", "valuation"],
    "technical": ["price", "trend", "technical", "rsi", "macd"],
    "news": ["news", "sentiment", "announcement"],
    "risk": ["risk", "volatil", "drawdown"],
}


class ResearchState(TypedDict):
    ticker: str
    market: str
    question: str        # what the user typed
    plan: list           # the agents to run, in order
    step: int            # which agent of the plan is running now
    results: dict        # agent name -> its result
    status: dict         # agent name -> "ok" or "unavailable"
    errors: dict         # agent name -> why it failed
    attempts: dict       # agent name -> how many times it was tried
    last_ok: bool        # did the latest attempt give a valid result?
    conflicts: list
    log: list            # what the Supervisor did, step by step
    report: dict


def _log(state, text):
    return state["log"] + [text]


# ---- The work each agent does, and the check that its result is valid ----
def _run_technical(symbol):
    return technical_analysis.run_technical_agent(symbol, "1y")


def _run_fundamental(symbol):
    financials = marketdata.get_financials(symbol)
    return fundamental_analysis.run_fundamental_agent(financials, symbol)


def _run_news(symbol):
    return news_analysis.run_news_agent(symbol)


def _run_risk(symbol):
    return risk_analysis.run_risk_agent(symbol)


RUNNERS = {
    "technical": _run_technical,
    "fundamental": _run_fundamental,
    "news": _run_news,
    "risk": _run_risk,
}

# A result is valid only if it holds the key that proves the agent really worked
VALIDATORS = {
    "technical": lambda r: r.get("status") == "ok" and "indicators" in r,
    "fundamental": lambda r: "data_quality_status" in r,
    "news": lambda r: "overall_sentiment" in r,
    "risk": lambda r: "drawdown" in r and "volatility" in r,
}


# ---- The steps (boxes) of the graph ----
def understand_and_plan(state: ResearchState):
    symbol = marketdata.normalize_ticker(state["ticker"], state["market"])
    question = state["question"].lower()
    focus = [agent for agent, words in FOCUS_WORDS.items()
             if any(re.search(r"\b" + word, question) for word in words)]
    # All four agents still run; the ones the user asked about go first
    plan = focus + [agent for agent in AGENT_LABELS if agent not in focus]
    asked = ", ".join(AGENT_LABELS[a] for a in focus) or "a complete analysis"
    names = ", ".join(AGENT_LABELS[a] for a in plan)
    return {
        "ticker": symbol,
        "plan": plan,
        "step": 0,
        "log": _log(state, f"Understood the request: research {symbol}, focus on {asked}. Plan: {names}."),
    }


def run_agent(state: ResearchState):
    name = state["plan"][state["step"]]
    attempts = dict(state["attempts"])
    attempts[name] = attempts.get(name, 0) + 1
    if attempts[name] > 1:
        time.sleep(WAIT_SECONDS)

    results, errors = dict(state["results"]), dict(state["errors"])
    try:
        result = RUNNERS[name](state["ticker"]) or {}
        error = result.get("error") if isinstance(result, dict) else None
    except Exception as exc:
        result, error = {}, str(exc)

    if error:
        errors[name] = error
    results[name] = result
    return {
        "attempts": attempts,
        "results": results,
        "errors": errors,
        "log": _log(state, f"{AGENT_LABELS[name]}: attempt {attempts[name]} finished."),
    }


def validate(state: ResearchState):
    name = state["plan"][state["step"]]
    result = state["results"].get(name, {})
    ok = isinstance(result, dict) and VALIDATORS[name](result)
    return {
        "last_ok": ok,
        "log": _log(state, f"{AGENT_LABELS[name]}: result is {'valid' if ok else 'NOT valid'}."),
    }


def decide_after_validation(state: ResearchState):
    name = state["plan"][state["step"]]
    if state["last_ok"]:
        return "accept"
    if state["attempts"].get(name, 0) <= MAX_RETRIES:
        return "retry"
    return "give_up"


def accept_step(state: ResearchState):
    name = state["plan"][state["step"]]
    status = dict(state["status"])
    status[name] = "ok"
    return {"status": status, "step": state["step"] + 1}


def give_up_step(state: ResearchState):
    name = state["plan"][state["step"]]
    status = dict(state["status"])
    status[name] = "unavailable"
    reason = state["errors"].get(name, "The result was incomplete.")
    return {
        "status": status,
        "step": state["step"] + 1,
        "log": _log(state, f"{AGENT_LABELS[name]} marked UNAVAILABLE after retries ({reason}). Nothing was invented."),
    }


def more_steps(state: ResearchState):
    return "next_agent" if state["step"] < len(state["plan"]) else "conflicts"


def find_conflicts(state: ResearchState):
    risk = state["results"].get("risk", {})
    if state["status"].get("risk") == "ok":
        conflicts = [c for c in risk.get("conflicting_findings", []) if not c.startswith("No conflicts")]
        note = "Checked the agents' results for conflicts."
    else:
        conflicts = []
        note = "Conflict check skipped because the Risk Agent was unavailable."
    return {"conflicts": conflicts, "log": _log(state, note)}


def _company_overview(symbol):
    """Module 8: basic company facts from Yahoo Finance. Never invents anything."""
    try:
        profile = marketdata.get_profile(symbol)
        return {
            "status": "ok",
            "kind": "Fact",
            "profile": profile,
            "source": {
                "name": marketdata.SOURCE_NAME,
                "url": f"https://finance.yahoo.com/quote/{symbol}/profile",
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
            },
        }
    except Exception as exc:
        return {"status": "unavailable", "kind": "Fact", "reason": str(exc)}


def build_report(state: ResearchState):
    sections = {}
    for name in state["plan"]:
        ok = state["status"].get(name) == "ok"
        sections[name] = {
            "agent": AGENT_LABELS[name],
            "status": "ok" if ok else "unavailable",
            "attempts": state["attempts"].get(name, 0),
            "reason": None if ok else state["errors"].get(name, "Incomplete result"),
            "result": state["results"].get(name) if ok else None,
        }

    done = sum(1 for s in sections.values() if s["status"] == "ok")
    if done == len(sections):
        overall = "Completed"
    elif done == 0:
        overall = "Failed"
    else:
        overall = "Completed with gaps"

    overview = _company_overview(state["ticker"])

    report = {
        "ticker": state["ticker"],
        "overall_status": overall,
        "company_overview": overview,
        "sections": sections,
        "conflicting_findings": state["conflicts"],
        "unavailable_agents": [AGENT_LABELS[n] for n, s in sections.items() if s["status"] != "ok"],
        "note": "Unavailable parts are shown as unavailable. No information was invented to fill gaps.",
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    return {
        "report": report,
        "log": _log(state, f"Company overview: {overview['status']}. Report generated. Overall status: {overall}."),
    }


# ---- Join the boxes into the graph ----
def build_graph():
    graph = StateGraph(ResearchState)
    graph.add_node("plan", understand_and_plan)
    graph.add_node("run_agent", run_agent)
    graph.add_node("validate", validate)
    graph.add_node("accept", accept_step)
    graph.add_node("give_up", give_up_step)
    graph.add_node("conflicts", find_conflicts)
    graph.add_node("report", build_report)

    graph.add_edge(START, "plan")
    graph.add_edge("plan", "run_agent")
    graph.add_edge("run_agent", "validate")
    graph.add_conditional_edges(
        "validate", decide_after_validation,
        {"accept": "accept", "retry": "run_agent", "give_up": "give_up"},
    )
    for finished in ("accept", "give_up"):
        graph.add_conditional_edges(
            finished, more_steps, {"next_agent": "run_agent", "conflicts": "conflicts"}
        )
    graph.add_edge("conflicts", "report")
    graph.add_edge("report", END)
    return graph.compile()


_GRAPH = build_graph()


def _snapshot(state):
    """What each agent is doing right now, for the live progress list."""
    rows = []
    for i, name in enumerate(state.get("plan", [])):
        status = state["status"].get(name)
        if status:
            now = "Completed" if status == "ok" else "Incomplete"
        else:
            now = "Running" if i == state["step"] else "Waiting"
        rows.append({"agent": AGENT_LABELS[name], "state": now})
    return rows


def run_supervisor(ticker: str, market: str = "", question: str = "", on_progress=None) -> dict[str, Any]:
    start: ResearchState = {
        "ticker": ticker, "market": market, "question": question, "plan": [], "step": 0,
        "results": {}, "status": {}, "errors": {}, "attempts": {}, "last_ok": False,
        "conflicts": [], "log": [], "report": {},
    }
    final = start
    for final in _GRAPH.stream(start, {"recursion_limit": 60}, stream_mode="values"):
        if on_progress:
            on_progress(_snapshot(final))
    return {"report": final["report"], "log": final["log"]}
