from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from app.workers import durable_worker as durable_worker_module

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.tables import ResearchReport, ResearchTask, TaskEvent, User
from app.workers.durable_worker import DurableWorker


@pytest.fixture()
def isolated_env(tmp_path: Path):
    db_file = tmp_path / "test_stockpilot.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )

    def _override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    worker = DurableWorker(TestingSessionLocal, worker_id="test_pyworker", lease_seconds=20)
    with TestClient(app) as client:
        yield client, TestingSessionLocal, worker
    app.dependency_overrides.clear()
    engine.dispose()


def _register_and_auth(client: TestClient, full_name: str, email: str, password: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "fullName": full_name,
            "email": email,
            "password": password,
            "confirmPassword": password,
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return {
        "Authorization": f"Bearer {data['accessToken']}",
        "uid": data["user"]["uid"],
        "csrf": data["csrfToken"],
    }


def test_worker_run_loop_performs_periodic_recovery(isolated_env, monkeypatch) -> None:
    _, _, worker = isolated_env
    recovery_calls = []

    def recover_stale_tasks():
        recovery_calls.append(True)
        if len(recovery_calls) == 2:
            worker.stop()
        return {"requeued": [], "failed": [], "finalized": []}

    async def no_task_processed():
        return False

    ticks = iter([100.0, 111.0, 111.0])
    monkeypatch.setattr(
        durable_worker_module,
        "time",
        SimpleNamespace(monotonic=lambda: next(ticks)),
    )
    monkeypatch.setattr(worker, "recover_stale_tasks", recover_stale_tasks)
    monkeypatch.setattr(worker, "process_single_task", no_task_processed)
    worker.poll_interval_seconds = 0

    asyncio.run(worker.run_loop())

    assert len(recovery_calls) == 2


def test_full_name_validation_and_normalization(isolated_env) -> None:
    client, _, _ = isolated_env

    base_payload = {
        "email": "namecheck@example.com",
        "password": "SecurePass!2026",
        "confirmPassword": "SecurePass!2026",
    }

    # Reject whitespace-only registration names.
    invalid_registration = client.post(
        "/api/v1/auth/register",
        json={**base_payload, "fullName": "   "},
    )
    assert invalid_registration.status_code == 422

    # Valid names are trimmed before being stored and returned.
    registration = client.post(
        "/api/v1/auth/register",
        json={**base_payload, "fullName": "  Alice Analyst  "},
    )
    assert registration.status_code == 201, registration.text
    auth = {
        "Authorization": f"Bearer {registration.json()['accessToken']}"
    }
    assert registration.json()["user"]["fullName"] == "Alice Analyst"

    # Reject whitespace-only preference names.
    invalid_preferences = client.put(
        "/api/v1/preferences",
        headers=auth,
        json={
            "fullName": "   ",
            "preferredMarket": "NSE",
            "defaultPeriod": "1Y",
        },
    )
    assert invalid_preferences.status_code == 422

    # Trim valid preference names.
    valid_preferences = client.put(
        "/api/v1/preferences",
        headers=auth,
        json={
            "fullName": "  Alice Researcher  ",
            "preferredMarket": "NSE",
            "defaultPeriod": "1Y",
        },
    )
    assert valid_preferences.status_code == 200, valid_preferences.text
    assert valid_preferences.json()["preferences"]["fullName"] == "Alice Researcher"


def test_registration_login_csrf_and_logout(isolated_env) -> None:
    client, SessionLocal, _ = isolated_env

    # Register
    auth_a = _register_and_auth(client, "Alice Analyst", "Alice@Example.com", "SecurePass!2026")

    # Verify DB stores password hash rather than plaintext
    with SessionLocal() as db:
        user_row = db.scalar(select(User).where(User.normalized_email == "alice@example.com"))
        assert user_row is not None
        assert "SecurePass!2026" not in user_row.password_hash

    # Duplicate email conflict
    dup = client.post(
        "/api/v1/auth/register",
        json={
            "fullName": "Alice Two",
            "email": "alice@example.com",
            "password": "SecurePass!2026",
            "confirmPassword": "SecurePass!2026",
        },
    )
    assert dup.status_code == 409

    # Login wrong password
    bad = client.post("/api/v1/auth/login", json={"email": "alice@example.com", "password": "wrong"})
    assert bad.status_code == 401

    # Cookie-authenticated mutation without CSRF header must fail with 403
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "SecurePass!2026"},
    )
    assert login_resp.status_code == 200
    cookie_client = TestClient(app)
    cookie_client.cookies.update(login_resp.cookies)
    no_csrf = cookie_client.put(
        "/api/v1/preferences",
        json={"preferredMarket": "NASDAQ", "defaultPeriod": "6M"},
    )
    assert no_csrf.status_code == 403

    with_csrf = cookie_client.put(
        "/api/v1/preferences",
        headers={"X-CSRF-Token": login_resp.json()["csrfToken"]},
        json={"preferredMarket": "NASDAQ", "defaultPeriod": "6M"},
    )
    assert with_csrf.status_code == 200
    assert with_csrf.json()["preferences"]["preferredMarket"] == "NASDAQ"

    # Logout revokes session
    out = client.post("/api/v1/auth/logout", headers={"Authorization": auth_a["Authorization"]})
    assert out.status_code == 200
    after_logout = client.get("/api/v1/auth/me", headers={"Authorization": auth_a["Authorization"]})
    assert after_logout.status_code == 401


