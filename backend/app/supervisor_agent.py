from typing import TypedDict
from langgraph.graph import StateGraph, END

from app.fundamental_agent import analyze_fundamentals
from app.technical_agent import analyze_technical
from app.news_agent import analyze_news
from app.risk_agent import analyze_risk


# 1. Shared State
class ResearchState(TypedDict):
    symbol: str
    fundamental_result: dict
    technical_result: dict
    news_result: dict
    risk_result: dict
    final_report: dict


# 2. Safe Agent Execution
def execute_agent(agent_function, symbol):

    try:
        result = agent_function(symbol)

        if not isinstance(result, dict):
            return {"error": "Invalid agent response"}

        return result

    except Exception as e:
        return {"error": str(e)}


# 3. Fundamental Analysis Node
def fundamental_node(state: ResearchState):

    result = execute_agent(
        analyze_fundamentals,
        state["symbol"]
    )

    return {"fundamental_result": result}


# 4. Technical Analysis Node
def technical_node(state: ResearchState):

    result = execute_agent(
        analyze_technical,
        state["symbol"]
    )

    return {"technical_result": result}


# 5. News Analysis Node
def news_node(state: ResearchState):

    result = execute_agent(
        analyze_news,
        state["symbol"]
    )

    return {"news_result": result}


# 6. Risk Analysis Node
def risk_node(state: ResearchState):

    result = execute_agent(
        analyze_risk,
        state["symbol"]
    )

    return {"risk_result": result}


