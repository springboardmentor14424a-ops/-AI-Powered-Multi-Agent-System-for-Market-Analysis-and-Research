from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph


class SupervisorState(TypedDict, total=False):
    raw_ticker: str
    market: str
    requested_agents: list[str]
    request_understanding: dict[str, Any]
    plan: list[str]
    task_progress: dict[str, Any]
    agent_outputs: dict[str, dict[str, Any]]
    validation_report: dict[str, dict[str, Any]]
    output_table: list[dict[str, Any]]   # <-- add this line
    errors: dict[str, str]
    started_at: str


REQUIRED_KEYS: dict[str, set[str]] = {
    "technical": {"ticker", "trend_signal", "latest_close", "chart_series"},
    "fundamental": {"ticker", "investment_takeaway", "profitability", "valuation_and_ratios"},
    "news": {"ticker", "overall_sentiment", "sentiment_breakdown", "articles"},
    "risk": {"ticker", "overall_risk_level", "risk_score", "alternative_scenarios"},
}


class SupervisorAgent:
    def __init__(
        self,
        technical_agent: Any = None,
        fundamental_agent: Any = None,
        news_agent: Any = None,
        risk_agent: Any = None,
    ) -> None:
        self.agents = {
            "technical": technical_agent,
            "fundamental": fundamental_agent,
            "news": news_agent,
            "risk": risk_agent,
        }
        self.graph = self._build_graph()

    def _build_graph(self):
        builder = StateGraph(SupervisorState)
        builder.add_node("understand_request", self._understand_request)
        builder.add_node("plan_steps", self._plan_steps)
        builder.add_node("assign_and_run_agents", self._assign_and_run_agents)
        builder.add_node("track_progress", self._track_progress)
        builder.add_node("validate_results", self._validate_results)

        builder.add_edge(START, "understand_request")
        builder.add_edge("understand_request", "plan_steps")
        builder.add_edge("plan_steps", "assign_and_run_agents")
        builder.add_edge("assign_and_run_agents", "track_progress")
        builder.add_edge("track_progress", "validate_results")
        builder.add_edge("validate_results", END)
        return builder.compile()

    # 1. Understand the user's research request
    @staticmethod
    def _understand_request(state: SupervisorState) -> SupervisorState:
        ticker = (state.get("raw_ticker") or "").strip().upper()
        market = (state.get("market") or "NSE").strip().upper()
        requested = state.get("requested_agents") or [
            "technical",
            "fundamental",
            "news",
            "risk",
        ]
        normalized = [a.strip().lower() for a in requested if a]

        return {
            "request_understanding": {
                "ticker": ticker,
                "market": market,
                "requested_agents": normalized,
                "is_valid_request": bool(ticker),
            },
            "started_at": datetime.now(timezone.utc).isoformat(),
            "task_progress": {name: "pending" for name in normalized},
            "agent_outputs": {},
            "errors": {},
        }

    # 2. Plan the required research steps
    @staticmethod
    def _plan_steps(state: SupervisorState) -> SupervisorState:
        req = state.get("request_understanding", {})
        agents = req.get("requested_agents", [])

        ordered = [a for a in ("technical", "fundamental", "news") if a in agents]
        if "risk" in agents:
            ordered.append("risk")

        plan = [f"run_{name}_agent" for name in ordered]
        plan.extend(["track_progress", "validate_results"])
        return {"plan": plan}

    # 3. Assign tasks to specialized agents (exact keyword args for risk_agent.run)
    def _assign_and_run_agents(self, state: SupervisorState) -> SupervisorState:
        req = state.get("request_understanding", {})
        ticker = req.get("ticker", "")
        market = req.get("market", "NSE")
        plan = state.get("plan", [])

        outputs = dict(state.get("agent_outputs", {}))
        progress = dict(state.get("task_progress", {}))
        errors = dict(state.get("errors", {}))

        for step in plan:
            if not step.startswith("run_") or not step.endswith("_agent"):
                continue
            name = step[4:-6]
            agent = self.agents.get(name)
            progress[name] = "running"

            if agent is None:
                progress[name] = "unavailable"
                errors[name] = f"{name}_agent not configured"
                continue

            try:
                if name == "risk":
                    result = agent.run(
                        raw_ticker=ticker,
                        market=market,
                        technical_data=outputs.get("technical"),
                        fundamental_data=outputs.get("fundamental"),
                        news_data=outputs.get("news"),
                    )
                else:
                    result = agent.run(raw_ticker=ticker, market=market)

                outputs[name] = result if isinstance(result, dict) else {"raw": result}
                progress[name] = "completed"
            except Exception as exc:
                progress[name] = "failed"
                errors[name] = str(exc)

        return {
            "agent_outputs": outputs,
            "task_progress": progress,
            "errors": errors,
        }

    # 4. Track task progress and agent outputs
    @staticmethod
    def _track_progress(state: SupervisorState) -> SupervisorState:
        progress = {
            k: v for k, v in state.get("task_progress", {}).items() if not k.startswith("_")
        }
        outputs = state.get("agent_outputs", {})
        completed = [k for k, v in progress.items() if v == "completed"]
        failed = [k for k, v in progress.items() if v in ("failed", "unavailable")]

        tracked = {
            name: {
                "status": status,
                "has_output": isinstance(outputs.get(name), dict) and bool(outputs.get(name)),
            }
            for name, status in progress.items()
        }
        return {
            "task_progress": {
                **progress,
                "_summary": f"{len(completed)}/{len(tracked)} completed, {len(failed)} failed/unavailable",
            },
            "request_understanding": {
                **state.get("request_understanding", {}),
                "tracked_tasks": tracked,
            },
        }

    # 5. Validate structured results
    @staticmethod
    def _validate_results(state: SupervisorState) -> SupervisorState:
        outputs = state.get("agent_outputs", {})
        progress = state.get("task_progress", {})
        report: dict[str, dict[str, Any]] = {}

        for name, status in progress.items():
            if name.startswith("_"):
                continue
            payload = outputs.get(name)
            required = REQUIRED_KEYS.get(name, set())

            if not isinstance(payload, dict) or not payload:
                report[name] = {
                    "valid": False,
                    "status": status,
                    "missing_keys": sorted(required),
                    "reason": "Missing or non-dict structured output",
                }
                continue

            missing = sorted(k for k in required if k not in payload or payload[k] is None)
            report[name] = {
                "valid": len(missing) == 0,
                "status": status,
                "missing_keys": missing,
                "reason": "OK" if not missing else f"Missing keys: {', '.join(missing)}",
            }

        table = SupervisorAgent._build_output_table(outputs, progress, report)
        return {"validation_report": report, "output_table": table}

    @staticmethod
    def _build_output_table(
        outputs: dict[str, dict[str, Any]],
        progress: dict[str, Any],
        validation: dict[str, dict[str, Any]],
    ) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for agent in ("technical", "fundamental", "news", "risk"):
            if agent not in progress:
                continue
            payload = outputs.get(agent) if isinstance(outputs.get(agent), dict) else {}
            val = validation.get(agent, {})

            if agent == "technical":
                metric = payload.get("trend_signal") or "N/A"
                extra = f"Close: {payload.get('latest_close')}" if payload.get("latest_close") is not None else "—"
            elif agent == "fundamental":
                metric = payload.get("as_of_date") or "N/A"
                takeaway = str(payload.get("investment_takeaway") or "")
                extra = (takeaway[:70] + "…") if len(takeaway) > 70 else (takeaway or "—")
            elif agent == "news":
                metric = payload.get("overall_sentiment") or "N/A"
                total_art = (payload.get("sentiment_breakdown") or {}).get("total_articles")
                extra = f"Articles: {total_art}" if total_art is not None else "—"
            else:
                metric = payload.get("overall_risk_level") or "N/A"
                score = payload.get("risk_score")
                extra = f"Score: {score}/100" if score is not None else "—"

            news_sources = payload.get("sources")
            if isinstance(news_sources, list) and news_sources:
                derived_source = ", ".join(str(s) for s in news_sources[:3])
            elif isinstance(payload.get("articles"), list) and payload["articles"]:
                publishers = [
                    a.get("source") or a.get("publisher")
                    for a in payload["articles"]
                    if isinstance(a, dict) and (a.get("source") or a.get("publisher"))
                ]
                unique_pubs = list(dict.fromkeys(str(p) for p in publishers))
                derived_source = ", ".join(unique_pubs[:3]) if unique_pubs else None
            else:
                derived_source = None

            source = (
                payload.get("source")
                or payload.get("data_source")
                or payload.get("provider")
                or payload.get("feed")
                or derived_source
                or ("Live News Feed" if agent == "news" else "—")
            )

            rows.append({
                "agent": agent,
                "status": progress.get(agent, "pending"),
                "valid": bool(val.get("valid", False)),
                "missing_keys": ", ".join(val.get("missing_keys") or []) or "None",
                "primary_signal": metric,
                "details": extra,
                "source": source,
            })
        return rows
    
    def run(
        self,
        raw_ticker: str,
        market: str | None = "NSE",
        requested_agents: list[str] | None = None,
    ) -> dict[str, Any]:
        return self.graph.invoke(
            {
                "raw_ticker": raw_ticker,
                "market": market or "NSE",
                "requested_agents": requested_agents
                or ["technical", "fundamental", "news", "risk"],
            }
        )