def test_cross_user_isolation_durable_worker_recovery_and_export(isolated_env) -> None:
    client, SessionLocal, worker = isolated_env
    auth_a = _register_and_auth(client, "User One", "user1@example.com", "Password!123")
    auth_b = _register_and_auth(client, "User Two", "user2@example.com", "Password!123")
    hdr_a = {"Authorization": auth_a["Authorization"]}
    hdr_b = {"Authorization": auth_b["Authorization"]}

    # Watchlist duplicate prevention & isolation
    wl_payload = {
        "ticker": "RELIANCE",
        "companyName": "Reliance Industries Limited",
        "exchange": "NSE",
        "providerSymbol": "RELIANCE.NS",
        "currency": "INR",
    }
    w1 = client.post("/api/v1/watchlist", headers=hdr_a, json=wl_payload)
    assert w1.status_code == 201
    w2 = client.post("/api/v1/watchlist", headers=hdr_a, json=wl_payload)
    assert w2.status_code == 200 and w2.json()["deduplicated"] is True
    saved_id = w1.json()["item"]["id"]

    # User B cannot delete User A's watchlist item
    del_b = client.delete(f"/api/v1/watchlist/{saved_id}", headers=hdr_b)
    assert del_b.status_code == 404

    # Idempotent task creation
    task_req = {
        "ticker": "RELIANCE",
        "companyName": "Reliance Industries Limited",
        "exchange": "NSE",
        "providerSymbol": "RELIANCE.NS",
        "currency": "INR",
        "period": "1Y",
        "dataSourceMode": "demo",
        "idempotencyKey": "py-idem-001",
    }
    t1 = client.post("/api/v1/research-tasks", headers=hdr_a, json=task_req)
    assert t1.status_code == 201
    task_id = t1.json()["taskId"]
    t2 = client.post("/api/v1/research-tasks", headers=hdr_a, json=task_req)
    assert t2.status_code == 200 and t2.json()["taskId"] == task_id

    # A different worker's unexpired lease must never be recovered.
    with SessionLocal() as db:
        row = db.get(ResearchTask, task_id)
        assert row is not None
        row.status = "running"
        row.lease_owner = "healthy_foreign_worker"
        row.lease_expires_at = datetime.now(timezone.utc) + timedelta(minutes=5)
        db.commit()

    safe_rec = worker.recover_stale_tasks()
    assert task_id not in safe_rec["requeued"]
    with SessionLocal() as db:
        row = db.get(ResearchTask, task_id)
        assert row is not None
        assert row.status == "running"
        assert row.lease_owner == "healthy_foreign_worker"

    # Simulate worker crash mid-flight (running with expired lease) BEFORE report exists
    with SessionLocal() as db:
        row = db.get(ResearchTask, task_id)
        assert row is not None
        row.status = "running"
        row.lease_owner = "crashed_worker"
        row.lease_expires_at = datetime.now(timezone.utc) - timedelta(seconds=60)
        db.commit()

    # Recovery requeues the stale task and worker executes to completion
    rec = worker.recover_stale_tasks()
    assert task_id in rec["requeued"]
    processed = asyncio.run(worker.process_single_task())
    assert processed is True

    # Ownership check & report verification
    assert client.get(f"/api/v1/research-tasks/{task_id}", headers=hdr_b).status_code == 404
    assert client.get(f"/api/v1/research-tasks/{task_id}/report", headers=hdr_b).status_code == 404
    assert client.get(f"/api/v1/research-reports/{task_id}/export?format=md", headers=hdr_b).status_code == 404

    rpt_res = client.get(f"/api/v1/research-tasks/{task_id}/report", headers=hdr_a)
    assert rpt_res.status_code == 200
    assert rpt_res.json()["report"]["status"] == "final"

    with SessionLocal() as db:
        rpts = db.scalars(select(ResearchReport).where(ResearchReport.task_id == task_id)).all()
        assert len(rpts) == 1

        from app.models.tables import SourceDocument
        persisted_report = rpts[0].report_content_json
        report_sources = persisted_report.get("sources") or []
        assert report_sources, "Integration fixture must contain sources to verify traceability."
        source_rows = db.scalars(
            select(SourceDocument).where(SourceDocument.task_id == task_id)
        ).all()

        report_source_ids = [src.get("sourceId") for src in report_sources]
        database_source_ids = {src.source_id for src in source_rows}

        assert all(report_source_ids), "Every report source must have a persisted sourceId."
        assert len(report_source_ids) == len(set(report_source_ids)), "Duplicate report source IDs."
        assert set(report_source_ids) == database_source_ids

    # Export Markdown & PDF without rerunning
    md_res = client.get(f"/api/v1/research-reports/{task_id}/export?format=md", headers=hdr_a)
    assert md_res.status_code == 200
    assert "Reliance Industries Limited" in md_res.text

    pdf_res = client.get(f"/api/v1/research-reports/{task_id}/export?format=pdf", headers=hdr_a)
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF-")
from app.api.v1 import router as api_router


