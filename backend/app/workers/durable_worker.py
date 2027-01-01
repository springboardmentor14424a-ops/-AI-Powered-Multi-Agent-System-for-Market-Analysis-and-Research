from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import hashlib
import json
import time
from typing import Any
import uuid

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session, sessionmaker

from ..core.config import settings
from ..db.session import SessionLocal
from ..models.tables import (
    AgentResult,
    DataSnapshot,
    InstrumentRecord,
    ResearchReport,
    ResearchTask,
    SourceDocument,
    TaskEvent,
)
from ..workflows.supervisor_graph import execute_supervisor_workflow


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_aware_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _parse_iso_dt(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None


class DurableWorker:
    def __init__(
        self,
        session_factory: sessionmaker[Session] = SessionLocal,
        *,
        worker_id: str | None = None,
        lease_seconds: int | None = None,
        poll_interval_seconds: float = 1.5,
    ) -> None:
        self.session_factory = session_factory
        self.worker_id = worker_id or f"pyworker_{uuid.uuid4().hex[:12]}"
        self.lease_seconds = lease_seconds or settings.lease_seconds
        self.poll_interval_seconds = poll_interval_seconds
        self._running = False
        self._cancel_requested: set[str] = set()

    def request_cancel(self, task_id: str) -> None:
        self._cancel_requested.add(task_id)

    def recover_stale_tasks(self) -> dict[str, list[str]]:
        now = _utcnow()
        requeued: list[str] = []
        finalized_from_report: list[str] = []
        failed_exhausted: list[str] = []

        with self.session_factory() as db:
            rows = db.scalars(
                select(ResearchTask).where(
                    ResearchTask.status == "running",
                    ResearchTask.deleted_at.is_(None),
                )
            ).all()

            for task in rows:
                exp = _as_aware_utc(task.lease_expires_at)
                is_expired = exp is None or exp <= now
                if not is_expired:
                    continue

                existing_report = db.scalar(
                    select(ResearchReport)
                    .where(ResearchReport.task_id == task.task_id)
                    .order_by(ResearchReport.version.desc())
                    .limit(1)
                )
                if existing_report is not None:
                    term = "completed" if existing_report.status == "final" else "partial"
                    task.status = term
                    task.lease_owner = None
                    task.lease_expires_at = None
                    task.completed_at = now
                    db.add(TaskEvent(
                        task_id=task.task_id,
                        event_type="recovery",
                        status_from="running",
                        status_to=term,
                        message="Recovered running task with already persisted report.",
                        metadata_json={"worker_id": self.worker_id},
                    ))
                    finalized_from_report.append(task.task_id)
                    continue

                if task.attempt_count >= task.max_attempts:
                    task.status = "failed"
                    task.last_error_category = "lease_timeout"
                    task.error_summary = (
                        f"Task exceeded maximum recovery attempts ({task.max_attempts}) after worker interruption."
                    )
                    task.lease_owner = None
                    task.lease_expires_at = None
                    task.completed_at = now
                    db.add(TaskEvent(
                        task_id=task.task_id,
                        event_type="recovery",
                        status_from="running",
                        status_to="failed",
                        message=task.error_summary,
                        metadata_json={"worker_id": self.worker_id},
                    ))
                    failed_exhausted.append(task.task_id)
                    continue

                task.status = "queued"
                task.lease_owner = None
                task.lease_expires_at = None
                task.next_retry_at = now
                task.last_error_category = "worker_restart_recovery"
                db.add(TaskEvent(
                    task_id=task.task_id,
                    event_type="recovery",
                    status_from="running",
                    status_to="queued",
                    message="Requeued orphaned task after stale lease recovery.",
                    metadata_json={"worker_id": self.worker_id},
                ))
                requeued.append(task.task_id)

            db.commit()

        return {
            "requeued": requeued,
            "finalized_from_report": finalized_from_report,
            "failed_exhausted": failed_exhausted,
        }

    def claim_next_eligible_task(self) -> tuple[ResearchTask, InstrumentRecord] | None:
        now = _utcnow()
        lease_until = now + timedelta(seconds=self.lease_seconds)

        with self.session_factory() as db:
            dialect = db.bind.dialect.name if db.bind is not None else "sqlite"
            stmt = (
                select(ResearchTask)
                .where(
                    ResearchTask.deleted_at.is_(None),
                    or_(
                        and_(
                            ResearchTask.status == "queued",
                            or_(
                                ResearchTask.next_retry_at.is_(None),
                                ResearchTask.next_retry_at <= now,
                            ),
                        ),
                        and_(
                            ResearchTask.status == "running",
                            ResearchTask.lease_expires_at.is_not(None),
                            ResearchTask.lease_expires_at <= now,
                        ),
                    ),
                )
                .order_by(ResearchTask.created_at.asc())
                .limit(1)
            )
            if dialect == "postgresql":
                stmt = stmt.with_for_update(skip_locked=True)

            task = db.scalar(stmt)
            if task is None:
                return None

            prev_status = task.status
            task.status = "running"
            task.attempt_count = int(task.attempt_count or 0) + 1
            task.lease_owner = self.worker_id
            task.lease_expires_at = lease_until
            if task.started_at is None:
                task.started_at = now
            db.add(TaskEvent(
                task_id=task.task_id,
                event_type="claimed",
                status_from=prev_status,
                status_to="running",
                message=f"Worker {self.worker_id} claimed task (attempt {task.attempt_count}/{task.max_attempts}).",
                metadata_json={"worker_id": self.worker_id, "attempt": task.attempt_count},
            ))
            db.commit()
            db.refresh(task)

            instrument = db.get(InstrumentRecord, task.instrument_id)
            if instrument is None:
                task.status = "failed"
                task.error_summary = "Canonical instrument record missing for task."
                task.completed_at = _utcnow()
                task.lease_owner = None
                task.lease_expires_at = None
                db.commit()
                return None

            return task, instrument

    def renew_lease(self, task_id: str) -> None:
        now = _utcnow()
        with self.session_factory() as db:
            task = db.scalar(
                select(ResearchTask).where(
                    ResearchTask.task_id == task_id,
                    ResearchTask.lease_owner == self.worker_id,
                    ResearchTask.status == "running",
                )
            )
            if task is not None:
                task.lease_expires_at = now + timedelta(seconds=self.lease_seconds)
                db.commit()

    def _record_progress(self, task_id: str, agent_statuses: dict[str, str], message: str) -> None:
        with self.session_factory() as db:
            task = db.get(ResearchTask, task_id)
            if task is None:
                return
            task.agent_statuses_json = dict(agent_statuses)
            db.add(TaskEvent(
                task_id=task_id,
                event_type="progress",
                status_from=task.status,
                status_to=task.status,
                message=message,
                metadata_json={"agent_statuses": agent_statuses},
            ))
            db.commit()

    def _is_cancelled(self, task_id: str) -> bool:
        if task_id in self._cancel_requested:
            return True
        with self.session_factory() as db:
            st = db.scalar(select(ResearchTask.status).where(ResearchTask.task_id == task_id))
            return st == "cancelled"

    async def process_single_task(self) -> bool:
        claimed = await asyncio.to_thread(self.claim_next_eligible_task)
        if claimed is None:
            return False

        task, instrument = claimed
        task_id = task.task_id
        t0 = time.monotonic()

        with self.session_factory() as db:
            existing = db.scalar(
                select(ResearchReport)
                .where(ResearchReport.task_id == task_id)
                .order_by(ResearchReport.version.desc())
                .limit(1)
            )
            if existing is not None:
                row = db.get(ResearchTask, task_id)
                if row is not None:
                    row.status = "completed" if existing.status == "final" else "partial"
                    row.lease_owner = None
                    row.lease_expires_at = None
                    row.completed_at = _utcnow()
                    db.commit()
                return True

        stop_heartbeat = asyncio.Event()

        async def _heartbeat_loop() -> None:
            interval = max(2.0, self.lease_seconds / 3.0)
            while not stop_heartbeat.is_set():
                try:
                    await asyncio.wait_for(stop_heartbeat.wait(), timeout=interval)
                except asyncio.TimeoutError:
                    await asyncio.to_thread(self.renew_lease, task_id)

        hb_task = asyncio.create_task(_heartbeat_loop())

        try:
            inst_dict = {
                "ticker": instrument.ticker,
                "companyName": instrument.canonical_name,
                "exchange": instrument.exchange_code,
                "providerSymbol": instrument.provider_symbol,
                "currency": instrument.currency,
                "sector": instrument.sector,
                "industry": instrument.industry,
                "provider": instrument.provider,
            }
            initial_state = {
                "taskId": task_id,
                "userId": task.user_id,
                "instrument": inst_dict,
                "period": task.requested_period,
                "dataSourceMode": task.data_source_mode,
                "customBars": task.custom_bars_json,
                "status": "running",
                "agentStatuses": dict(task.agent_statuses_json),
            }

            async def _on_progress(st: dict[str, Any], msg: str) -> None:
                await asyncio.to_thread(
                    self._record_progress,
                    task_id,
                    dict(st.get("agentStatuses") or {}),
                    msg,
                )

            final_state = await execute_supervisor_workflow(
                initial_state=initial_state,
                is_cancelled=lambda: task_id in self._cancel_requested,
                on_progress=_on_progress,
            )

            cancelled = self._is_cancelled(task_id) or final_state.get("status") == "cancelled"
            elapsed_ms = int((time.monotonic() - t0) * 1000)

            def _persist_terminal() -> None:
                now = _utcnow()
                with self.session_factory() as db:
                    row = db.get(ResearchTask, task_id)
                    if row is None:
                        return
                    if cancelled:
                        row.status = "cancelled"
                        row.agent_statuses_json = dict(final_state.get("agentStatuses") or row.agent_statuses_json)
                        row.error_summary = "Task cancelled by user."
                        row.duration_ms = elapsed_ms
                        row.lease_owner = None
                        row.lease_expires_at = None
                        row.completed_at = now
                        db.add(TaskEvent(
                            task_id=task_id,
                            event_type="cancelled",
                            status_from="running",
                            status_to="cancelled",
                            message="Task cancelled by user.",
                            metadata_json={},
                        ))
                        db.commit()
                        return

                    validation = final_state.get("validation")
                    bars = final_state.get("bars") or []
                    if validation and bars:
                        snap_hash = hashlib.sha256(
                            json.dumps([[b["date"], b["close"], b["volume"]] for b in bars]).encode()
                        ).hexdigest()[:24]
                        db.add(DataSnapshot(
                            task_id=task_id,
                            provider=str(validation.get("provider") or "unknown"),
                            instrument_id=instrument.instrument_id,
                            retrieved_at=_parse_iso_dt(validation.get("retrievedAt")) or now,
                            data_type="ohlcv",
                            currency=inst_dict["currency"],
                            interval="1d",
                            date_range=f"{validation.get('dateFrom', '')}..{validation.get('dateTo', '')}",
                            adjusted_basis=str(validation.get("priceBasis") or "unadjusted"),
                            storage_hash=snap_hash,
                            validation_summary_json=validation,
                        ))

                    agent_results = final_state.get("agentResults") or {}
                    for agent_name, agent_payload in agent_results.items():
                        existing_ar = db.scalar(
                            select(AgentResult).where(
                                AgentResult.task_id == task_id,
                                AgentResult.agent_name == agent_name,
                            )
                        )
                        if existing_ar is None:
                            db.add(AgentResult(
                                task_id=task_id,
                                agent_name=agent_name,
                                status=str(agent_payload.get("status") or "failed"),
                                schema_version="v1",
                                output_json=agent_payload,
                                error_message=agent_payload.get("errorMessage"),
                                completed_at=now,
                            ))
                        else:
                            existing_ar.status = str(agent_payload.get("status") or "failed")
                            existing_ar.output_json = agent_payload
                            existing_ar.error_message = agent_payload.get("errorMessage")
                            existing_ar.completed_at = now

                    report = final_state.get("report")
                    if report is not None:
                        source_entries = report.get("sources") or []
                        source_rows = []
                        for src in source_entries:
                            source_row = SourceDocument(
                                task_id=task_id,
                                source_type=str(src.get("sourceType") or "market_data"),
                                title=str(src.get("title") or "Untitled Source")[:260],
                                publisher=str(src.get("provider") or "Unknown")[:120],
                                source_url=src.get("url"),
                                published_at=_parse_iso_dt(src.get("publishedAt")),
                                retrieved_at=_parse_iso_dt(src.get("retrievedAt")) or now,
                                content_hash=src.get("contentHash"),
                                metadata_json={},
                            )
                            db.add(source_row)
                            source_rows.append(source_row)

                        db.flush()

                        max_ver = db.scalar(
                            select(ResearchReport.version)
                            .where(ResearchReport.task_id == task_id)
                            .order_by(ResearchReport.version.desc())
                            .limit(1)
                        ) or 0
                        new_ver = max_ver + 1
                        report_copy = dict(report)
                        report_copy["sources"] = [
                            {**src, "sourceId": row.source_id}
                            for src, row in zip(source_entries, source_rows)
                        ]
                        report_copy["version"] = new_ver
                        db.add(ResearchReport(
                            task_id=task_id,
                            version=new_ver,
                            status=str(report_copy.get("status") or "partial"),
                            title=str(report_copy.get("title") or "")[:240],
                            summary=str(report_copy.get("executiveSummary") or ""),
                            limitations_json=list(report_copy.get("uncertaintyAndLimitations") or []),
                            report_content_json=report_copy,
                        ))
                        db.flush()

                    workflow_status = final_state.get("status")
                    if workflow_status in {"completed", "partial"} and report is None:
                        raise RuntimeError("Report persistence invariant violated: missing report payload.")

                    term_status = workflow_status if workflow_status in {"completed", "partial"} else "failed"
                    row.status = term_status
                    row.agent_statuses_json = dict(final_state.get("agentStatuses") or row.agent_statuses_json)
                    row.error_summary = str(final_state.get("errorSummary") or "")
                    row.duration_ms = elapsed_ms
                    row.lease_owner = None
                    row.lease_expires_at = None
                    row.completed_at = now
                    row.last_error_category = "workflow_failed" if term_status == "failed" else None
                    db.add(TaskEvent(
                        task_id=task_id,
                        event_type="completed" if term_status != "failed" else "failed",
                        status_from="running",
                        status_to=term_status,
                        message=row.error_summary or f"Task finished with status: {term_status}.",
                        metadata_json={"duration_ms": elapsed_ms},
                    ))
                    db.commit()

            await asyncio.to_thread(_persist_terminal)
            return True

        except Exception as exc:
            elapsed_ms = int((time.monotonic() - t0) * 1000)

            def _handle_worker_error() -> None:
                now = _utcnow()
                with self.session_factory() as db:
                    row = db.get(ResearchTask, task_id)
                    if row is None:
                        return
                    if row.attempt_count < row.max_attempts:
                        backoff = 2 ** row.attempt_count
                        row.status = "queued"
                        row.next_retry_at = now + timedelta(seconds=backoff)
                        row.lease_owner = None
                        row.lease_expires_at = None
                        row.last_error_category = "transient_worker_error"
                        row.error_summary = f"Attempt {row.attempt_count} failed ({exc}); scheduled retry in {backoff}s."
                    else:
                        row.status = "failed"
                        row.lease_owner = None
                        row.lease_expires_at = None
                        row.completed_at = now
                        row.duration_ms = elapsed_ms
                        row.last_error_category = "worker_exception"
                        row.error_summary = str(exc)
                    db.add(TaskEvent(
                        task_id=task_id,
                        event_type="error",
                        status_from="running",
                        status_to=row.status,
                        message=row.error_summary,
                        metadata_json={},
                    ))
                    db.commit()

            await asyncio.to_thread(_handle_worker_error)
            return True
        finally:
            stop_heartbeat.set()
            hb_task.cancel()
            self._cancel_requested.discard(task_id)

    async def run_loop(self) -> None:
        self._running = True
        await asyncio.to_thread(self.recover_stale_tasks)
        last_sweep = time.monotonic()
        while self._running:
            processed = await self.process_single_task()
            if processed:
                continue
            if time.monotonic() - last_sweep >= max(5.0, self.lease_seconds / 2.0):
                await asyncio.to_thread(self.recover_stale_tasks)
                last_sweep = time.monotonic()
            await asyncio.sleep(self.poll_interval_seconds)

    def stop(self) -> None:
        self._running = False


worker_instance = DurableWorker()


async def run_worker_forever() -> None:
    try:
        await worker_instance.run_loop()
    except asyncio.CancelledError:
        worker_instance.stop()


if __name__ == "__main__":
    asyncio.run(run_worker_forever())
