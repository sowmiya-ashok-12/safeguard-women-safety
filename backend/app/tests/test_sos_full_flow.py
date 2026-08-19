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
        video_content = b"0000ftypmp42fakeemergencyvideobytes"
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
