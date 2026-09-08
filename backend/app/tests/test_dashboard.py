import pytest
from httpx import AsyncClient, ASGITransport
from motor.motor_asyncio import AsyncIOMotorClient

from app.main import app
from app.database import db
from app.config import settings
from app.services.rate_limiter import limiter

TEST_MONGODB_URI = "mongodb://localhost:27017"
TEST_DATABASE_NAME = "women_safety_test"


@pytest.fixture(autouse=True)
async def setup_db():
    settings.DATABASE_NAME = TEST_DATABASE_NAME
    db.client = AsyncIOMotorClient(TEST_MONGODB_URI)
    limiter.reset()

    test_db = db.client[TEST_DATABASE_NAME]
    await test_db.users.delete_many({})
    await test_db.emergency_contacts.delete_many({})
    await test_db.emergency_events.delete_many({})
    await test_db.sos_evidence.delete_many({})
    await test_db.sos_locations.delete_many({})
    await test_db.notification_logs.delete_many({})

    yield

    db.client.close()
    db.client = None


def get_async_client():
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://test")


async def create_user_and_login(ac: AsyncClient, name: str, email: str):
    await ac.post("/auth/register", json={
        "name": name,
        "email": email,
        "password": "Password123@"
    })
    res = await ac.post("/auth/login", json={
        "email": email,
        "password": "Password123@"
    })
    return res.json()["access_token"]


@pytest.mark.asyncio
async def test_active_emergency_and_history_flow():
    async with get_async_client() as ac:
        token = await create_user_and_login(ac, "Dashboard User", "dash@test.com")
        headers = {"Authorization": f"Bearer {token}"}

        # 1. Check active when none active
        res_none = await ac.get("/sos/active", headers=headers)
        assert res_none.status_code == 200
        assert res_none.json()["active"] is False

        # 2. Add emergency contact
        await ac.post("/contacts", json={
            "name": "Emergency Mom",
            "phone": "+919876543210",
            "relationship": "Mother"
        }, headers=headers)

        # 3. Activate SOS #1
        act_res1 = await ac.post("/sos/activate", json={"latitude": 12.9716, "longitude": 77.5946}, headers=headers)
        assert act_res1.status_code == 200
        event_id1 = act_res1.json()["event_id"]

        # Update location
        await ac.post(f"/sos/{event_id1}/location", json={"latitude": 12.9720, "longitude": 77.5950}, headers=headers)

        # Check active endpoint
        res_act = await ac.get("/sos/active", headers=headers)
        assert res_act.status_code == 200
        data_act = res_act.json()
        assert data_act["active"] is True
        assert data_act["event_id"] == event_id1
        assert data_act["location_count"] >= 1
        assert "duration_seconds" in data_act

        # Cancel SOS #1
        await ac.post("/sos/cancel", headers=headers)

        # 4. Activate SOS #2
        act_res2 = await ac.post("/sos/activate", json={"latitude": 13.0827, "longitude": 80.2707}, headers=headers)
        event_id2 = act_res2.json()["event_id"]

        # 5. Fetch History (page 1, limit 10)
        hist_res = await ac.get("/sos/history?page=1&limit=10", headers=headers)
        assert hist_res.status_code == 200
        hist_data = hist_res.json()
        assert hist_data["success"] is True
        assert hist_data["total_count"] == 2
        assert len(hist_data["events"]) == 2
        # Most recent first
        assert hist_data["events"][0]["event_id"] == event_id2
        assert hist_data["events"][0]["status"] == "ACTIVE"
        assert hist_data["events"][1]["event_id"] == event_id1
        assert hist_data["events"][1]["status"] == "CANCELLED"

        # 6. Fetch Event Detail
        detail_res = await ac.get(f"/sos/events/{event_id1}", headers=headers)
        assert detail_res.status_code == 200
        detail_data = detail_res.json()
        assert detail_data["id"] == event_id1
        assert detail_data["status"] == "CANCELLED"
        assert len(detail_data["locations"]) >= 2
        assert len(detail_data["notifications"]) >= 1
        assert "duration_seconds" in detail_data

        # 7. Fetch Timeline
        timeline_res = await ac.get(f"/sos/events/{event_id1}/timeline", headers=headers)
        assert timeline_res.status_code == 200
        tl_data = timeline_res.json()
        assert tl_data["event_id"] == event_id1
        assert tl_data["count"] >= 3
        types = [item["type"] for item in tl_data["timeline"]]
        assert "SOS_ACTIVATED" in types
        assert "LOCATION_UPDATED" in types
        assert "NOTIFICATION_DISPATCHED" in types
        assert "SOS_RESOLVED" in types


@pytest.mark.asyncio
async def test_dashboard_cross_user_isolation():
    async with get_async_client() as ac:
        token_a = await create_user_and_login(ac, "User A", "user_a_dash@test.com")
        headers_a = {"Authorization": f"Bearer {token_a}"}

        token_b = await create_user_and_login(ac, "User B", "user_b_dash@test.com")
        headers_b = {"Authorization": f"Bearer {token_b}"}

        # User A activates SOS
        act_res = await ac.post("/sos/activate", json={"latitude": 12.9716, "longitude": 77.5946}, headers=headers_a)
        event_id_a = act_res.json()["event_id"]

        # User B should have NO active SOS
        act_b = await ac.get("/sos/active", headers=headers_b)
        assert act_b.json()["active"] is False

        # User B should have EMPTY history
        hist_b = await ac.get("/sos/history", headers=headers_b)
        assert hist_b.json()["total_count"] == 0
        assert len(hist_b.json()["events"]) == 0

        # User B attempting to view User A's event detail -> 403 Forbidden
        det_b = await ac.get(f"/sos/events/{event_id_a}", headers=headers_b)
        assert det_b.status_code == 403

        # User B attempting to view User A's timeline -> 403 Forbidden
        tl_b = await ac.get(f"/sos/events/{event_id_a}/timeline", headers=headers_b)
        assert tl_b.status_code == 403

        # Non-existent event returns 404
        det_404 = await ac.get("/sos/events/non-existent-uuid-123", headers=headers_a)
        assert det_404.status_code == 404

        # Unauthenticated request returns 401
        unauth = await ac.get("/sos/history")
        assert unauth.status_code == 401
