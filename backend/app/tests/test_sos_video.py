import os
from urllib.parse import urlparse
import pytest
from unittest.mock import MagicMock, patch
from datetime import datetime, timezone, timedelta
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
    
    yield
    
    db.client.close()
    db.client = None

def get_async_client():
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://test")

async def create_user_and_login(ac: AsyncClient, name: str, email: str):
    reg_res = await ac.post("/auth/register", json={
        "name": name,
        "email": email,
        "password": "password123"
    })
    assert reg_res.status_code == 200
    login_res = await ac.post("/auth/login", json={
        "email": email,
        "password": "password123"
    })
    assert login_res.status_code == 200
    return login_res.json()["access_token"]

@pytest.mark.asyncio
async def test_public_uploads_removed():
    async with get_async_client() as ac:
        response = await ac.get("/uploads/anyfile.mp4")
        assert response.status_code == 404

@pytest.mark.asyncio
async def test_unauthenticated_video_access_rejected():
    async with get_async_client() as ac:
        response = await ac.get("/sos/some-event-id/video")
        assert response.status_code == 401

@pytest.mark.asyncio
async def test_nonexistent_sos_event_returns_404():
    async with get_async_client() as ac:
        token = await create_user_and_login(ac, "User 1", "user1@example.com")
        headers = {"Authorization": f"Bearer {token}"}
        response = await ac.get("/sos/nonexistent-event-id/video", headers=headers)
        assert response.status_code == 404

@pytest.mark.asyncio
async def test_sos_event_without_video_returns_404():
    async with get_async_client() as ac:
        token = await create_user_and_login(ac, "User 1", "user1@example.com")
        headers = {"Authorization": f"Bearer {token}"}
        
        # Activate SOS
        activate_res = await ac.post("/sos/activate", json={"latitude": 12.34, "longitude": 56.78}, headers=headers)
        assert activate_res.status_code == 200
        event_id = activate_res.json()["event_id"]
        
        # Try retrieving video before upload
        video_res = await ac.get(f"/sos/{event_id}/video", headers=headers)
        assert video_res.status_code == 404

@pytest.mark.asyncio
async def test_authenticated_owner_can_access_video_and_other_user_forbidden():
    async with get_async_client() as ac:
        owner_token = await create_user_and_login(ac, "Owner User", "owner@example.com")
        other_token = await create_user_and_login(ac, "Other User", "other@example.com")
        
        owner_headers = {"Authorization": f"Bearer {owner_token}"}
        other_headers = {"Authorization": f"Bearer {other_token}"}
        
        # Owner activates SOS
        activate_res = await ac.post("/sos/activate", json={"latitude": 12.34, "longitude": 56.78}, headers=owner_headers)
        assert activate_res.status_code == 200
        event_id = activate_res.json()["event_id"]
        
        # Upload valid MP4 video bytes
        valid_video_content = b"\x00\x00\x00\x18ftypmp42" + (b"V" * 2000)
        files = {"file": ("test_video.mp4", valid_video_content, "video/mp4")}
        
        upload_res = await ac.post(f"/sos/{event_id}/video", files=files, headers=owner_headers)
        assert upload_res.status_code == 200
        assert upload_res.json()["video_url"] == f"/sos/{event_id}/video"
        assert "access_url" in upload_res.json()
        assert "video_saved_path" not in upload_res.json()
        
        # Owner accesses their video
        get_res = await ac.get(f"/sos/{event_id}/video", headers=owner_headers)
        assert get_res.status_code == 200
        assert get_res.content == valid_video_content
        
        # Another user attempts access -> 403 Forbidden
        forbidden_res = await ac.get(f"/sos/{event_id}/video", headers=other_headers)
        assert forbidden_res.status_code == 403

@pytest.mark.asyncio
async def test_path_traversal_prevention():
    async with get_async_client() as ac:
        owner_token = await create_user_and_login(ac, "Owner User", "owner2@example.com")
        owner_headers = {"Authorization": f"Bearer {owner_token}"}
        
        activate_res = await ac.post("/sos/activate", json={"latitude": 12.34, "longitude": 56.78}, headers=owner_headers)
        assert activate_res.status_code == 200
        event_id = activate_res.json()["event_id"]
        
        # Directly manipulate database to point to path outside uploads directory
        test_db = db.client[TEST_DATABASE_NAME]
        outside_file = os.path.abspath(os.path.join(os.getcwd(), "..", "secret.txt"))
        await test_db.emergency_events.update_one(
            {"id": event_id},
            {"$set": {"video_saved_path": outside_file}}
        )
        
        # Attempt access -> 403 Access Denied
        get_res = await ac.get(f"/sos/{event_id}/video", headers=owner_headers)
        assert get_res.status_code == 403

