import time
from datetime import datetime, timezone
from typing import TypedDict

from langgraph.graph import StateGraph, END

from app.fundamental_agent import analyze_fundamentals
from app.technical_agent import analyze_technical
from app.news_agent import analyze_news
from app.risk_agent import analyze_risk


# ==================================================
# 1. Shared State
# ==================================================

class ResearchState(TypedDict):
    symbol: str
    fundamental_result: dict
    technical_result: dict
    news_result: dict
    risk_result: dict
    final_report: dict


# ==================================================
# 2. Safe Agent Execution with Retry Mechanism
# ==================================================

MAX_AGENT_RETRIES = 2
RETRY_DELAY_SECONDS = 1


def execute_agent(
    agent_function,
    symbol,
    max_retries=MAX_AGENT_RETRIES
):

    attempts = 0
    start_time = time.perf_counter()
    started_at = datetime.now(timezone.utc).isoformat()
    last_error = None

    while attempts <= max_retries:

        attempts += 1

        try:
            result = agent_function(symbol)

            if not isinstance(result, dict):
                last_error = (
                    "Invalid agent response. "
                    "Expected a dictionary."
                )

            elif result.get("error"):
                last_error = str(result["error"])

            else:
                result["_execution"] = {
                    "status": "Completed",
                    "attempts": attempts,
                    "started_at": started_at,
                    "finished_at": (
                        datetime.now(timezone.utc).isoformat()
                    ),
                    "duration_seconds": round(
                        time.perf_counter() - start_time, 2
                    )
                }

                return result

        except Exception as exc:

            last_error = (
                f"{type(exc).__name__}: {exc}"
            )

        if attempts <= max_retries:
            time.sleep(RETRY_DELAY_SECONDS)

    return {
        "error": last_error or "Agent failed after retries.",
        "_execution": {
            "status": "Failed",
            "attempts": attempts,
            "started_at": started_at,
            "finished_at": (
                datetime.now(timezone.utc).isoformat()
            ),
            "duration_seconds": round(
                time.perf_counter() - start_time, 2
            )
        }
    }


# ==================================================
# 3. Fundamental Analysis Node
# ==================================================

def fundamental_node(state: ResearchState):

    result = execute_agent(
        analyze_fundamentals,
        state["symbol"]
    )

    return {
        "fundamental_result": result
    }


# ==================================================
# 4. Technical Analysis Node
# ==================================================

def technical_node(state: ResearchState):

    result = execute_agent(
        analyze_technical,
        state["symbol"]
    )

    return {
        "technical_result": result
    }


# ==================================================
# 5. News Analysis Node
# ==================================================

def news_node(state: ResearchState):

    result = execute_agent(
        analyze_news,
        state["symbol"]
    )

    return {
        "news_result": result
    }


# ==================================================
# 6. Risk Analysis Node
# ==================================================

def risk_node(state: ResearchState):

    result = execute_agent(
        analyze_risk,
        state["symbol"]
    )

    return {
        "risk_result": result
    }


# ==================================================
# 7. Supervisor Analysis Node
# ==================================================

