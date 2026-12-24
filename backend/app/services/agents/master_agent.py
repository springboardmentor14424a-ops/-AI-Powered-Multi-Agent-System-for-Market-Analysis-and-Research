"""
Master Multi-Agent Synthesis Service.
Delegates orchestration to the LangGraph Supervisor Agent (StateGraph)
to coordinate Fundamental, Technical, News & Sentiment, and Risk agents.
"""

from typing import Optional
from app.schemas.agent_schemas import MultiAgentSummaryResponse
from app.services.agents.supervisor_agent import run_langgraph_supervisor


def run_full_multi_agent_analysis(
    symbol: str,
    research_request: Optional[str] = None,
    max_retries: int = 2,
) -> MultiAgentSummaryResponse:
    """
    Executes the LangGraph Supervisor StateGraph across all four specialized agents.
    """
    return run_langgraph_supervisor(
        symbol=symbol,
        research_request=research_request,
        max_retries=max_retries,
    )
