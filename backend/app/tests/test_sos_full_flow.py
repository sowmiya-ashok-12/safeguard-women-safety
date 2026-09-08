import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.database import db
from app.config import settings
from motor.motor_asyncio import AsyncIOMotorClient

TEST_MONGODB_URI = "mongodb://localhost:27017"
TEST_DATABASE_NAME = "women_safety_test"

@pytest.fixture(autouse=True)
async def setup_db():
    settings.DATABASE_NAME = TEST_DATABASE_NAME
    db.client = AsyncIOMotorClient(TEST_MONGODB_URI)
    test_db = db.client[TEST_DATABASE_NAME]
    await test_db.users.delete_many({})
    await test_db.emergency_events.delete_many({})
    await test_db.emergency_contacts.delete_many({})
    await test_db.sos_locations.delete_many({})
    await test_db.sos_evidence.delete_many({})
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
        "password": "password123"
    })
    login_res = await ac.post("/auth/login", json={
        "email": email,
        "password": "password123"
    })
    return login_res.json()["access_token"]

@pytest.mark.asyncio
async def test_emergency_contacts_crud():
    async with get_async_client() as ac:
        token = await create_user_and_login(ac, "Contact Tester", "contacts@test.com")
        headers = {"Authorization": f"Bearer {token}"}

        # 1. Create Contact
        create_res = await ac.post("/contacts", json={
            "name": "Mom",
            "phone": "+919876543210",
            "relationship": "Parent"
        }, headers=headers)
        assert create_res.status_code == 201
        contact_id = create_res.json()["id"]
        assert create_res.json()["name"] == "Mom"

        # 2. Get Contacts
        get_res = await ac.get("/contacts", headers=headers)
        assert get_res.status_code == 200
        assert len(get_res.json()) == 1

        # 3. Update Contact
        update_res = await ac.put(f"/contacts/{contact_id}", json={
            "name": "Mother (Emergency)"
        }, headers=headers)
        assert update_res.status_code == 200
        assert update_res.json()["name"] == "Mother (Emergency)"

        # 4. Delete Contact
        delete_res = await ac.delete(f"/contacts/{contact_id}", headers=headers)
        assert delete_res.status_code == 200

        # Verify Empty
        get_empty_res = await ac.get("/contacts", headers=headers)
        assert len(get_empty_res.json()) == 0