def supervisor_node(state: ResearchState):

    symbol = state["symbol"]

    # ----------------------------------------------
    # A. Safely Retrieve Agent Results
    # ----------------------------------------------

    fundamental = state.get("fundamental_result")
    technical = state.get("technical_result")
    news = state.get("news_result")
    risk = state.get("risk_result")

    fundamental = (
        fundamental if isinstance(fundamental, dict) else {}
    )

    technical = (
        technical if isinstance(technical, dict) else {}
    )

    news = (
        news if isinstance(news, dict) else {}
    )

    risk = (
        risk if isinstance(risk, dict) else {}
    )

    agent_results = {
        "fundamental": fundamental,
        "technical": technical,
        "news": news,
        "risk": risk
    }

    # ----------------------------------------------
    # B. Required Fields for Each Agent
    # ----------------------------------------------

    required_fields = {

        "fundamental": (
            "data",
            "financial_assessment"
        ),

        "technical": (
            "overall_signal",
            "trend",
            "rsi"
        ),

        "news": (
            "overall_sentiment",
            "total_articles"
        ),

        "risk": (
            "risk_level",
            "annualized_volatility",
            "maximum_drawdown"
        )
    }

    # ----------------------------------------------
    # C. Validate Agent Data
    # ----------------------------------------------

    def has_usable_value(value):

        if value is None:
            return False

        if isinstance(value, str):

            return value.strip().lower() not in {
                "",
                "unavailable",
                "n/a",
                "none",
                "null"
            }

        if isinstance(value, dict):

            return any(
                has_usable_value(v)
                for v in value.values()
            )

        if isinstance(value, (list, tuple)):

            return any(
                has_usable_value(item)
                for item in value
            )

        return True

    # ----------------------------------------------
    # D. Determine Agent Execution Status
    # ----------------------------------------------

    agent_status = {}

    for name, result in agent_results.items():

        if (
            not isinstance(result, dict)
            or "error" in result
        ):

            agent_status[name] = "Failed"
            continue

        expected_fields = required_fields[name]

        available_fields = sum(
            1
            for field in expected_fields
            if (
                field in result
                and has_usable_value(result[field])
            )
        )

        if available_fields == len(expected_fields):

            agent_status[name] = "Completed"

        elif available_fields > 0:

            agent_status[name] = "Partially Completed"

        else:

            agent_status[name] = "Failed"

    completed_agents = sum(
        status == "Completed"
        for status in agent_status.values()
    )

    partially_completed_agents = sum(
        status == "Partially Completed"
        for status in agent_status.values()
    )

    failed_agents = sum(
        status == "Failed"
        for status in agent_status.values()
    )

    total_agents = len(agent_results)

    # ----------------------------------------------
    # E. Detect Missing Agent Data
    # ----------------------------------------------

    missing_data = {}

    for name, result in agent_results.items():

        expected_fields = required_fields[name]

        if (
            not isinstance(result, dict)
            or "error" in result
        ):

            missing_data[name] = list(expected_fields)
            continue

        missing_fields = [
            field
            for field in expected_fields
            if (
                field not in result
                or not has_usable_value(result[field])
            )
        ]

        missing_data[name] = missing_fields

    # ----------------------------------------------
    # F. Extract Fundamental Findings
    # ----------------------------------------------

    fundamental_data = fundamental.get("data", {})

    if not isinstance(fundamental_data, dict):
        fundamental_data = {}

    financial_assessment = fundamental.get(
        "financial_assessment", {}
    )

    if not isinstance(financial_assessment, dict):
        financial_assessment = {}

    fundamental_health = financial_assessment.get(
        "financial_health",
        "Unavailable"
    )

    fundamental_score = financial_assessment.get(
        "score"
    )

    maximum_score = financial_assessment.get(
        "maximum_score"
    )

    company_name = fundamental_data.get(
        "company_name",
        symbol
    )

    current_price = fundamental_data.get(
        "current_price"
    )

    # ----------------------------------------------
    # G. Extract Technical Findings
    # ----------------------------------------------

    technical_signal = technical.get(
        "overall_signal",
        "Unavailable"
    )

    technical_trend = technical.get(
        "trend",
        "Unavailable"
    )

    technical_rsi = technical.get("rsi")

    technical_explanation = technical.get(
        "signal_explanation",
        ""
    )

    # ----------------------------------------------
    # H. Extract News Findings
    # ----------------------------------------------

    news_sentiment = news.get(
        "overall_sentiment",
        "Unavailable"
    )

    total_news = news.get(
        "total_articles",
        0
    )

    try:
        total_news = int(total_news or 0)
    except (ValueError, TypeError):
        total_news = 0

    rejected_news = news.get(
        "rejected_unrelated_articles",
        0
    )

    conflicting_reports = news.get(
        "conflicting_reports",
        False
    )

    # ----------------------------------------------
    # I. Extract Risk Findings
    # ----------------------------------------------

    risk_level = risk.get(
        "risk_level",
        "Unavailable"
    )

    annualized_volatility = risk.get(
        "annualized_volatility"
    )

    maximum_drawdown = risk.get(
        "maximum_drawdown"
    )

    risk_summary = risk.get(
        "risk_summary",
        ""
    )

    try:
        drawdown_value = float(maximum_drawdown)
    except (ValueError, TypeError):
        drawdown_value = None

    # ----------------------------------------------
    # J. Detect Cross-Agent Conflicts
    # ----------------------------------------------

    cross_agent_conflicts = []

    fundamental_status = str(
        fundamental_health
    ).lower()

    technical_signal_status = str(
        technical_signal
    ).lower()

    technical_trend_status = str(
        technical_trend
    ).lower()

    news_sentiment_status = str(
        news_sentiment
    ).lower()

    # Fundamental vs Technical

    if fundamental_status == "strong" and (
        technical_signal_status == "sell"
        or technical_trend_status == "bearish"
    ):

        cross_agent_conflicts.append(
            "Fundamental analysis indicates strong financial health, "
            "but technical analysis indicates a bearish market direction."
        )

    elif fundamental_status == "weak" and (
        technical_signal_status == "buy"
        or technical_trend_status == "bullish"
    ):

        cross_agent_conflicts.append(
            "Fundamental analysis indicates weak financial health, "
            "but technical analysis indicates a bullish market direction."
        )

    # News vs Technical

    if news_sentiment_status == "negative" and (
        technical_signal_status == "buy"
        or technical_trend_status == "bullish"
    ):

        cross_agent_conflicts.append(
            "News sentiment is negative, while technical indicators "
            "show a bullish market direction."
        )

    elif news_sentiment_status == "positive" and (
        technical_signal_status == "sell"
        or technical_trend_status == "bearish"
    ):

        cross_agent_conflicts.append(
            "News sentiment is positive, while technical indicators "
            "show a bearish market direction."
        )

    conflict_detected = len(cross_agent_conflicts) > 0

    # ----------------------------------------------
    # K. Build Research Findings
    # ----------------------------------------------

    strengths = []
    concerns = []
    research_warnings = []

    if conflict_detected:
        research_warnings.extend(cross_agent_conflicts)

    if fundamental_health == "Strong":

        strengths.append(
            "Strong fundamental financial health."
        )

    elif fundamental_health == "Moderate":

        strengths.append(
            "Moderate fundamental financial health."
        )

    elif fundamental_health == "Weak":

        concerns.append(
            "Weak fundamental financial health."
        )

    if (
        fundamental_score is not None
        and maximum_score is not None
    ):

        strengths.append(
            f"Fundamental score: {fundamental_score}/"
            f"{maximum_score}."
        )

    if technical_signal == "Buy":

        strengths.append(
            "Technical indicators show a bullish trading signal."
        )

    elif technical_signal == "Sell":

        concerns.append(
            "Technical indicators show a bearish trading signal."
        )

    elif technical_signal == "Hold":

        concerns.append(
            "Technical indicators suggest a neutral or holding signal."
        )

    if technical_trend == "Bullish":

        strengths.append(
            "The observed technical price trend is bullish."
        )

    elif technical_trend == "Bearish":

        concerns.append(
            "The observed technical price trend is bearish."
        )

    if news_sentiment == "Positive" and total_news > 0:

        strengths.append(
            "Available company-related news has positive sentiment."
        )

    elif news_sentiment == "Negative" and total_news > 0:

        concerns.append(
            "Available company-related news has negative sentiment."
        )

    if total_news < 3:

        research_warnings.append(
            "Limited company-related news is available. "
            "News sentiment may not represent the overall market view."
        )

    if conflicting_reports:

        research_warnings.append(
            "Both positive and negative news reports were detected."
        )

    if risk_level == "High":

        concerns.append(
            "High historical investment risk was detected."
        )

    elif risk_level == "Low":

        strengths.append(
            "Historical risk level is relatively low."
        )

    elif risk_level == "Medium":

        concerns.append(
            "Medium historical risk should be considered."
        )

    if (
        drawdown_value is not None
        and drawdown_value >= 30
    ):

        research_warnings.append(
            f"Historical maximum drawdown is {drawdown_value}%, "
            "indicating substantial past price declines."
        )

    # ----------------------------------------------
    # L. Calculate Weighted Research Score
    # ----------------------------------------------

    earned_points = 0
    available_weight = 0

    research_score_breakdown = {}

    # Fundamental: 3 Points

    health = str(
        fundamental_health
    ).strip().lower()

    fundamental_scores = {
        "strong": 3,
        "moderate": 2,
        "weak": 0
    }

    if health in fundamental_scores:

        points = fundamental_scores[health]

        earned_points += points
        available_weight += 3

        research_score_breakdown["fundamental"] = {
            "earned": points,
            "maximum": 3
        }

    else:

        research_score_breakdown["fundamental"] = None

    # Technical: 3 Points

    signal = str(
        technical_signal
    ).strip().lower()

    technical_scores = {
        "buy": 3,
        "hold": 2,
        "sell": 0
    }

    if signal in technical_scores:

        points = technical_scores[signal]

        earned_points += points
        available_weight += 3

        research_score_breakdown["technical"] = {
            "earned": points,
            "maximum": 3
        }

    else:

        research_score_breakdown["technical"] = None

    # News: 2 Points

    sentiment = str(
        news_sentiment
    ).strip().lower()

    news_scores = {
        "positive": 2,
        "neutral": 1,
        "negative": 0
    }

    if (
        total_news > 0
        and sentiment in news_scores
    ):

        points = news_scores[sentiment]

        earned_points += points
        available_weight += 2

        research_score_breakdown["news"] = {
            "earned": points,
            "maximum": 2
        }

    else:

        research_score_breakdown["news"] = None

    # Risk: 2 Points

    risk_status = str(
        risk_level
    ).strip().lower()

    risk_scores = {
        "low": 2,
        "medium": 1,
        "moderate": 1,
        "high": 0
    }

    if risk_status in risk_scores:

        points = risk_scores[risk_status]

        earned_points += points
        available_weight += 2

        research_score_breakdown["risk"] = {
            "earned": points,
            "maximum": 2
        }

    else:

        research_score_breakdown["risk"] = None

    # Normalize score to 10 points

    research_score = (
        round(
            (earned_points / available_weight) * 10
        )
        if available_weight > 0
        else 0
    )

    research_score_coverage = round(
        (available_weight / 10) * 100,
        2
    )

    # ----------------------------------------------
    # M. Determine Overall Assessment
    # ----------------------------------------------

    if completed_agents == 0 or available_weight == 0:

        overall_assessment = "Insufficient Data"

    elif completed_agents < total_agents:

        overall_assessment = "Partial Research"

    elif research_score >= 8:

        overall_assessment = "Positive"

    elif research_score >= 6:

        overall_assessment = "Cautiously Positive"

    elif research_score >= 5:

        overall_assessment = "Mixed"

    elif research_score >= 3:

        overall_assessment = "Cautiously Negative"

    else:

        overall_assessment = "Negative"
    # ----------------------------------------------