def test_watchlist_market_data_endpoints(isolated_env, monkeypatch) -> None:
    client, _, _ = isolated_env

    auth_a = _register_and_auth(client, "Market User", "market@example.com", "Password!123")
    auth_b = _register_and_auth(client, "Other User", "other@example.com", "Password!123")
    hdr_a = {"Authorization": auth_a["Authorization"]}
    hdr_b = {"Authorization": auth_b["Authorization"]}

    wl = client.post(
        "/api/v1/watchlist",
        headers=hdr_a,
        json={
            "ticker": "RELIANCE",
            "companyName": "Reliance Industries Limited",
            "exchange": "NSE",
            "providerSymbol": "RELIANCE.NS",
            "currency": "INR",
        },
    )
    assert wl.status_code == 201, wl.text
    saved_id = wl.json()["item"]["id"]

    market_calls = []
    statement_calls = []

    async def fake_market_history(instrument, period, mode):
        market_calls.append((instrument, period, mode))
        return {
            "provider": "Yahoo Finance",
            "currency": "INR",
            "bars": [{"date": "2026-12-01", "open": 100, "high": 110,
                      "low": 95, "close": 105, "adjClose": None, "volume": 1000}],
            "validation": {
                "isValid": True,
                "retrievedAt": "2026-12-28T00:00:00+00:00",
                "provider": "yahoo-finance-v8-chart",
                "dateFrom": "2026-12-01",
                "dateTo": "2026-12-01",
                "isStale": False,
                "warnings": [],
                "errors": [],
            },
            "exchangeTimezone": "Asia/Kolkata",
        }

    async def fake_financial_statements(instrument, period):
        statement_calls.append((instrument, period))
        return {
            "provider": "Yahoo Finance",
            "currency": "INR",
            "period": period,
            "statements": {"income": [], "balance": [], "cashflow": []},
        }

    monkeypatch.setattr(api_router, "fetch_market_history", fake_market_history)
    monkeypatch.setattr(api_router, "fetch_financial_statements", fake_financial_statements)

    market_url = f"/api/v1/watchlist/{saved_id}/market-history"
    statements_url = f"/api/v1/watchlist/{saved_id}/financial-statements"

    # Remove registration cookies so these requests are genuinely unauthenticated.
    client.cookies.clear()

    # Authentication is required.
    assert client.get(market_url).status_code == 401
    assert client.get(statements_url).status_code == 401

    # A different user cannot access this watchlist item.
    assert client.get(market_url, headers=hdr_b).status_code == 404
    assert client.get(statements_url, headers=hdr_b).status_code == 404

    # The owner can retrieve market history.
    market = client.get(f"{market_url}?period=1Y", headers=hdr_a)
    assert market.status_code == 200, market.text
    assert market.json()["symbol"] == "RELIANCE.NS"
    assert market.json()["period"] == "1Y"
    assert market.json()["bars"][0]["close"] == 105
    assert market_calls[0][1:] == ("1Y", "live")
    assert market_calls[0][0]["providerSymbol"] == "RELIANCE.NS"

    # The owner can retrieve annual and quarterly statements.
    annual = client.get(f"{statements_url}?period=annual", headers=hdr_a)
    assert annual.status_code == 200, annual.text
    assert annual.json()["period"] == "annual"

    quarterly = client.get(f"{statements_url}?period=quarterly", headers=hdr_a)
    assert quarterly.status_code == 200, quarterly.text
    assert quarterly.json()["period"] == "quarterly"
    assert [call[1] for call in statement_calls] == ["annual", "quarterly"]

    # Unsupported periods are rejected.
    assert client.get(f"{market_url}?period=2Y", headers=hdr_a).status_code == 400
    assert client.get(f"{statements_url}?period=monthly", headers=hdr_a).status_code == 400



