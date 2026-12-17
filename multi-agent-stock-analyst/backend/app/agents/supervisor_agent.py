import math
import numbers
import operator
import re
import time
from datetime import datetime, timezone
from typing import Annotated, Dict, List, Optional, TypedDict

import yfinance as yf
from fastapi import APIRouter, Depends, HTTPException
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from app.auth import get_current_user
from app.market_utils import resolve_ticker
from app.agents.technical_analysis_agent import technical_agent, make_json_safe
from app.agents.fundamental_agent import fundamental_agent
from app.agents.news_sentiment_analysis import news_agent
from app.agents.risk_analysis_agent import risk_agent

router = APIRouter(
    prefix="/supervisor",
    tags=["Supervisor Agent"]
)

# ---------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------

DEFAULT_MAX_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 1.0           # wait grows with each attempt
GRAPH_RECURSION_LIMIT = 100

SUPPORTED_MARKETS = ["NSE", "BSE", "NYSE", "NASDAQ"]
MARKET_SUFFIX = {"NSE": ".NS", "BSE": ".BO", "NYSE": "", "NASDAQ": ""}

# Execution order. Risk runs last because it summarizes the others.
AGENT_ORDER = ["fundamental", "technical", "news", "risk"]

AGENT_LABELS = {
    "fundamental": "Fundamental Analysis Agent",
    "technical": "Technical Analysis Agent",
    "news": "News and Sentiment Agent",
    "risk": "Risk Analysis Agent",
}

AGENT_DESCRIPTIONS = {
    "fundamental": "Analyze financial performance and profit outlook",
    "technical": "Calculate technical indicators and price trend",
    "news": "Retrieve recent news and classify sentiment",
    "risk": "Assess volatility, drawdown, risks and scenarios",
}

# Words in the request that signal which analyses are wanted
TOPIC_KEYWORDS = {
    "fundamental": [
        "fundamental", "financial", "profit", "revenue", "earnings",
        "balance sheet", "debt", "margin", "roe", "performance",
        "profitability",
    ],
    "technical": [
        "technical", "indicator", "rsi", "macd", "trend", "moving average",
        "chart", "momentum", "price action", "sma", "ema",
    ],
    "news": [
        "news", "sentiment", "announcement", "headline", "press release",
    ],
    "risk": [
        "risk", "volatility", "drawdown", "downside", "scenario",
    ],
}

FULL_ANALYSIS_WORDS = [
    "full", "complete", "comprehensive", "everything", "all analyses",
    "end to end", "end-to-end", "detailed report",
]

# Capitalized words that are not company names or tickers
NOT_A_NAME = {
    "analyze", "analyse", "analysis", "provide", "show", "give", "run",
    "generate", "please", "the", "stock", "share", "shares", "company",
    "research", "review", "check", "evaluate", "assess", "report", "with",
    "and", "its", "recent", "latest", "i", "need", "want", "can", "you",
    "tell", "me", "about", "for", "on", "of", "a", "an", "in", "fundamental",
    "technical", "news", "risk", "market", "financial", "performance",
    "indicators", "detailed", "complete", "full", "include", "including",
    "it", "this", "that", "them", "these", "those", "something", "anything",
    "one", "some", "my", "our", "your", "his", "her", "their", "any", "all",
    "is", "are", "be", "to", "how", "what", "which", "up", "out",
}

NOT_A_TICKER = {
    "NSE", "BSE", "NYSE", "NASDAQ", "AI", "RSI", "MACD", "SMA", "EMA", "ROE",
    "ROA", "EPS", "PE", "IPO", "CEO", "CFO", "USD", "INR", "AND", "THE",
    "FOR", "WITH", "NEWS", "STOCK", "RISK", "ALL", "ANY", "ANALYZE",
    "ANALYSE", "ANALYSIS", "PROVIDE", "SHOW", "GIVE", "RUN", "GENERATE",
    "PLEASE", "RESEARCH", "REVIEW", "CHECK", "EVALUATE", "ASSESS", "REPORT",
    "FUNDAMENTAL", "TECHNICAL", "FINANCIAL", "MARKET", "SHARE", "SHARES",
    "COMPANY", "RECENT", "LATEST", "FULL", "COMPLETE",
}

TERMINAL_STATUSES = {"completed", "unavailable"}

