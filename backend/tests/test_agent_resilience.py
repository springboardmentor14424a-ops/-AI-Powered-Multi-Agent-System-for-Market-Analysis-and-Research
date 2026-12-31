import asyncio
import pytest

from app.workflows.supervisor_graph import _run_agent_safely


def test_specialist_exception_is_captured_without_crashing_workflow():
    async def broken_specialist(**kwargs):
        raise RuntimeError("Simulated specialist failure")

    result = asyncio.run(
        _run_agent_safely(
            "fundamental",
            broken_specialist,
            instrument={"symbol": "TEST"},
        )
    )

    assert result["status"] == "failed"
    assert "Simulated specialist failure" in str(result)