def test_worker_persists_retry_and_terminal_failure(isolated_env, monkeypatch) -> None:
    client, SessionLocal, worker = isolated_env
    auth = _register_and_auth(
        client, "Retry User", "retry@example.com", "Password!123"
    )

    response = client.post(
        "/api/v1/research-tasks",
        headers={"Authorization": auth["Authorization"]},
        json={
            "ticker": "RELIANCE",
            "companyName": "Reliance Industries Limited",
            "exchange": "NSE",
            "providerSymbol": "RELIANCE.NS",
            "currency": "INR",
            "period": "1Y",
            "dataSourceMode": "demo",
            "idempotencyKey": "retry-persistence-001",
        },
    )
    assert response.status_code == 201, response.text
    task_id = response.json()["taskId"]

    # Two total attempts make the retry and terminal-failure paths deterministic.
    with SessionLocal() as db:
        task = db.get(ResearchTask, task_id)
        assert task is not None
        task.max_attempts = 2
        db.commit()

    from app.workers import durable_worker as worker_module

    async def fail_workflow(*args, **kwargs):
        raise RuntimeError("simulated transient workflow outage")

    monkeypatch.setattr(
        worker_module, "execute_supervisor_workflow", fail_workflow
    )

    # First attempt must persist a queued retry with a future retry timestamp.
    assert asyncio.run(worker.process_single_task()) is True

    with SessionLocal() as db:
        task = db.get(ResearchTask, task_id)
        assert task is not None
        assert task.status == "queued"
        assert task.attempt_count == 1
        assert task.last_error_category == "transient_worker_error"
        assert task.next_retry_at is not None
        assert task.error_summary
        assert task.lease_owner is None
        assert task.lease_expires_at is None
        assert task.completed_at is None

        # Make the retry immediately eligible without waiting for backoff.
        task.next_retry_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()

    # Second attempt exhausts max_attempts and must persist terminal failure.
    assert asyncio.run(worker.process_single_task()) is True

    with SessionLocal() as db:
        task = db.get(ResearchTask, task_id)
        assert task is not None
        assert task.status == "failed"
        assert task.attempt_count == 2
        assert task.last_error_category == "worker_exception"
        assert task.error_summary
        assert task.lease_owner is None
        assert task.lease_expires_at is None
        assert task.completed_at is not None

        error_events = db.scalars(
            select(TaskEvent).where(
                TaskEvent.task_id == task_id,
                TaskEvent.event_type == "error",
            )
        ).all()
        assert len(error_events) == 2



def test_health_endpoint_exposes_minimal_status(isolated_env) -> None:
    client, _, _ = isolated_env
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == {"status", "service", "timestamp"}
    assert payload["status"] == "ok"
    assert payload["service"] == "stockpilot-fastapi"
    assert payload["timestamp"]
