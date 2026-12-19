"""Multi-agent analysis orchestrated by the LangGraph Supervisor Agent."""
from .supervisor import AnalysisError, run_supervised_analysis


def run_analysis(task, on_progress=None) -> str:
    report, _orchestration = run_supervised_analysis(task, on_progress=on_progress)
    return report


__all__ = ["AnalysisError", "run_analysis", "run_supervised_analysis"]
