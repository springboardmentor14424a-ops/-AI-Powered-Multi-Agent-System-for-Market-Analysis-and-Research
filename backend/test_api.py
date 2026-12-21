import pytest
from fastapi.testclient import TestClient

from server import app
import supervisor

client = TestClient(app)


def test_backend_is_running():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


# Every private feature must refuse someone who is not logged in
PRIVATE = [
    ("get", "/api/me"),
    ("put", "/api/me/preferences"),
    ("get", "/api/watchlist"),
    ("get", "/api/watchlist/forecast"),
    ("post", "/api/watchlist"),
    ("delete", "/api/watchlist/1"),
    ("post", "/api/research-tasks"),
    ("get", "/api/research-history"),
    ("get", "/api/stocks/search?q=rel"),
    ("get", "/api/stocks/RELIANCE.NS/history"),
    ("get", "/api/stocks/RELIANCE.NS/profile"),
    ("get", "/api/stocks/RELIANCE.NS/financials"),
    ("get", "/api/stocks/RELIANCE.NS/fundamental-analysis"),
    ("get", "/api/stocks/RELIANCE.NS/technical-analysis"),
    ("get", "/api/stocks/RELIANCE.NS/news-analysis"),
    ("get", "/api/stocks/RELIANCE.NS/risk-analysis"),
    ("get", "/api/research-tasks/1/progress"),
    ("post", "/api/research-tasks/1/run"),
    ("get", "/api/research-tasks/1/report"),
    ("post", "/api/research-tasks/1/report"),
]


@pytest.mark.parametrize("method,path", PRIVATE)
def test_needs_login(method, path):
    response = client.request(method.upper(), path)
    assert response.status_code in (401, 403)


def test_wrong_password_is_rejected():
    response = client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "WrongPassword123!"},
    )
    assert response.status_code == 401


def test_empty_registration_is_rejected():
    response = client.post("/api/auth/register", json={})
    assert response.status_code == 422


def test_supervisor_runs_all_four_agents():
    output = supervisor.run_supervisor("RELIANCE.NS", "NSE", "", on_progress=lambda rows: None)
    sections = output["report"]["sections"]
    assert set(sections) == {"fundamental", "technical", "news", "risk"}
    for section in sections.values():
        assert section["status"] in ("ok", "unavailable")
        assert section["attempts"] >= 1
        