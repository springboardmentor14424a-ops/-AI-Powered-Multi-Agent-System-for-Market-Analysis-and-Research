import os

# Must be set BEFORE the app is imported. Tests use an in-memory SQLite DB.
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SECRET_KEY"] = "test-secret-key-for-pytest-only-0123456789"
os.environ["RESEARCH_STUB_DELAY_SECONDS"] = "0"
os.environ["YAHOO_SEARCH_ENABLED"] = "false"  # tests never call the network

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import fundamentals, market_data
from app.database import Base, engine
from app.main import app


def make_price_frame(days: int = 30) -> pd.DataFrame:
    idx = pd.bdate_range("2026-10-01", periods=days)
    base = [100.0 + i for i in range(days)]
    return pd.DataFrame(
        {
            "Open": base,
            "High": [b + 2 for b in base],
            "Low": [b - 2 for b in base],
            "Close": [b + 1 for b in base],
            "Volume": [1000 + 10 * i for i in range(days)],
        },
        index=idx,
    )


def fake_fundamentals_raw(symbol: str = "TEST", frequency: str = "annual") -> dict:
    cols = pd.to_datetime(["2026-03-31", "2025-03-31"])
    income = pd.DataFrame(
        {cols[0]: [1000.0, 200.0], cols[1]: [900.0, float("nan")]}, index=["Total Revenue", "Net Income"]
    )
    balance = pd.DataFrame(
        {cols[0]: [5000.0, 1200.0], cols[1]: [4500.0, 1100.0]}, index=["Total Assets", "Total Debt"]
    )
    cash = pd.DataFrame({cols[0]: [300.0], cols[1]: [250.0]}, index=["Operating Cash Flow"])
    info = {
        "longName": "Test Co", "sector": "Technology", "industry": "Software", "country": "India",
        "marketCap": 123456789, "trailingPE": 22.5, "fullTimeEmployees": 1000,
        "longBusinessSummary": "Makes things.", "currency": "INR", "financialCurrency": "INR",
    }
    return {
        "data": {"info": info, "income_statement": income, "balance_sheet": balance, "cash_flow": cash},
        "errors": {},
    }


@pytest.fixture(autouse=True)
def fake_providers(monkeypatch):
    """Tests never call Yahoo: prices and fundamentals come from deterministic fakes."""
    monkeypatch.setattr(market_data, "_download", lambda symbol, period: make_price_frame())
    monkeypatch.setattr(fundamentals, "_fetch_raw", fake_fundamentals_raw)
    market_data.clear_cache()
    fundamentals.clear_cache()
    yield
    market_data.clear_cache()
    fundamentals.clear_cache()


@pytest.fixture()
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as c:
        yield c


def register(client, email="alice@gmail.com", password="Passw0rd123", name="Alice Test"):
    return client.post(
        "/api/auth/register",
        json={"full_name": name, "email": email, "password": password, "confirm_password": password},
    )


def login(client, email="alice@gmail.com", password="Passw0rd123"):
    """Logs in; returns headers containing the CSRF token for state-changing requests."""
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"X-CSRF-Token": r.json()["csrf_token"]}


@pytest.fixture()
def alice(client):
    register(client)
    return login(client)