@pytest.mark.asyncio
async def test_emergency_contact_token_valid_and_invalid():
    async with get_async_client() as ac:
        owner_token = await create_user_and_login(ac, "Owner User", "owner_contact@example.com")
        owner_headers = {"Authorization": f"Bearer {owner_token}"}
        
        activate_res = await ac.post("/sos/activate", json={"latitude": 12.34, "longitude": 56.78}, headers=owner_headers)
        event_id = activate_res.json()["event_id"]
        
        valid_video_content = b"\x00\x00\x00\x18ftypmp42" + (b"C" * 2000)
        files = {"file": ("test_video.mp4", valid_video_content, "video/mp4")}
        
        upload_res = await ac.post(f"/sos/{event_id}/video", files=files, headers=owner_headers)
        assert upload_res.status_code == 200
        upload_data = upload_res.json()
        
        access_url = upload_data["access_url"]
        
        # Valid unauthenticated access using token URL
        contact_res = await ac.get(access_url)
        assert contact_res.status_code == 200
        assert contact_res.content == valid_video_content
        
        # Invalid token -> 404
        invalid_res = await ac.get("/sos/video/access/invalid_token_123")
        assert invalid_res.status_code == 404

@pytest.mark.asyncio
async def test_emergency_contact_token_expired():
    async with get_async_client() as ac:
        owner_token = await create_user_and_login(ac, "Owner User", "owner_expired@example.com")
        owner_headers = {"Authorization": f"Bearer {owner_token}"}
        
        activate_res = await ac.post("/sos/activate", json={"latitude": 12.34, "longitude": 56.78}, headers=owner_headers)
        event_id = activate_res.json()["event_id"]
        
        valid_video_content = b"\x00\x00\x00\x18ftypmp42" + (b"E" * 2000)
        files = {"file": ("test_video.mp4", valid_video_content, "video/mp4")}
        upload_res = await ac.post(f"/sos/{event_id}/video", files=files, headers=owner_headers)
        access_url = upload_res.json()["access_url"]
        
        # Manually expire token in database
        test_db = db.client[TEST_DATABASE_NAME]
        past_time = datetime.now(timezone.utc) - timedelta(hours=25)
        await test_db.emergency_events.update_one(
            {"id": event_id},
            {"$set": {"video_token_expires_at": past_time}}
        )
        
        # Expired token access -> 410 Gone
        expired_res = await ac.get(access_url)
        assert expired_res.status_code == 410

@pytest.mark.asyncio
async def test_emergency_contact_token_revocation():
    async with get_async_client() as ac:
        owner_token = await create_user_and_login(ac, "Owner User", "owner_revoke@example.com")
        other_token = await create_user_and_login(ac, "Other User", "other_revoke@example.com")
        
        owner_headers = {"Authorization": f"Bearer {owner_token}"}
        other_headers = {"Authorization": f"Bearer {other_token}"}
        
        activate_res = await ac.post("/sos/activate", json={"latitude": 12.34, "longitude": 56.78}, headers=owner_headers)
        event_id = activate_res.json()["event_id"]
        
        valid_video_content = b"\x00\x00\x00\x18ftypmp42" + (b"R" * 2000)
        files = {"file": ("test_video.mp4", valid_video_content, "video/mp4")}
        upload_res = await ac.post(f"/sos/{event_id}/video", files=files, headers=owner_headers)
        access_url = upload_res.json()["access_url"]
        
        # Unrelated user attempts to revoke -> 403
        revoke_forbidden = await ac.post(f"/sos/{event_id}/video/revoke", headers=other_headers)
        assert revoke_forbidden.status_code == 403
        
        # Owner revokes token -> 200
        revoke_success = await ac.post(f"/sos/{event_id}/video/revoke", headers=owner_headers)
        assert revoke_success.status_code == 200
        
        # Contact attempts access after revocation -> 403 Revoked
        revoked_access_res = await ac.get(access_url)
        assert revoked_access_res.status_code == 403

