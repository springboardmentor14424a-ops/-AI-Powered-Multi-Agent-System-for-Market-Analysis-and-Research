import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.deps import get_current_user
from app.main import app
from app.models import User
from app.routers import watchlist as watchlist_router


@pytest.fixture()
def client(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()
    u1 = User(full_name="User One", email="u1@example.com", password_hash="x")
    u2 = User(full_name="User Two", email="u2@example.com", password_hash="x")
    db.add_all([u1, u2])
    db.commit()
    db.refresh(u1)
    db.refresh(u2)
    db.close()

    active_user = {"id": u1.user_id}

    def override_get_db():
        s = TestingSessionLocal()
        try:
            yield s
        finally:
            s.close()

    def override_get_current_user():
        s = TestingSessionLocal()
        try:
            return s.get(User, active_user["id"])
        finally:
            s.close()

    monkeypatch.setattr(
        watchlist_router.market_data,
        "fetch_history",
        lambda ticker, market, period: {"symbol": ticker, "prices": [{"close": 100.0}]},
    )

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user

    with TestClient(app) as tc:
        tc.active_user = active_user
        tc.u1_id = u1.user_id
        tc.u2_id = u2.user_id
        yield tc

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def test_lazy_default_list_created(client):
    r = client.get("/watchlist/lists")
    assert r.status_code == 200
    lists = r.json()
    assert len(lists) == 1
    assert lists[0]["name"] == "My Watchlist"
    assert lists[0]["item_count"] == 0


def test_create_rename_delete_watchlists(client):
    # Ensure default list exists
    default_id = client.get("/watchlist/lists").json()[0]["watchlist_id"]

    # Cannot delete the only list
    r = client.delete(f"/watchlist/lists/{default_id}")
    assert r.status_code == 400

    # Create second list
    r = client.post("/watchlist/lists", json={"name": "Tech Picks"})
    assert r.status_code == 201
    tech_id = r.json()["watchlist_id"]

    # Case-insensitive duplicate rejected
    r = client.post("/watchlist/lists", json={"name": "tech picks"})
    assert r.status_code == 400

    # Rename
    r = client.patch(f"/watchlist/lists/{tech_id}", json={"name": "US Tech"})
    assert r.status_code == 200
    assert r.json()["name"] == "US Tech"

    # Rename to existing name (case-insensitive) rejected
    r = client.patch(f"/watchlist/lists/{tech_id}", json={"name": "my watchlist"})
    assert r.status_code == 400

    # Delete non-last list succeeds
    r = client.delete(f"/watchlist/lists/{tech_id}")
    assert r.status_code == 204
    assert len(client.get("/watchlist/lists").json()) == 1


def test_list_cap_of_ten(client):
    client.get("/watchlist/lists")  # creates 1st
    for i in range(2, 11):
        r = client.post("/watchlist/lists", json={"name": f"List {i}"})
        assert r.status_code == 201
    r = client.post("/watchlist/lists", json={"name": "List 11"})
    assert r.status_code == 400


def test_add_move_and_duplicate_across_lists(client):
    l1 = client.get("/watchlist/lists").json()[0]["watchlist_id"]
    l2 = client.post("/watchlist/lists", json={"name": "India"}).json()["watchlist_id"]

    # Add AAPL to default list (omitting watchlist_id uses first list)
    r = client.post("/watchlist", json={"ticker": "AAPL"})
    assert r.status_code == 201
    stock_id = r.json()["saved_stock_id"]
    assert r.json()["watchlist_id"] == l1

    # Duplicate in same list rejected with list name
    r = client.post("/watchlist", json={"ticker": "AAPL", "watchlist_id": l1})
    assert r.status_code == 400
    assert 'Already in your watchlist "My Watchlist"' in r.json()["detail"]

    # Same ticker allowed in a different list
    r = client.post("/watchlist", json={"ticker": "AAPL", "watchlist_id": l2})
    assert r.status_code == 201

    # Moving duplicate into l2 fails
    r = client.patch(f"/watchlist/{stock_id}", json={"watchlist_id": l2})
    assert r.status_code == 400

    # Add MSFT to l1 and move to l2
    msft = client.post("/watchlist", json={"ticker": "MSFT", "watchlist_id": l1}).json()
    r = client.patch(f"/watchlist/{msft['saved_stock_id']}", json={"watchlist_id": l2})
    assert r.status_code == 200
    assert r.json()["watchlist_id"] == l2

    l2_tickers = [s["ticker"] for s in client.get(f"/watchlist?watchlist_id={l2}").json()]
    assert set(l2_tickers) == {"AAPL", "MSFT"}


def test_stock_cap_of_fifty(client):
    l1 = client.get("/watchlist/lists").json()[0]["watchlist_id"]
    for i in range(50):
        r = client.post("/watchlist", json={"ticker": f"T{i}", "watchlist_id": l1})
        assert r.status_code == 201
    r = client.post("/watchlist", json={"ticker": "T50", "watchlist_id": l1})
    assert r.status_code == 400


def test_privacy_other_user_cannot_access_list_or_stock(client):
    l1 = client.get("/watchlist/lists").json()[0]["watchlist_id"]
    stock = client.post("/watchlist", json={"ticker": "AAPL", "watchlist_id": l1}).json()

    # Switch to user 2
    client.active_user["id"] = client.u2_id
    assert client.get(f"/watchlist?watchlist_id={l1}").status_code == 404
    assert client.patch(f"/watchlist/lists/{l1}", json={"name": "Hacked"}).status_code == 404
    assert client.delete(f"/watchlist/lists/{l1}").status_code == 404
    assert client.delete(f"/watchlist/{stock['saved_stock_id']}").status_code == 404

    l2_u2 = client.get("/watchlist/lists").json()[0]["watchlist_id"]
    assert client.patch(
        f"/watchlist/{stock['saved_stock_id']}", json={"watchlist_id": l2_u2}
    ).status_code == 404
