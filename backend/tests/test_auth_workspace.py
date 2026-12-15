import secrets
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes import auth
from app.core.config import Settings
from app.db.models import Base, ResearchTask, SearchEntry, User
from app.main import create_app
from app.market_data.company import Listing, SearchResults
from app.market_data.yahoo_company import YahooCompanyProvider

API = "/api/v1"
PASSWORD = "workspace test password"


@pytest.fixture
def client(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr("app.main.configure_sessions", lambda settings: sessions)
    settings = Settings(_env_file=None, database_url=None, jwt_secret=secrets.token_urlsafe(48),
                        google_client_id="google-test", apple_client_id="apple-test")
    app = create_app(settings)
    with TestClient(app) as client:
        yield client


def register(client, email, password=PASSWORD):
    return client.post(API + "/auth/register", json=dict(email=email, password=password))


def login(client, email, password=PASSWORD):
    return client.post(API + "/auth/login", json=dict(email=email, password=password))


def account(client, email):
    assert register(client, email).status_code == 201
    response = login(client, email)
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_password_auth(client):
    headers = account(client, "Analyst@example.com")
    assert register(client, "ANALYST@example.com").status_code == 409
    assert register(client, "wrong", "short").status_code == 422
    invalid = register(client, "good@example.com", "short")
    assert invalid.status_code == 422 and "short" not in invalid.text
    with client.app.state.session_factory() as db:
        stored = db.scalar(select(User))
        assert stored.password_hash.startswith("$argon2id$") and PASSWORD not in stored.password_hash
    assert login(client, "Analyst@example.com", "incorrect").status_code == 401
    assert login(client, "unknown@example.com").status_code == 401
    response = client.get(API + "/auth/me", headers=headers)
    assert response.json() == {"email": "analyst@example.com", "user_id": 1}


def test_jwt_verification(client):
    token = account(client, "analyst@example.com")["Authorization"].split()[1]
    key = client.app.state.settings.jwt_secret.get_secret_value()
    claims = jwt.decode(token, key, algorithms=["HS256"], audience="stock-research-api")
    expired = datetime.now(UTC) - timedelta(seconds=5)
    cases = [
        jwt.encode({**claims, "exp": expired}, key, algorithm="HS256"),
        jwt.encode({**claims, "aud": "another-api"}, key, algorithm="HS256"),
        jwt.encode({**claims, "sub": "200"}, key, algorithm="HS256"),
        jwt.encode(claims, secrets.token_urlsafe(48), algorithm="HS256"),
    ]
    for bad in cases:
        response = client.get(API + "/workspace/tasks", headers={"Authorization": "Bearer " + bad})
        assert response.status_code == 401 and response.headers["www-authenticate"] == "Bearer"
    assert client.get(API + "/workspace/search-history").status_code == 401


def test_workspace_isolation(client):
    alice = account(client, "alice@example.com")
    bob = account(client, "bob@example.com")
    path = API + "/workspace"
    stock = {"ticker": "tcs.ns", "market": "NSE"}
    prefs = {"preferred_market": "NSE", "preferred_period": "1y"}
    assert client.patch(path + "/preferences", json=prefs, headers=alice).json() == prefs
    assert client.get(path + "/preferences", headers=bob).json()["preferred_market"] is None
    task = client.post(path + "/tasks", json=stock, headers=alice)
    assert task.status_code == 201
    assert task.json()["status"] == "pending" and task.json()["requested_period"] == "1y"
    task_url = path + "/tasks/" + str(task.json()["task_id"])
    assert client.get(task_url, headers=alice).status_code == 200
    assert client.get(task_url, headers=bob).status_code == 404
    assert client.get(path + "/tasks", headers=bob).json() == []
    assert client.post(path + "/tasks", json={**stock, "user_id": 2}, headers=alice).status_code == 422
    saved = path + "/saved-stocks"
    item = client.post(saved, json=stock, headers=alice)
    assert item.status_code == 201 and item.json()["ticker"] == "TCS"
    assert client.post(saved, json={**stock, "ticker": "TCS"}, headers=alice).status_code == 409
    assert client.get(saved, headers=bob).json() == []
    assert client.post(saved, json=stock, headers=bob).status_code == 201
    item_url = saved + "/" + str(item.json()["saved_stock_id"])
    assert client.delete(item_url, headers=bob).status_code == 404
    assert client.delete(item_url, headers=alice).status_code == 204
    assert client.get(saved, headers=alice).json() == []


def test_signed_in_search_history(client):
    alice = account(client, "alice@example.com")
    bob = account(client, "bob@example.com")
    provider = Mock()
    provider.search.return_value = SearchResults(results=[], source_url="https://example.com",
                                                 retrieved_at=datetime.now(UTC))
    client.app.dependency_overrides[YahooCompanyProvider] = lambda: provider
    search = API + "/market-data/search"
    history = API + "/workspace/search-history"
    assert client.get(search, params={"q": "public"}).status_code == 200
    assert client.get(search, params={"q": "private", "market": "NSE"}, headers=alice).status_code == 200
    provider.search.return_value.results = [
        Listing(ticker="TCS", provider_symbol="TCS.NS", exchange="NSE", company_name="Tata Consultancy Services")
    ]
    matches = client.get(search, params={"q": "tata"}, headers=alice)
    assert matches.status_code == 200 and len(matches.json()["results"]) == 1
    assert client.get(search, params={"q": "bad"}, headers={"Authorization": "Bearer bad"}).status_code == 401
    provider.search.side_effect = TimeoutError()
    assert client.get(search, params={"q": "failed"}, headers=alice).status_code == 502
    assert [(row["query"], row["market"]) for row in client.get(history, headers=alice).json()] == [
        ("tata", None), ("private", "NSE"),
    ]
    assert client.get(history, headers=bob).json() == []
    with client.app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(SearchEntry)) == 2
        assert db.scalar(select(func.count()).select_from(ResearchTask)) == 0


