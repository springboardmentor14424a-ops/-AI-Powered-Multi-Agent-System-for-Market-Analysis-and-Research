from fastapi.testclient import TestClient

from server import app

client = TestClient(app)


def test_backend_is_running():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_history_needs_login():
    response = client.get("/api/research-history")
    assert response.status_code in (401, 403)


def test_watchlist_needs_login():
    response = client.get("/api/watchlist")
    assert response.status_code in (401, 403)


def test_saved_report_needs_login():
    response = client.get("/api/research-tasks/23/report")
    assert response.status_code in (401, 403)


def test_wrong_password_is_rejected():
    response = client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "WrongPassword123!"},
    )
    assert response.status_code == 401
    