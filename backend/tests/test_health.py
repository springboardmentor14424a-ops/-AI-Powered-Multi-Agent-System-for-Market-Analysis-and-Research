import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.session import get_db
from app.main import create_app


@pytest.fixture
def application():
    return create_app(Settings(_env_file=None, database_url=None))


def test_health(application):
    with TestClient(application) as client:
        response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_db_without_configuration(application):
    with TestClient(application) as client:
        response = client.get("/api/v1/health/db")
    assert response.status_code == 503
    assert response.json() == {"detail": "Database configuration unavailable"}


def test_db_query(application):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})

    def local_session():
        with Session(engine) as session:
            yield session

    application.dependency_overrides[get_db] = local_session
    try:
        with TestClient(application) as client:
            response = client.get("/api/v1/health/db")
    finally:
        engine.dispose()
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}


def test_db_failure_is_sanitized(application, caplog):
    class UnavailableSession:
        def scalar(self, statement):
            raise OperationalError(str(statement), {}, Exception("sensitive-marker"))

    application.dependency_overrides[get_db] = UnavailableSession
    with TestClient(application) as client:
        response = client.get("/api/v1/health/db")
    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}
    assert "sensitive-marker" not in caplog.text