@pytest.mark.asyncio
async def test_full_sos_lifecycle():
    async with get_async_client() as ac:
        token = await create_user_and_login(ac, "SOS Runner", "runner@test.com")
        headers = {"Authorization": f"Bearer {token}"}

        # Add emergency contact
        await ac.post("/contacts", json={
            "name": "Guardian",
            "phone": "+919876543210",
            "relationship": "Family"
        }, headers=headers)

        # 1. Activate SOS
        activate_res = await ac.post("/sos/activate", json={
            "latitude": 13.0827,
            "longitude": 80.2707
        }, headers=headers)
        assert activate_res.status_code == 200
        sos_data = activate_res.json()
        assert sos_data["status"] == "ACTIVE"
        event_id = sos_data["event_id"]
        tracking_token = sos_data["tracking_token"]

        # 2. Query SOS status
        status_res = await ac.get("/sos/status", headers=headers)
        assert status_res.status_code == 200
        assert status_res.json()["active"] is True
        assert status_res.json()["event_id"] == event_id

        # 3. Send Location Update
        loc_res = await ac.post(f"/sos/{event_id}/location", json={
            "latitude": 13.0830,
            "longitude": 80.2710
        }, headers=headers)
        assert loc_res.status_code == 200

        # 4. Emergency Contact tracks event via JSON
        track_json_res = await ac.get(f"/sos/track/{tracking_token}", headers={"Accept": "application/json"})
        assert track_json_res.status_code == 200
        track_data = track_json_res.json()
        assert track_data["status"] == "ACTIVE"
        assert track_data["user_name"] == "SOS Runner"
        assert len(track_data["locations"]) >= 2

        # 5. Emergency Contact opens link in Browser (HTML)
        track_html_res = await ac.get(f"/sos/track/{tracking_token}", headers={"Accept": "text/html"})
        assert track_html_res.status_code == 200
        assert "safeguard live tracking" in track_html_res.text.lower()
        assert "leaflet" in track_html_res.text.lower()


        # 6. Upload Emergency Video
        video_content = b"\x00\x00\x00\x18ftypmp42" + (b"E" * 2000)
        files = {"file": ("sos_emergency.mp4", video_content, "video/mp4")}
        upload_res = await ac.post(f"/sos/{event_id}/video", files=files, headers=headers)
        assert upload_res.status_code == 200

        # Verify video appears in tracking data
        track_after_video = await ac.get(f"/sos/track/{tracking_token}", headers={"Accept": "application/json"})
        assert len(track_after_video.json()["evidence"]) > 0

        # 7. Cancel SOS
        cancel_res = await ac.post("/sos/cancel", headers=headers)
        assert cancel_res.status_code == 200
        assert cancel_res.json()["status"] == "CANCELLED"

        # Verify status is now cancelled
        status_after_cancel = await ac.get("/sos/status", headers=headers)
        assert status_after_cancel.json()["active"] is False

        # 8. Verify further location updates are rejected after cancellation
        post_cancel_loc = await ac.post(f"/sos/{event_id}/location", json={
            "latitude": 13.0840,
            "longitude": 80.2720
        }, headers=headers)
        assert post_cancel_loc.status_code == 400
        assert "Cannot update location for resolved SOS session" in post_cancel_loc.json()["detail"]

        # 9. Verify resolved tracking page HTML shows 'Emergency Resolved'
        resolved_html = await ac.get(f"/sos/track/{tracking_token}", headers={"Accept": "text/html"})
        assert resolved_html.status_code == 200
        assert "Emergency Resolved" in resolved_html.text
        assert "Live location tracking has ended" in resolved_html.text

        # 10. Verify invalid tracking token returns 404
        invalid_track = await ac.get("/sos/track/invalid-non-existent-token", headers={"Accept": "application/json"})
        assert invalid_track.status_code == 404

@pytest.mark.asyncio
async def test_websocket_security_and_lifecycle():
    from app.routes.sos import websocket_endpoint, manager
    from fastapi import WebSocketDisconnect

    class MockWebSocket:
        def __init__(self):
            self.accepted = False
            self.closed = False
            self.close_code = None
            self.close_reason = None
            self.sent_messages = []

        async def accept(self):
            self.accepted = True

        async def close(self, code=1000, reason=None):
            self.closed = True
            self.close_code = code
            self.close_reason = reason

        async def send_json(self, data):
            self.sent_messages.append(data)

        async def receive_text(self):
            raise WebSocketDisconnect()

    async with get_async_client() as ac:
        token = await create_user_and_login(ac, "WS Tester", "wstester@test.com")
        headers = {"Authorization": f"Bearer {token}"}

        # 1. Activate SOS
        activate_res = await ac.post("/sos/activate", json={
            "latitude": 12.9716,
            "longitude": 77.5946
        }, headers=headers)
        assert activate_res.status_code == 200
        tracking_token = activate_res.json()["tracking_token"]

    # 2. Invalid tracking token is rejected
    invalid_ws = MockWebSocket()
    await websocket_endpoint(invalid_ws, "nonexistent-invalid-token")
    assert invalid_ws.closed is True
    assert invalid_ws.close_code == 1008
    assert invalid_ws.accepted is False

    # 3. Valid tracking token connects & accepts
    valid_ws = MockWebSocket()
    await websocket_endpoint(valid_ws, tracking_token)
    assert valid_ws.accepted is True

    # 4. Broadcast receives live location
    await manager.connect(tracking_token, valid_ws)
    await manager.broadcast_location(tracking_token, {
        "type": "location_update",
        "latitude": 12.9720,
        "longitude": 77.5950
    })
    assert len(valid_ws.sent_messages) == 1
    assert valid_ws.sent_messages[0]["latitude"] == 12.9720
    manager.disconnect(tracking_token, valid_ws)