# Why two disagreeing findings can both be valid
CONFLICT_CONTEXT = {
    frozenset(["Technical analysis", "Fundamental analysis"]): (
        "Fundamental analysis judges financial health from annual results, "
        "while technical analysis reads recent price movement. They look at "
        "different things and different time horizons, so both can be right "
        "at the same time."
    ),
    frozenset(["Technical analysis", "News sentiment"]): (
        "Technical indicators come from past prices, while news sentiment "
        "reflects the latest headlines. The market may not have priced the "
        "news in yet, or may have already reacted to it."
    ),
    frozenset(["Fundamental analysis", "News sentiment"]): (
        "Fundamental data is annual and can lag behind recent events, "
        "while news shows what has happened most recently."
    ),
}


# ---------------------------------------------------------
# SHARED WORKFLOW STATE
# ---------------------------------------------------------

class SupervisorState(TypedDict, total=False):
    request: str
    inputs: dict
    understanding: dict
    plan: List[dict]
    tasks: Dict[str, dict]
    current_task: Optional[str]
    signals: dict
    conflicts: List[dict]
    agreement: str
    report: Optional[dict]
    status: str
    message: str
    started_at: float
    # Every node appends to the log; "add" merges the lists
    log: Annotated[List[dict], operator.add]


def _event(message, level="info", task=None):
    return {
        "time": datetime.now(timezone.utc).isoformat(),
        "level": level,
        "task": task,
        "message": message,
    }