# 7. Supervisor Analysis Node
def supervisor_node(state: ResearchState):

    fundamental = state["fundamental_result"]
    technical = state["technical_result"]
    news = state["news_result"]
    risk = state["risk_result"]

    agent_results = {
        "fundamental": fundamental,
        "technical": technical,
        "news": news,
        "risk": risk
    }

    # ------------------------------------------------
    # A. Check Agent Status
    # ------------------------------------------------

    agent_status = {}

    for name, result in agent_results.items():

        if not isinstance(result, dict) or "error" in result:
            agent_status[name] = "Failed"
        else:
            agent_status[name] = "Completed"

    completed_agents = sum(
        status == "Completed"
        for status in agent_status.values()
    )

    total_agents = len(agent_results)

    # ------------------------------------------------
    # B. Extract Fundamental Findings
    # ------------------------------------------------

    fundamental_data = fundamental.get("data", {})

    financial_assessment = fundamental.get(
        "financial_assessment", {}
    )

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
        "company_name", state["symbol"]
    )

    current_price = fundamental_data.get(
        "current_price"
    )

    # ------------------------------------------------
    # C. Extract Technical Findings
    # ------------------------------------------------

    technical_signal = technical.get(
        "overall_signal", "Unavailable"
    )

    technical_trend = technical.get(
        "trend", "Unavailable"
    )

    technical_rsi = technical.get("rsi")

    technical_explanation = technical.get(
        "signal_explanation", ""
    )

    # ------------------------------------------------
    # D. Extract News Findings
    # ------------------------------------------------

    news_sentiment = news.get(
        "overall_sentiment", "Unavailable"
    )

    total_news = news.get("total_articles", 0)

    rejected_news = news.get(
        "rejected_unrelated_articles", 0
    )

    conflicting_reports = news.get(
        "conflicting_reports", False
    )

    # ------------------------------------------------
    # E. Extract Risk Findings
    # ------------------------------------------------

    risk_level = risk.get(
        "risk_level", "Unavailable"
    )

    annualized_volatility = risk.get(
        "annualized_volatility"
    )

    maximum_drawdown = risk.get(
        "maximum_drawdown"
    )

    risk_summary = risk.get(
        "risk_summary", ""
    )

    # ------------------------------------------------
    # F. Build Research Findings
    # ------------------------------------------------

    strengths = []
    concerns = []
    research_warnings = []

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

    if fundamental_score is not None and maximum_score is not None:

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

    if maximum_drawdown is not None and maximum_drawdown >= 30:

        research_warnings.append(
            f"Historical maximum drawdown is {maximum_drawdown}%, "
            "indicating substantial past price declines."
        )

    # ------------------------------------------------
    # G. Calculate Overall Assessment
    # ------------------------------------------------

    # Only directional indicators are scored.
    # Risk is reported separately as a caution.

    research_score = 0

    if fundamental_health == "Strong":
        research_score += 2

    elif fundamental_health == "Moderate":
        research_score += 1

    elif fundamental_health == "Weak":
        research_score -= 2

    if technical_signal == "Buy":
        research_score += 2

    elif technical_signal == "Sell":
        research_score -= 2

    if news_sentiment == "Positive" and total_news > 0:
        research_score += 1

    elif news_sentiment == "Negative" and total_news > 0:
        research_score -= 1

    # Do not give a directional assessment if
    # fundamental and technical research are both unavailable.

    core_research_available = (
        fundamental_health != "Unavailable"
        or technical_signal != "Unavailable"
    )

    if completed_agents == 0:

        overall_assessment = "Insufficient Data"

    elif completed_agents < total_agents:

        overall_assessment = "Partial Research"

    elif not core_research_available:

        overall_assessment = "Insufficient Data"

    elif research_score >= 3:

        overall_assessment = "Positive"

    elif research_score >= 1:

        overall_assessment = "Cautiously Positive"

    elif research_score == 0:

        overall_assessment = "Mixed"

    elif research_score >= -2:

        overall_assessment = "Cautiously Negative"

    else:

        overall_assessment = "Negative"

    # ------------------------------------------------
    # H. Build Executive Summary
    # ------------------------------------------------

    summary_parts = [
        f"Research report for {company_name} ({state['symbol']})."
    ]

    if fundamental_health != "Unavailable":

        summary_parts.append(
            f"Fundamental financial health is {fundamental_health}."
        )

    if technical_signal != "Unavailable":

        summary_parts.append(
            f"Technical analysis indicates {technical_signal} "
            f"with a {technical_trend.lower()} trend."
        )

    if news_sentiment != "Unavailable":

        summary_parts.append(
            f"News sentiment is {news_sentiment}, "
            f"based on {total_news} relevant articles."
        )

    if risk_level != "Unavailable":

        summary_parts.append(
            f"Historical risk level is {risk_level}."
        )

    summary_parts.append(
        f"Overall research assessment: {overall_assessment}."
    )

    executive_summary = " ".join(summary_parts)

    # ------------------------------------------------
    # I. Build Final Research Report
    # ------------------------------------------------

    report = {

        "symbol": state["symbol"],

        "company_name": company_name,

        "overall_assessment": overall_assessment,

        "research_score": research_score,

        "executive_summary": executive_summary,

        "agent_status": agent_status,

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

        "fundamental_analysis": fundamental,

        "technical_analysis": technical,

        "news_analysis": news,

        "risk_analysis": risk,

        "disclaimer": (
            "This report is based on historical and retrieved data. "
            "It is for research and educational purposes only and "
            "does not constitute investment advice. "
            "Research assessments are rule-based and should not "
            "be treated as guaranteed predictions."
        )
    }

    return {"final_report": report}


# 8. Build LangGraph Workflow
workflow = StateGraph(ResearchState)

workflow.add_node("fundamental", fundamental_node)
workflow.add_node("technical", technical_node)
workflow.add_node("news", news_node)
workflow.add_node("risk", risk_node)
workflow.add_node("supervisor", supervisor_node)


# 9. Define Execution Flow
workflow.set_entry_point("fundamental")

workflow.add_edge("fundamental", "technical")
workflow.add_edge("technical", "news")
workflow.add_edge("news", "risk")
workflow.add_edge("risk", "supervisor")
workflow.add_edge("supervisor", END)


# 10. Compile Workflow
research_graph = workflow.compile()


# 11. Main Research Function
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