def test_delete_and_clear_private_search_history(client):
    alice = account(client, "alice@example.com")
    bob = account(client, "bob@example.com")
    history = API + "/workspace/search-history"
    with client.app.state.session_factory() as db:
        for email, queries in [("alice@example.com", ["first", "second", "third"]), ("bob@example.com", ["private"])]:
            owner = db.scalar(select(User).where(User.email == email))
            db.add_all(SearchEntry(user_id=owner.user_id, query=query) for query in queries)
        db.commit()
    entries = client.get(history, headers=alice).json()
    assert [row["query"] for row in entries] == ["third", "second", "first"]
    entry = f"{history}/{entries[1]['search_id']}"
    assert client.delete(entry).status_code == 401
    assert client.delete(history).status_code == 401
    assert client.delete(entry, headers=bob).status_code == 404
    assert client.delete(entry, headers=alice).status_code == 204
    assert client.delete(entry, headers=alice).status_code == 404
    assert [row["query"] for row in client.get(history, headers=alice).json()] == ["third", "first"]
    assert client.delete(history, headers=alice).status_code == 204
    assert client.get(history, headers=alice).json() == []
    assert [row["query"] for row in client.get(history, headers=bob).json()] == ["private"]


@pytest.mark.parametrize("provider,issuer", [("google", "https://accounts.google.com"),
                                            ("apple", "https://appleid.apple.com")])
def test_oidc_identity(client, monkeypatch, provider, issuer):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    keys = Mock()
    keys.get_signing_key_from_jwt.return_value = SimpleNamespace(key=key.public_key())
    monkeypatch.setattr(auth, "provider_keys", lambda url: keys)
    now = datetime.now(UTC)
    claims = dict(iss=issuer, aud=provider + "-test", sub="provider-user", exp=now + timedelta(minutes=2),
                  iat=now, email="identity@example.com", email_verified=True)

    def exchange(payload):
        return client.post(API + "/auth/oidc/" + provider,
                           json={"id_token": jwt.encode(payload, key, algorithm="RS256")})

    assert exchange({**claims, "aud": "other"}).status_code == 401
    assert exchange({**claims, "email_verified": False}).status_code == 401
    assert exchange(claims).status_code == 200
    assert exchange({**claims, "sub": "different"}).status_code == 409
    del claims["email"]
    assert exchange(claims).status_code == 200
    assert login(client, "identity@example.com").status_code == 401