def _is_number(value):
    return (
        isinstance(value, numbers.Real)
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


# ---------------------------------------------------------
# NODE 1: REQUEST ANALYZER
# ---------------------------------------------------------

def _extract_market(text, default):
    lowered = text.lower()

    for market in SUPPORTED_MARKETS:
        if re.search(rf"\b{market.lower()}\b", lowered):
            return market

    return default


def _extract_symbol(text):
    for token in re.findall(r"\b[A-Z][A-Z0-9&\-]{1,14}\b", text):
        if token not in NOT_A_TICKER:
            return token

    return None


def _extract_company_name(text):
    # Consecutive capitalized words, e.g. "Tata Motors"
    words = re.findall(r"[A-Za-z][A-Za-z0-9&.\-]*", text)
    name = []

    for word in words:
        if word[0].isupper() and word.lower() not in NOT_A_NAME:
            name.append(word)
        elif name:
            break

    if name and len(" ".join(name)) >= 2:
        return " ".join(name)

    # Lowercase request such as "analyze infosys stock"
    match = re.search(
        r"(?:analy[sz]e|research|review|evaluate|assess)\s+(?:the\s+)?"
        r"([a-z0-9&.\-]+(?:\s+[a-z0-9&.\-]+)?)",
        text.lower(),
    )

    if match:
        candidate = [
            w for w in match.group(1).split() if w not in NOT_A_NAME
        ]
        if candidate:
            return " ".join(candidate)

    return None


def _symbol_from_name(name, market):
    """Looks a company name up on Yahoo Finance. Returns a symbol or None."""
    try:
        quotes = yf.Search(name, max_results=8).quotes or []
    except Exception as e:
        print("Supervisor: symbol lookup failed:", str(e))
        return None

    suffix = MARKET_SUFFIX.get(market, "")

    for quote in quotes:
        symbol = quote.get("symbol") or ""

        if quote.get("quoteType") not in (None, "EQUITY"):
            continue

        if suffix:
            if symbol.upper().endswith(suffix):
                return symbol[: -len(suffix)]
        elif "." not in symbol:
            return symbol

    return None


def analyze_request(state: SupervisorState):
    text = state["request"].strip()
    inputs = state.get("inputs", {})

    notes = []

    market = (inputs.get("market") or "").upper() or None

    if market not in SUPPORTED_MARKETS:
        market = _extract_market(text, "NSE")

    # ----- Which company? -----
    ticker = (inputs.get("ticker") or "").strip().upper() or None
    ticker_source = "provided by the user" if ticker else None
    company_hint = inputs.get("company") or None

    if not ticker:
        symbol = _extract_symbol(text)

        if symbol:
            ticker = symbol
            ticker_source = "symbol found in the request"

    if not ticker:
        name = _extract_company_name(text)

        if name:
            company_hint = company_hint or name
            looked_up = _symbol_from_name(name, market)

            if looked_up:
                ticker = looked_up.upper()
                ticker_source = f"looked up from the name '{name}'"
                notes.append(
                    f"Matched '{name}' to symbol {ticker} on {market}. "
                    "Please check it is the right company."
                )

    if not ticker:
        return {
            "status": "needs_input",
            "message": (
                "I could not tell which stock you mean. Please enter the "
                "ticker symbol (for example INFY or TCS) and the exchange."
            ),
            "understanding": {
                "ticker": None,
                "market": market,
                "required_agents": [],
                "detected_topics": [],
                "notes": notes,
            },
            "log": [_event("Request needs clarification: no stock found.",
                           "warning")],
        }

    # ----- Which analyses? -----
    lowered = text.lower()

    detected = [
        agent for agent in AGENT_ORDER
        if any(word in lowered for word in TOPIC_KEYWORDS[agent])
    ]

    full_requested = any(word in lowered for word in FULL_ANALYSIS_WORDS)

    if full_requested or not detected:
        required = list(AGENT_ORDER)
        notes.append(
            "No specific analysis was singled out, so all analyses were "
            "planned." if not full_requested else
            "A full analysis was requested, so all analyses were planned."
        )
    else:
        required = [a for a in AGENT_ORDER if a in detected]

    understanding = {
        "ticker": ticker,
        "market": market,
        "company_hint": company_hint,
        "ticker_source": ticker_source,
        "detected_topics": detected,
        "required_agents": required,
        "notes": notes,
    }

    return {
        "understanding": understanding,
        "status": "planning",
        "log": [_event(
            f"Understood request: {ticker} on {market}; analyses: "
            f"{', '.join(required)}."
        )],
    }


def route_after_request(state: SupervisorState):
    return "end" if state.get("status") == "needs_input" else "plan"


# ---------------------------------------------------------
# NODE 2: TASK PLANNER
# ---------------------------------------------------------

def plan_tasks(state: SupervisorState):
    understanding = state["understanding"]
    required = understanding["required_agents"]
    max_attempts = state.get("inputs", {}).get(
        "max_attempts", DEFAULT_MAX_ATTEMPTS
    )

    tasks = {}
    plan = []
    step = 1

    for agent in required:
        depends_on = (
            [a for a in required if a != "risk"] if agent == "risk" else []
        )

        tasks[agent] = {
            "agent": agent,
            "label": AGENT_LABELS[agent],
            "description": AGENT_DESCRIPTIONS[agent],
            "status": "pending",
            "attempts": 0,
            "max_attempts": max_attempts,
            "depends_on": depends_on,
            "result": None,
            "error": None,
            "retryable": True,
            "failure_type": None,
            "reason": None,
            "errors": [],
            "warnings": [],
            "duration_seconds": 0.0,
        }

        plan.append({
            "step": step,
            "task": AGENT_DESCRIPTIONS[agent],
            "assigned_to": AGENT_LABELS[agent],
        })
        step += 1

    for text, owner in [
        ("Validate every agent output", "Supervisor"),
        ("Identify conflicting findings", "Supervisor"),
        ("Generate the research report", "Supervisor (report builder)"),
    ]:
        plan.append({"step": step, "task": text, "assigned_to": owner})
        step += 1

    return {
        "tasks": tasks,
        "plan": plan,
        "status": "running",
        "log": [_event(f"Created a plan with {len(plan)} steps.")],
    }


# ---------------------------------------------------------
# NODE 3: AGENT DISPATCHER
# ---------------------------------------------------------

def dispatch(state: SupervisorState):
    tasks = state["tasks"]

    for agent in AGENT_ORDER:
        task = tasks.get(agent)

        if not task or task["status"] != "pending":
            continue

        if all(tasks[d]["status"] in TERMINAL_STATUSES
               for d in task["depends_on"]):
            return {
                "current_task": agent,
                "log": [_event(
                    f"Assigned task to {task['label']}.", task=agent
                )],
            }

    return {"current_task": None}


def route_after_dispatch(state: SupervisorState):
    return "execute" if state.get("current_task") else "conflicts"


# ---------------------------------------------------------
# NODE 4: AGENT RUNNERS (one function per specialist agent)
# ---------------------------------------------------------

def run_technical(u):
    return technical_agent.analyze(u["ticker"], "1y", u["market"])


def run_news(u):
    return news_agent.analyze(u["ticker"], u["market"], 15)


def run_risk(u):
    return risk_agent.analyze(
        u["ticker"], u["market"], "1y", u.get("company_hint")
    )


def run_fundamental(u):
    yahoo_ticker = resolve_ticker(u["ticker"], u["market"])

    try:
        info = yf.Ticker(yahoo_ticker).info or {}
    except Exception:
        info = {}

    company = risk_agent.resolve_company(
        u["ticker"], info, u.get("company_hint")
    )

    if not company:
        if not info:
            # Probably a temporary Yahoo problem, so this can be retried
            raise RuntimeError(
                "Company details could not be fetched from Yahoo Finance."
            )

        raise ValueError(
            f"'{u['ticker']}' was not found in the fundamental dataset."
        )

    return fundamental_agent.analyze_company(company)


# To add another agent later (for example Market Research), write a
# run_<name>(u) function, a validate_<name>(result) function, and register
# them in AGENT_RUNNERS, VALIDATORS, AGENT_LABELS, AGENT_DESCRIPTIONS,
# TOPIC_KEYWORDS and AGENT_ORDER.
AGENT_RUNNERS = {
    "fundamental": run_fundamental,
    "technical": run_technical,
    "news": run_news,
    "risk": run_risk,
}


def execute_task(state: SupervisorState):
    agent = state["current_task"]
    tasks = dict(state["tasks"])
    task = dict(tasks[agent])

    # Wait a little longer before every retry
    if task["attempts"] > 0:
        time.sleep(RETRY_DELAY_SECONDS * task["attempts"])

    task["attempts"] += 1
    task["status"] = "running"
    task["error"] = None
    task["result"] = None

    started = time.perf_counter()

    try:
        task["result"] = AGENT_RUNNERS[agent](state["understanding"])
    except Exception as e:
        task["error"] = f"{type(e).__name__}: {e}"

        # Bad input or missing data will not fix itself, so do not retry
        task["retryable"] = not isinstance(e, (ValueError, KeyError, TypeError))

    task["duration_seconds"] = round(
        task["duration_seconds"] + (time.perf_counter() - started), 2
    )

    tasks[agent] = task

    return {
        "tasks": tasks,
        "log": [_event(
            f"{task['label']} attempt {task['attempts']}/"
            f"{task['max_attempts']} "
            f"{'raised an error' if task['error'] else 'returned output'}.",
            "warning" if task["error"] else "info",
            task=agent,
        )],
    }


# ---------------------------------------------------------
# NODE 5: OUTPUT VALIDATOR
# ---------------------------------------------------------

def _check(errors, condition, message):
    if not condition:
        errors.append(message)


def validate_fundamental(result):
    errors, warnings = [], []

    if not isinstance(result, dict):
        return {"errors": ["Output is not a dictionary."],
                "warnings": [], "incomplete": False}

    for key in ("company", "financial_year", "decline_probability",
                "no_decline_probability", "model_name", "financial_metrics"):
        if result.get(key) is None:
            errors.append(f"Missing field '{key}'.")

    if errors:
        return {"errors": errors, "warnings": warnings, "incomplete": False}

    decline = result["decline_probability"]
    no_decline = result["no_decline_probability"]

    _check(errors, _is_number(decline) and 0 <= decline <= 100,
           "decline_probability must be a number between 0 and 100.")
    _check(errors, _is_number(no_decline) and 0 <= no_decline <= 100,
           "no_decline_probability must be a number between 0 and 100.")

    if not errors:
        _check(errors, abs(decline + no_decline - 100) <= 1,
               "The two probabilities do not add up to 100%.")

    year = result["financial_year"]
    _check(errors, _is_number(year) and 1990 <= year
           <= datetime.now().year + 1,
           "financial_year is not a valid year.")

    metrics = result["financial_metrics"]

    if not isinstance(metrics, dict) or not metrics:
        errors.append("financial_metrics is empty.")
    else:
        missing = [k for k, v in metrics.items() if v is None]

        if missing:
            warnings.append(
                "Some financial metrics are missing: " + ", ".join(missing)
            )

    return {"errors": errors, "warnings": warnings, "incomplete": False}


def validate_technical(result):
    errors, warnings = [], []

    if not isinstance(result, dict):
        return {"errors": ["Output is not a dictionary."],
                "warnings": [], "incomplete": False}

    for key in ("latest_price", "indicators", "trend"):
        if result.get(key) is None:
            errors.append(f"Missing field '{key}'.")

    if errors:
        return {"errors": errors, "warnings": warnings, "incomplete": False}

    _check(errors, _is_number(result["latest_price"])
           and result["latest_price"] > 0,
           "latest_price must be a positive number.")

    indicators = result["indicators"]

    if not isinstance(indicators, dict):
        errors.append("indicators must be a dictionary.")
    else:
        rsi = indicators.get("rsi")

        if _is_number(rsi):
            _check(errors, 0 <= rsi <= 100, "RSI must be between 0 and 100.")

        missing = [
            k for k in ("sma_20", "sma_50", "rsi", "macd")
            if not _is_number(indicators.get(k))
        ]

        if missing:
            warnings.append(
                "Some indicators have no value: " + ", ".join(missing)
            )

    if result["trend"] not in ("Uptrend", "Downtrend", "Sideways"):
        warnings.append(f"Unexpected trend value: {result['trend']}.")

    if not result.get("chart_data"):
        warnings.append("No chart data was returned.")

    return {"errors": errors, "warnings": warnings, "incomplete": False}


def validate_news(result):
    errors, warnings = [], []

    if not isinstance(result, dict):
        return {"errors": ["Output is not a dictionary."],
                "warnings": [], "incomplete": False}

    articles = result.get("articles")
    overall = result.get("overall")

    if not isinstance(articles, list) or not isinstance(overall, dict):
        return {"errors": ["Missing 'articles' or 'overall' fields."],
                "warnings": [], "incomplete": False}

    # An empty result usually means retrieval failed, so treat it as
    # incomplete (retryable) instead of reporting "no news".
    if not articles:
        return {
            "errors": [],
            "warnings": ["No news articles were retrieved."],
            "incomplete": True,
        }

    valid_sentiments = {"Positive", "Negative", "Neutral"}

    bad = [
        a for a in articles
        if not a.get("title") or a.get("sentiment") not in valid_sentiments
    ]

    if len(bad) > len(articles) / 2:
        errors.append("Most articles are missing a title or sentiment.")
    elif bad:
        warnings.append(f"{len(bad)} article(s) are missing a title or sentiment.")

    counted = (
        overall.get("positive", 0)
        + overall.get("negative", 0)
        + overall.get("neutral", 0)
    )

    _check(errors, counted == len(articles),
           "Sentiment counts do not match the number of articles.")

    no_link = sum(1 for a in articles if not a.get("url"))
    no_date = sum(1 for a in articles if not a.get("published_at"))

    if no_link:
        warnings.append(f"{no_link} article(s) have no source link.")

    if no_date:
        warnings.append(f"{no_date} article(s) have no publication date.")

    return {"errors": errors, "warnings": warnings, "incomplete": False}


def validate_risk(result):
    errors, warnings = [], []

    if not isinstance(result, dict):
        return {"errors": ["Output is not a dictionary."],
                "warnings": [], "incomplete": False}

    for key in ("risk_rating", "volatility", "drawdown", "scenarios",
                "summary"):
        if result.get(key) is None:
            errors.append(f"Missing field '{key}'.")

    if errors:
        return {"errors": errors, "warnings": warnings, "incomplete": False}

    score = result["risk_rating"].get("score")

    _check(errors, _is_number(score) and 0 <= score <= 100,
           "Risk score must be between 0 and 100.")

    volatility = result["volatility"].get("annualized_volatility")

    _check(errors, _is_number(volatility) and volatility >= 0,
           "Volatility must be a non-negative number.")

    drawdown = result["drawdown"].get("max_drawdown")

    _check(errors, _is_number(drawdown) and -100 <= drawdown <= 0,
           "Maximum drawdown must be between -100 and 0.")

    _check(errors, isinstance(result["scenarios"], list)
           and len(result["scenarios"]) >= 3,
           "Fewer than three scenarios were returned.")

    return {"errors": errors, "warnings": warnings, "incomplete": False}


VALIDATORS = {
    "fundamental": validate_fundamental,
    "technical": validate_technical,
    "news": validate_news,
    "risk": validate_risk,
}


def validate_output(state: SupervisorState):
    agent = state["current_task"]
    tasks = dict(state["tasks"])
    task = dict(tasks[agent])

    if task["error"]:
        errors = [task["error"]]
        warnings = []
        failure_type = "error"
        retryable = task["retryable"]

    else:
        verdict = VALIDATORS[agent](task["result"])
        errors = verdict["errors"]
        warnings = verdict["warnings"]

        if errors:
            failure_type, retryable = "invalid", True
        elif verdict["incomplete"]:
            failure_type, retryable = "incomplete", True
        else:
            failure_type, retryable = None, True

    task["errors"] = errors
    task["warnings"] = warnings

    if failure_type is None:
        task["status"] = "completed"
        task["failure_type"] = None
        task["reason"] = None
        message = f"{task['label']} output passed validation."
        level = "info"

    elif retryable and task["attempts"] < task["max_attempts"]:
        task["status"] = "retrying"
        task["failure_type"] = failure_type
        message = (
            f"{task['label']} output was {failure_type}; retrying "
            f"({task['attempts']}/{task['max_attempts']} attempts used)."
        )
        level = "warning"

    else:
        # Out of retries (or not retryable): mark unavailable.
        # The result is dropped so nothing unverified reaches the report.
        detail = "; ".join(errors or warnings) or "no usable output"

        task["status"] = "unavailable"
        task["failure_type"] = failure_type
        task["result"] = None
        task["reason"] = (
            f"Not retried because the problem cannot be fixed by retrying: "
            f"{detail}"
            if not retryable else
            f"Failed after {task['attempts']} attempt(s): {detail}"
        )
        message = f"{task['label']} marked unavailable. {task['reason']}"
        level = "error"

    tasks[agent] = task

    return {"tasks": tasks, "log": [_event(message, level, task=agent)]}


def route_after_validation(state: SupervisorState):
    task = state["tasks"][state["current_task"]]
    return "retry" if task["status"] == "retrying" else "next"


# ---------------------------------------------------------
# NODE 6: CONFLICT DETECTOR
# ---------------------------------------------------------

def detect_conflicts(state: SupervisorState):
    tasks = state["tasks"]

    results = {
        agent: task["result"]
        for agent, task in tasks.items()
        if task["status"] == "completed"
    }

    signals = {}
    technical_info = None

    # The same signal rules as the Risk Agent, so both always agree
    if "technical" in results:
        technical_info = risk_agent.technical_signal(results["technical"])
        signals["technical"] = technical_info

    if "fundamental" in results:
        signals["fundamental"] = risk_agent.fundamental_signal(
            results["fundamental"]
        )

    if "news" in results and results["news"]["articles"]:
        signals["news"] = risk_agent.news_signal(results["news"])

    conflicts, agreement = risk_agent.detect_conflicts(
        signals, technical_info, results.get("news")
    )

    for conflict in conflicts:
        key = frozenset(conflict["agents"])

        conflict["context"] = CONFLICT_CONTEXT.get(
            key,
            "These findings come from the same source and are shown "
            "together so the mixed picture stays visible."
        )
        conflict["resolution"] = (
            "Both findings are kept in the report. Neither is discarded."
        )

    return {
        "signals": signals,
        "conflicts": conflicts,
        "agreement": agreement,
        "log": [_event(
            f"Conflict check finished: {len(conflicts)} conflict(s), "
            f"agreement is '{agreement}'."
        )],
    }


def route_after_conflicts(state: SupervisorState):
    any_done = any(
        t["status"] == "completed" for t in state["tasks"].values()
    )
    return "report" if any_done else "failed"


# ---------------------------------------------------------
# NODE 7: REPORT TRIGGER AND REPORT BUILDER
# ---------------------------------------------------------
# This builder only arranges what the agents actually returned. It never
# adds text that is not backed by an agent output. A dedicated Report
# Generation Agent can replace build_report() later.

def _without(data, keys):
    return {k: v for k, v in data.items() if k not in keys}


def build_report(state: SupervisorState):
    tasks = state["tasks"]
    understanding = state["understanding"]

    done = {
        agent: task["result"]
        for agent, task in tasks.items()
        if task["status"] == "completed"
    }

    fundamental = done.get("fundamental")
    technical = done.get("technical")
    news = done.get("news")
    risk = done.get("risk")

    def section(agent, data):
        if agent not in tasks:
            return {"status": "not_requested"}

        task = tasks[agent]

        if task["status"] == "completed":
            return {"status": "completed", "warnings": task["warnings"],
                    "data": data}

        return {"status": "unavailable", "reason": task["reason"]}

    # ----- Company overview (only from data that exists) -----
    overview = {
        "ticker": understanding["ticker"],
        "market": understanding["market"],
        "company": (
            (fundamental or {}).get("company")
            or (risk or {}).get("company")
            or understanding.get("company_hint")
        ),
        "sector": ((risk or {}).get("sector") or {}).get("sector"),
        "industry": ((risk or {}).get("sector") or {}).get("industry"),
        "latest_price": (
            (technical or {}).get("latest_price")
            or (risk or {}).get("latest_price")
        ),
    }

    # ----- Section data -----
    fundamental_data = fundamental

    technical_data = (
        _without(technical, {"chart_data", "success"}) if technical else None
    )

    news_data = None

    if news:
        news_data = {
            "overall": news["overall"],
            "summary": news["summary"],
            "key_events": [
                {
                    "title": a["title"],
                    "event": a["primary_event"],
                    "sentiment": a["sentiment"],
                    "source": a["source"],
                    "url": a["url"],
                    "published_at": a["published_at"],
                    "why_it_matters": a["why_it_matters"],
                    "uncertain": a["uncertain"],
                }
                for a in news["key_events"][:5]
            ],
            "headlines": [
                {
                    "title": a["title"],
                    "sentiment": a["sentiment"],
                    "source": a["source"],
                    "url": a["url"],
                    "published_at": a["published_at"],
                    "uncertain": a["uncertain"],
                }
                for a in news["articles"][:8]
            ],
            "official_announcement_count": len(
                news["official_announcements"]
            ),
            "conflicts": news["conflicts"],
        }

    risk_data = None

    if risk:
        risk_data = {
            "risk_rating": risk["risk_rating"],
            "reliability": risk["reliability"],
            "volatility": risk["volatility"],
            "drawdown": _without(risk["drawdown"], {"series"}),
            "market_risks": risk["market_risks"],
            "financial_risks": risk["financial_risks"],
            "news_risks": risk["news_risks"],
            "sector": risk["sector"],
            "data_quality": risk["data_quality"],
            "scenarios": risk["scenarios"],
            "uncertainty": risk["uncertainty"],
        }

    # ----- Key findings (plain sentences from the agent outputs) -----
    findings = []

    if fundamental:
        findings.append(
            f"Fundamental: {fundamental['model_name']} estimates a "
            f"{fundamental['decline_probability']:.1f}% probability of profit "
            f"decline (financial year {fundamental['financial_year']})."
        )

    if technical:
        indicators = technical["indicators"]
        findings.append(
            f"Technical: trend is {technical['trend']}, RSI is "
            f"{indicators.get('rsi_status')} and MACD is "
            f"{indicators.get('macd_status')}."
        )

    if news:
        findings.append(f"News: {news['summary']}")

    if risk:
        findings.append(f"Risk: {risk['summary']}")

    for conflict in state.get("conflicts", []):
        if conflict["severity"] in ("High", "Medium"):
            findings.append(f"Disagreement: {conflict['message']}")

    unavailable = [
        {"section": t["label"], "reason": t["reason"]}
        for t in tasks.values() if t["status"] == "unavailable"
    ]

    for item in unavailable:
        findings.append(
            f"Not available: {item['section']} ({item['reason']})"
        )

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "request": state["request"],
        "company_overview": overview,
        "key_findings": findings,
        "fundamental_analysis": section("fundamental", fundamental_data),
        "technical_analysis": section("technical", technical_data),
        "market_insights": {
            "status": "not_configured",
            "reason": (
                "No Market Research Agent is connected to the supervisor "
                "yet, so no market insights are included."
            ),
        },
        "recent_news": section("news", news_data),
        "risk_analysis": section("risk", risk_data),
        "agent_agreement": state.get("agreement"),
        "conflicts": state.get("conflicts", []),
        "unavailable_sections": unavailable,
        "disclaimer": (
            "This report is generated automatically from the available "
            "agent outputs for research and learning. It is not investment "
            "advice. Sections marked unavailable were not filled in."
        ),
    }


