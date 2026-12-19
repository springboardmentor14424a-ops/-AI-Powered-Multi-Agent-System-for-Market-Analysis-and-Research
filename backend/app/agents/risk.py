"""Risk agent: historical volatility, drawdown, VaR, beta, financial/sector risks,
cross-agent conflict checks, missing/outdated data flags, alternative scenarios, and limitations."""
from __future__ import annotations

from typing import Any

from ..analysis.risk import analyze_risk
from ..data.macro import VolIndex
from ..data.prices import PriceData
from .base import AgentResult, unavailable

NAME = "Risk"


def _agent_to_dict(res: AgentResult | None) -> dict[str, Any] | None:
    if res is None:
        return None
    return {
        "name": res.name,
        "score": res.score,
        "label": res.label,
        "warnings": list(res.warnings),
        "metrics": dict(res.metrics),
    }


def analyze(
    prices: PriceData,
    days: int,
    benchmark: PriceData | None = None,
    vol_index: VolIndex | None = None,
    notes: list[str] | None = None,
    *,
    peer_results: list[AgentResult] | None = None,
    profile: dict[str, Any] | None = None,
) -> AgentResult:
    peers_by_name = {r.name: r for r in (peer_results or [])}
    res = analyze_risk(
        prices,
        days,
        benchmark=benchmark,
        vol_index=vol_index,
        notes=notes,
        profile=profile,
        fundamentals_agent=_agent_to_dict(peers_by_name.get("Fundamentals")),
        technical_agent=_agent_to_dict(peers_by_name.get("Technical")),
        sentiment_agent=_agent_to_dict(peers_by_name.get("Sentiment")),
    )
    if not res.available:
        return unavailable(NAME, res.warnings[0] if res.warnings else "Insufficient price history.")

    points = list(res.summary_points)
    # Include top financial/sector risk and scenario highlights for the text research report
    if res.financial_sector_risks:
        top_risk = res.financial_sector_risks[0]
        points.append(f"Key risk ({top_risk.severity}): {top_risk.title} — {top_risk.detail}")
    if res.scenarios:
        bull, base, bear = res.scenarios[0], res.scenarios[1], res.scenarios[2]
        points.append(
            f"Scenarios ({base.horizon_days}D): Bull {bull.expected_return_low * 100:+.1f}% to {bull.expected_return_high * 100:+.1f}%, "
            f"Base {base.expected_return_low * 100:+.1f}% to {base.expected_return_high * 100:+.1f}%, "
            f"Bear {bear.expected_return_low * 100:+.1f}% to {bear.expected_return_high * 100:+.1f}%."
        )

    warnings = list(res.warnings)
    for c in res.cross_agent_conflicts:
        if c.severity == "high":
            warnings.append(f"Agent conflict: {c.title} — {c.detail}")

    metrics = dict(res.metrics)
    metrics["analysis"] = res.to_dict()
    return AgentResult(NAME, res.score, res.label, points, res.sources, warnings, metrics)
