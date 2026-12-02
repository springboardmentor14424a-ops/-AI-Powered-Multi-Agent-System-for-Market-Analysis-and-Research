from typing import TypedDict
from langgraph.graph import StateGraph, END
from app.fundamental_agent import analyze_fundamentals
from app.technical_agent import analyze_technical
from app.news_agent import analyze_news
from app.risk_agent import analyze_risk


# Shared state between all agents
class ResearchState(TypedDict):
    symbol: str
    fundamental_result: dict
    technical_result: dict
    news_result: dict
    risk_result: dict
    final_report: dict


# Fundamental Analysis Node
def fundamental_node(state: ResearchState):
    result = analyze_fundamentals(state["symbol"])
    return {"fundamental_result": result}


# Technical Analysis Node
def technical_node(state: ResearchState):
    result = analyze_technical(state["symbol"])
    return {"technical_result": result}


# News Analysis Node
def news_node(state: ResearchState):
    result = analyze_news(state["symbol"])
    return {"news_result": result}


# Risk Analysis Node
def risk_node(state: ResearchState):
    result = analyze_risk(state["symbol"])
    return {"risk_result": result}


# Supervisor Node
def supervisor_node(state: ResearchState):

    report = {
        "symbol": state["symbol"],
        "fundamental_analysis": state["fundamental_result"],
        "technical_analysis": state["technical_result"],
        "news_analysis": state["news_result"],
        "risk_analysis": state["risk_result"]
    }

    return {"final_report": report}


# Build LangGraph workflow
workflow = StateGraph(ResearchState)

workflow.add_node("fundamental", fundamental_node)
workflow.add_node("technical", technical_node)
workflow.add_node("news", news_node)
workflow.add_node("risk", risk_node)
workflow.add_node("supervisor", supervisor_node)

# Execution flow
workflow.set_entry_point("fundamental")

workflow.add_edge("fundamental", "technical")
workflow.add_edge("technical", "news")
workflow.add_edge("news", "risk")
workflow.add_edge("risk", "supervisor")
workflow.add_edge("supervisor", END)

# Compile graph
research_graph = workflow.compile()


# Main research function
def run_full_research(symbol: str):

    initial_state = {
        "symbol": symbol,
        "fundamental_result": {},
        "technical_result": {},
        "news_result": {},
        "risk_result": {},
        "final_report": {}
    }

    result = research_graph.invoke(initial_state)

    return result["final_report"]