def generate_report(state: SupervisorState):
    tasks = state["tasks"]

    all_done = all(t["status"] == "completed" for t in tasks.values())

    return {
        "report": build_report(state),
        "status": "complete" if all_done else "partial",
        "message": (
            "All requested analyses completed."
            if all_done else
            "Report generated, but some analyses are unavailable. They are "
            "marked in the report and nothing was invented to fill the gaps."
        ),
        "log": [_event("Report generation triggered and finished.")],
    }


def finalize_failure(state: SupervisorState):
    return {
        "report": None,
        "status": "failed",
        "message": (
            "None of the requested analyses could be completed, so no "
            "report was generated. See the task details for the reasons."
        ),
        "log": [_event("All analyses failed; no report generated.", "error")],
    }


# ---------------------------------------------------------
# BUILD THE LANGGRAPH WORKFLOW
# ---------------------------------------------------------

def build_graph():
    graph = StateGraph(SupervisorState)

    graph.add_node("analyze_request", analyze_request)
    graph.add_node("plan_tasks", plan_tasks)
    graph.add_node("dispatch", dispatch)
    graph.add_node("execute_task", execute_task)
    graph.add_node("validate_output", validate_output)
    graph.add_node("detect_conflicts", detect_conflicts)
    graph.add_node("generate_report", generate_report)
    graph.add_node("finalize_failure", finalize_failure)

    graph.add_edge(START, "analyze_request")

    graph.add_conditional_edges(
        "analyze_request",
        route_after_request,
        {"plan": "plan_tasks", "end": END},
    )

    graph.add_edge("plan_tasks", "dispatch")

    graph.add_conditional_edges(
        "dispatch",
        route_after_dispatch,
        {"execute": "execute_task", "conflicts": "detect_conflicts"},
    )

    graph.add_edge("execute_task", "validate_output")

    graph.add_conditional_edges(
        "validate_output",
        route_after_validation,
        {"retry": "execute_task", "next": "dispatch"},
    )

    graph.add_conditional_edges(
        "detect_conflicts",
        route_after_conflicts,
        {"report": "generate_report", "failed": "finalize_failure"},
    )

    graph.add_edge("generate_report", END)
    graph.add_edge("finalize_failure", END)

    return graph.compile()


