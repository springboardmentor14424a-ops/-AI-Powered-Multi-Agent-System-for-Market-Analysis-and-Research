import uuid
import psycopg2
from fastapi.testclient import TestClient

from main import app
from config import settings


def run_multi_watchlist_test():
    test_email = f"wl_test_{uuid.uuid4().hex[:8]}@example.com"
    print("=" * 70)
    print("VERIFICATION SUITE: MULTI-WATCHLISTS & COMPANY LINE CHART COMPARISON")
    print("=" * 70)

    try:
        with TestClient(app) as client:
            # 1. Register & login isolated test user
            reg = client.post("/api/auth/register", json={
                "full_name": "Watchlist Tester",
                "email": test_email,
                "password": "TestPassword123!",
                "confirm_password": "TestPassword123!",
            })
            assert reg.status_code == 201, f"Register failed: {reg.text}"

            login = client.post("/api/auth/login", json={
                "email": test_email,
                "password": "TestPassword123!",
            })
            assert login.status_code == 200, f"Login failed: {login.text}"
            token = login.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            # 2. Fetch initial watchlists (auto-creates Default Watchlist)
            r_lists = client.get("/api/watchlist/lists", headers=headers)
            assert r_lists.status_code == 200
            lists = r_lists.json()
            assert len(lists) >= 1
            print(f"  [PASS] Auto-created default watchlist: '{lists[0]['name']}' (id={lists[0]['id']})")

            # 3. Create two distinct watchlists
            r_wl1 = client.post("/api/watchlist/lists", headers=headers, json={
                "name": "Indian IT Leaders",
                "description": "Large cap IT firms",
            })
            assert r_wl1.status_code == 201, r_wl1.text
            wl1_id = r_wl1.json()["id"]

            r_wl2 = client.post("/api/watchlist/lists", headers=headers, json={
                "name": "US Mega Tech",
                "description": "US software and hardware leaders",
            })
            assert r_wl2.status_code == 201, r_wl2.text
            wl2_id = r_wl2.json()["id"]
            print(f"  [PASS] Created multiple watchlists: id={wl1_id}, id={wl2_id}")

            # 4. Add different companies AND shared ticker (AAPL) across multiple watchlists
            for wl_id, stocks in [
                (wl1_id, [("TCS.NS", "Tata Consultancy Services", "NSE"), ("INFY.NS", "Infosys Limited", "NSE"), ("AAPL", "Apple Inc.", "NASDAQ")]),
                (wl2_id, [("AAPL", "Apple Inc.", "NASDAQ"), ("MSFT", "Microsoft Corp.", "NASDAQ")]),
            ]:
                for tkr, cname, mkt in stocks:
                    add_r = client.post("/api/watchlist", headers=headers, json={
                        "ticker": tkr,
                        "company_name": cname,
                        "market": mkt,
                        "watchlist_id": wl_id,
                    })
                    assert add_r.status_code == 201, add_r.text

            # Verify each watchlist contains its own companies (including shared AAPL across lists)
            r_all = client.get("/api/watchlist/lists", headers=headers)
            assert r_all.status_code == 200
            by_id = {w["id"]: w for w in r_all.json()}
            assert {s["ticker"] for s in by_id[wl1_id]["stocks"]} == {"TCS.NS", "INFY.NS", "AAPL"}
            assert {s["ticker"] for s in by_id[wl2_id]["stocks"]} == {"AAPL", "MSFT"}
            print("  [PASS] Verified distinct & shared companies saved across separate watchlists")

            # 5. Rename watchlist 1
            r_patch = client.patch(f"/api/watchlist/lists/{wl1_id}", headers=headers, json={"name": "NIFTY IT Giants"})
            assert r_patch.status_code == 200
            assert r_patch.json()["name"] == "NIFTY IT Giants"
            print("  [PASS] Renamed watchlist successfully")

            # 6. Company comparison line chart endpoint
            r_cmp1 = client.get(f"/api/watchlist/lists/{wl1_id}/compare?period=6mo", headers=headers)
            assert r_cmp1.status_code == 200, r_cmp1.text
            cmp1 = r_cmp1.json()
            assert cmp1["watchlist_name"] == "NIFTY IT Giants"
            assert len(cmp1["series"]) == 3
            assert len(cmp1["dates"]) >= 100
            assert len(cmp1["forecast_dates"]) >= 5
            assert "Technical indicators describe historical market conditions" in cmp1["warning"]
            for s in cmp1["series"]:
                assert len(s["points"]) == len(cmp1["dates"])
                assert len(s["forecast_points"]) in (5, 21)
                assert s["recommended_horizon"] in ("1 Month (21D)", "1 Week (5D)")
            print(
                f"  [PASS] Comparison line chart for '{cmp1['watchlist_name']}': "
                f"{[s['ticker'] + ': ' + str(s['period_return_pct']) + '%' for s in cmp1['series']]} "
                f"({len(cmp1['dates'])} aligned dates)"
            )

            # 7. Delete second watchlist
            r_del = client.delete(f"/api/watchlist/lists/{wl2_id}", headers=headers)
            assert r_del.status_code == 204
            print("  [PASS] Deleted watchlist successfully")

    finally:
        db_url = settings.DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
        conn = psycopg2.connect(db_url)
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("DELETE FROM users WHERE email LIKE 'wl_test_%@example.com'")
        conn.close()

    print("=" * 70)
    print("ALL MULTI-WATCHLIST & COMPARISON CHECKS PASSED!")
    print("=" * 70)


if __name__ == "__main__":
    run_multi_watchlist_test()
