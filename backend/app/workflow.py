"""Research workflow: moves a task pending -> processing -> completed/failed.

Runs the LangGraph Supervisor Agent (`app/agents/supervisor.py`), persisting live
step-by-step orchestration progress (`orchestration_state`) as each specialist agent
executes and completes validation.
"""
from datetime import datetime, timezone
import json
import logging

from sqlalchemy import func, update

from .agents import AnalysisError, run_supervised_analysis
from .database import SessionLocal
from .models import COMPLETED, FAILED, PENDING, PROCESSING, ResearchTask

log = logging.getLogger(__name__)

GENERIC_FAILURE = "The analysis could not be completed. Please try again."


def generate_report(task: ResearchTask) -> str:
    report, _ = run_supervised_analysis(task)
    return report


def _record_failure(db, task_id: int, message: str, last_snapshot: dict | None = None) -> None:
    db.rollback()
    task = db.get(ResearchTask, task_id)
    if task is None:
        return
    task.status = FAILED
    task.error = message
    if last_snapshot is not None:
        task.orchestration_state = json.dumps(last_snapshot)
    task.completed_at = datetime.now(timezone.utc)
    db.commit()


def run_workflow(task_id: int) -> None:
    """Runs in a background task, with its own database session."""
    with SessionLocal() as db:
        task = db.get(ResearchTask, task_id)
        if task is None:
            return
        task.status = PROCESSING
        db.commit()

        cfg: dict = {}
        if task.orchestration_state:
            try:
                cfg = (json.loads(task.orchestration_state) or {}).get("config") or {}
            except Exception:
                cfg = {}
        max_retries = int(cfg.get("max_retries", 2))
        demo_mode = str(cfg.get("demo_mode", "live"))

        latest_snapshot: dict | None = None

        def _on_progress(snapshot: dict) -> None:
            nonlocal latest_snapshot
            latest_snapshot = snapshot
            try:
                t = db.get(ResearchTask, task_id)
                if t is not None:
                    t.orchestration_state = json.dumps(snapshot)
                    db.commit()
            except Exception:
                db.rollback()
                log.debug("Failed to persist orchestration progress for task %s", task_id, exc_info=True)

        try:
            report, final_snapshot = run_supervised_analysis(
                task,
                on_progress=_on_progress,
                max_retries=max_retries,
                demo_mode=demo_mode,  # type: ignore[arg-type]
            )
            latest_snapshot = final_snapshot
        except AnalysisError as e:
            # Written for the user (no internals), so it's safe to store and show.
            _record_failure(db, task_id, str(e), latest_snapshot)
            return
        except Exception:
            # Full details go to the server log; the user gets a clear, safe message.
            log.exception("Research task %s failed", task_id)
            _record_failure(db, task_id, GENERIC_FAILURE, latest_snapshot)
            return

        task = db.get(ResearchTask, task_id)
        if task is None:
            return
        task.status = COMPLETED
        task.report = report
        task.orchestration_state = json.dumps(final_snapshot)
        task.completed_at = datetime.now(timezone.utc)
        db.commit()


def mark_interrupted_tasks() -> None:
    """On startup, tasks left pending/processing by a stopped server can never
    finish, so record them as failed instead of leaving them spinning forever."""
    with SessionLocal() as db:
        db.execute(
            update(ResearchTask)
            .where(ResearchTask.status.in_([PENDING, PROCESSING]))
            .values(
                status=FAILED,
                error="Interrupted by a server restart. Please run the analysis again.",
                completed_at=func.now(),
            )
        )
        db.commit()