# N. Build Executive Summary
# ----------------------------------------------

    summary_parts = [
        f"Research report for {company_name} ({symbol})."
    ]

    # AGENT FINDINGS
    summary_parts.append(
        "AGENT FINDINGS:"
    )

    if fundamental_health != "Unavailable":
        summary_parts.append(
            f"Fundamental Agent: Financial health is "
            f"{fundamental_health}."
        )

    if  technical_signal != "Unavailable":
        summary_parts.append(
            f"Technical Agent: The technical signal is "
            f"{technical_signal}, with a "
            f"{str(technical_trend).lower()} trend."
        )

    if news_sentiment != "Unavailable":
        summary_parts.append(
            f"News Agent: Sentiment is {news_sentiment}, "
            f"based on {total_news} relevant articles."
        )

    if risk_level != "Unavailable":
        summary_parts.append(
            f"Risk Agent: Historical risk level is {risk_level}."
        )

    # AI INTERPRETATION
    summary_parts.append(
        "AI OVERALL INTERPRETATION:"
    )

    summary_parts.append(
        f"The consolidated research assessment is "
        f"{overall_assessment}."
    )

    summary_parts.append(
        "This assessment combines the available findings "
        "from the four research agents. It is an AI-generated "
        "interpretation and not a guarantee of future stock performance."
    )

    executive_summary = " ".join(summary_parts)
    

    # ----------------------------------------------
    # O. Collect Execution Metadata
    # ----------------------------------------------

    agent_execution = {}

    for name, result in agent_results.items():

        execution = result.get("_execution", {})

        agent_execution[name] = (
            execution if isinstance(execution, dict) else {}
        )

    # ----------------------------------------------
    # P. Build Final Research Report
    # ----------------------------------------------

    report = {

        "symbol": symbol,

        "company_name": company_name,

        "overall_assessment": overall_assessment,

        "research_score": research_score,

        "research_score_breakdown": (
            research_score_breakdown
        ),

        "research_score_coverage": (
            research_score_coverage
        ),

        "executive_summary": executive_summary,

        "agent_status": agent_status,

        "agent_execution": agent_execution,

        "missing_data": missing_data,

        "partially_completed_agents": (
            partially_completed_agents
        ),

        "failed_agents": failed_agents,

        "completed_agents": completed_agents,

        "total_agents": total_agents,

        "fundamental_findings": {

            "financial_health": fundamental_health,

            "score": fundamental_score,

            "maximum_score": maximum_score,

            "current_price": current_price
        },

        "technical_findings": {

            "signal": technical_signal,

            "trend": technical_trend,

            "rsi": technical_rsi,

            "explanation": technical_explanation
        },

        "news_findings": {

            "sentiment": news_sentiment,

            "relevant_articles": total_news,

            "rejected_unrelated_articles": rejected_news,

            "conflicting_reports": conflicting_reports
        },

        "risk_findings": {

            "risk_level": risk_level,

            "annualized_volatility": annualized_volatility,

            "maximum_drawdown": maximum_drawdown,

            "summary": risk_summary
        },

        "strengths": strengths,

        "concerns": concerns,

        "research_warnings": research_warnings,

        "conflict_detected": conflict_detected,

        "cross_agent_conflicts": cross_agent_conflicts,

        "fundamental_analysis": fundamental,

        "technical_analysis": technical,
        "news_analysis": news,

"news_source_transparency": {
    "provider": news.get("data_provider", "Unavailable"),
    "source": news.get("news_source", "Unavailable"),
    "retrieved_at": news.get("news_retrieved_at", "Unavailable"),
    "articles_with_source_links": sum(
        1 for article in news.get("articles", [])
        if article.get("source_available", False)
    ),
    "total_articles": len(news.get("articles", []))
},

"risk_analysis": risk,
        

        "disclaimer": (
            "This report is based on historical and retrieved data. "
            "It is for research and educational purposes only and "
            "does not constitute investment advice. "
            "Research assessments are rule-based and should not "
            "be treated as guaranteed predictions."
        )
    }

    return {
        "final_report": report
    }


# ==================================================
# 8. Build LangGraph Workflow
# ==================================================

workflow = StateGraph(ResearchState)

workflow.add_node(
    "fundamental",
    fundamental_node
)

workflow.add_node(
    "technical",
    technical_node
)

workflow.add_node(
    "news",
    news_node
)

workflow.add_node(
    "risk",
    risk_node
)

workflow.add_node(
    "supervisor",
    supervisor_node
)


# ==================================================
# 9. Define Execution Flow
# ==================================================

workflow.set_entry_point("fundamental")

workflow.add_edge("fundamental", "technical")

workflow.add_edge("technical", "news")

workflow.add_edge("news", "risk")

workflow.add_edge("risk", "supervisor")

workflow.add_edge("supervisor", END)


# ==================================================
# 10. Compile Workflow
# ==================================================

research_graph = workflow.compile()


# ==================================================
# 11. Main Research Function
# ==================================================

def run_full_research(symbol: str):

    initial_state = {

        "symbol": symbol.upper(),

        "fundamental_result": {},

        "technical_result": {},

        "news_result": {},

        "risk_result": {},

        "final_report": {}
    }

    result = research_graph.invoke(initial_state)

    return result["final_report"]