@pytest.mark.asyncio
async def test_video_upload_notification_flow_and_no_raw_token_in_db():
    settings.TWILIO_ACCOUNT_SID = "AC123456789"
    settings.TWILIO_AUTH_TOKEN = "dummy_token"
    settings.TWILIO_FROM_NUMBER = "whatsapp:+14155238886"
    settings.PUBLIC_BASE_URL = "https://safeguard.example.com"

    mock_client = MagicMock()
    mock_messages = MagicMock()
    mock_client.messages = mock_messages

    with patch("twilio.rest.Client", return_value=mock_client):
        async with get_async_client() as ac:
            token = await create_user_and_login(ac, "Notify User", "notify@example.com")
            headers = {"Authorization": f"Bearer {token}"}
            
            # Add emergency contact
            await ac.post("/contacts", json={"name": "Guardian", "phone": "9876543210", "relationship": "Parent"}, headers=headers)
            
            # Activate SOS
            activate_res = await ac.post("/sos/activate", json={"latitude": 13.0827, "longitude": 80.2707}, headers=headers)
            event_id = activate_res.json()["event_id"]
            
            # Reset mock messages call count from activation notification
            mock_messages.create.reset_mock()
            
            # Upload video
            valid_video_content = b"\x00\x00\x00\x18ftypmp42" + (b"N" * 2000)
            files = {"file": ("sos_video.mp4", valid_video_content, "video/mp4")}
            upload_res = await ac.post(f"/sos/{event_id}/video", files=files, headers=headers)
            assert upload_res.status_code == 200
            
            upload_data = upload_res.json()
            access_url = upload_data["access_url"]
            raw_token = urlparse(access_url).path.rsplit("/", 1)[-1]
            
            # Verify URL uses PUBLIC_BASE_URL
            assert access_url.startswith("https://safeguard.example.com/sos/video/access/")
            
            # Video notifications use the demo deep-link provider even when Twilio is configured.
            assert not mock_messages.create.called
            
            # Verify raw token is NOT in MongoDB
            test_db = db.client[TEST_DATABASE_NAME]
            db_event = await test_db.emergency_events.find_one({"id": event_id})
            assert "video_token_hash" in db_event
            assert db_event["video_token_hash"] != raw_token
            assert "access_token" not in db_event
            assert db_event["video_notification_status"] == "prepared"
            
            # Duplicate upload should NOT resend notification
            mock_messages.create.reset_mock()
            upload_res_dup = await ac.post(f"/sos/{event_id}/video", files=files, headers=headers)
            assert upload_res_dup.status_code == 200
            assert not mock_messages.create.called

@pytest.mark.asyncio
async def test_twilio_failure_preserves_video():
    settings.TWILIO_ACCOUNT_SID = "AC123456789"
    settings.TWILIO_AUTH_TOKEN = "dummy_token"
    settings.TWILIO_FROM_NUMBER = "whatsapp:+14155238886"

    mock_client = MagicMock()
    mock_client.messages.create.side_effect = Exception("Twilio Network Timeout")

    with patch("twilio.rest.Client", return_value=mock_client):
        async with get_async_client() as ac:
            token = await create_user_and_login(ac, "Twilio Fail User", "twilio_fail@example.com")
            headers = {"Authorization": f"Bearer {token}"}
            
            await ac.post("/contacts", json={"name": "Guardian", "phone": "9876543210", "relationship": "Parent"}, headers=headers)
            activate_res = await ac.post("/sos/activate", json={"latitude": 13.0827, "longitude": 80.2707}, headers=headers)
            event_id = activate_res.json()["event_id"]
            
            valid_video_content = b"\x00\x00\x00\x18ftypmp42" + (b"F" * 2000)
            files = {"file": ("sos_video.mp4", valid_video_content, "video/mp4")}
            upload_res = await ac.post(f"/sos/{event_id}/video", files=files, headers=headers)
            
            # Upload must succeed despite Twilio error
            assert upload_res.status_code == 200
            access_url = upload_res.json()["access_url"]
            
            # Video access must still work
            access_res = await ac.get(access_url)
            assert access_res.status_code == 200
            assert access_res.content == valid_video_content