supervisor_graph = build_graph()


# ---------------------------------------------------------
# RUN THE WORKFLOW
# ---------------------------------------------------------

def run_supervisor(request, ticker=None, market=None, company=None,
                   max_attempts=DEFAULT_MAX_ATTEMPTS):
    started = time.perf_counter()

    final_state = supervisor_graph.invoke(
        {
            "request": request,
            "inputs": {
                "ticker": ticker,
                "market": market,
                "company": company,
                "max_attempts": max_attempts,
            },
            "log": [_event("Supervisor received the research request.")],
        },
        config={"recursion_limit": GRAPH_RECURSION_LIMIT},
    )

    # Task results are only returned inside the report, to keep the
    # response small. Here we return each task's status and notes.
    task_view = {
        agent: {
            key: task[key]
            for key in ("label", "description", "status", "attempts",
                        "max_attempts", "duration_seconds", "failure_type",
                        "reason", "errors", "warnings")
        }
        for agent, task in final_state.get("tasks", {}).items()
    }

    return make_json_safe({
        "status": final_state.get("status"),
        "message": final_state.get("message"),
        "request": request,
        "understanding": final_state.get("understanding"),
        "plan": final_state.get("plan", []),
        "tasks": task_view,
        "conflicts": final_state.get("conflicts", []),
        "agreement": final_state.get("agreement"),
        "report": final_state.get("report"),
        "trace": final_state.get("log", []),
        "elapsed_seconds": round(time.perf_counter() - started, 2),
    })


# ---------------------------------------------------------
# FASTAPI ENDPOINT
# ---------------------------------------------------------

class SupervisorRequest(BaseModel):
    request: str = Field(..., min_length=3, max_length=1000)
    ticker: Optional[str] = Field(None, max_length=20)
    market: Optional[str] = Field(None, max_length=10)
    company: Optional[str] = Field(None, max_length=120)
    max_attempts: int = Field(DEFAULT_MAX_ATTEMPTS, ge=1, le=5)


@router.post("/analyze")
def supervised_analysis(
    body: SupervisorRequest,
    current_user=Depends(get_current_user)
):
    try:
        return run_supervisor(
            request=body.request,
            ticker=body.ticker,
            market=body.market,
            company=body.company,
            max_attempts=body.max_attempts,
        )

    except HTTPException:
        raise

    except Exception as e:
        print("Supervisor Error:", str(e))

        raise HTTPException(
            status_code=500,
            detail="The supervisor could not complete the research workflow."
        )