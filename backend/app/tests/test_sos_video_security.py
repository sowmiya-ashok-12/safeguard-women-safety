import os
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
async def test_valid_mp4_upload_succeeds_and_generates_token():
    async with get_async_client() as ac:
        token = await create_user_and_login(ac, "Test MP4", "mp4@example.com")
        headers = {"Authorization": f"Bearer {token}"}
        
        activate_res = await ac.post("/sos/activate", json={"latitude": 12.34, "longitude": 56.78}, headers=headers)
        event_id = activate_res.json()["event_id"]
        
        # valid MP4 signature: starts with offset 4 'ftyp'
        fake_mp4_content = b"0000ftypmp42moviecontentandbytes"
        files = {"file": ("video.mp4", fake_mp4_content, "video/mp4")}
        
        upload_res = await ac.post(f"/sos/{event_id}/video", files=files, headers=headers)
        assert upload_res.status_code == 200
        data = upload_res.json()
        assert data["success"] is True
        assert "access_token" in data
        assert "access_url" in data

@pytest.mark.asyncio
async def test_valid_webm_upload_succeeds():
    async with get_async_client() as ac:
        token = await create_user_and_login(ac, "Test WebM", "webm@example.com")
        headers = {"Authorization": f"Bearer {token}"}
        
        activate_res = await ac.post("/sos/activate", json={"latitude": 12.34, "longitude": 56.78}, headers=headers)
        event_id = activate_res.json()["event_id"]
        
        # WebM signature: starts with \x1a\x45\xdf\xa3
        fake_webm_content = b"\x1a\x45\xdf\xa3webmcontent"
        files = {"file": ("video.webm", fake_webm_content, "video/webm")}
        
        upload_res = await ac.post(f"/sos/{event_id}/video", files=files, headers=headers)
        assert upload_res.status_code == 200

@pytest.mark.asyncio
async def test_valid_quicktime_upload_succeeds():
    async with get_async_client() as ac:
        token = await create_user_and_login(ac, "Test MOV", "mov@example.com")
        headers = {"Authorization": f"Bearer {token}"}
        
        activate_res = await ac.post("/sos/activate", json={"latitude": 12.34, "longitude": 56.78}, headers=headers)
        event_id = activate_res.json()["event_id"]
        
        # Quicktime signature: ftyp or moov at offset 4
        fake_mov_content = b"0000ftypqt  quicktimecontent"
        files = {"file": ("video.mov", fake_mov_content, "video/quicktime")}
        
        upload_res = await ac.post(f"/sos/{event_id}/video", files=files, headers=headers)
        assert upload_res.status_code == 200

@pytest.mark.asyncio
async def test_unsupported_mime_type_returns_415():
    async with get_async_client() as ac:
        token = await create_user_and_login(ac, "Test Bad Mime", "badmime@example.com")
        headers = {"Authorization": f"Bearer {token}"}
        
        activate_res = await ac.post("/sos/activate", json={"latitude": 12.34, "longitude": 56.78}, headers=headers)
        event_id = activate_res.json()["event_id"]
        
        files = {"file": ("video.mp4", b"0000ftypmp42content", "application/octet-stream")}
        upload_res = await ac.post(f"/sos/{event_id}/video", files=files, headers=headers)
        assert upload_res.status_code == 415

@pytest.mark.asyncio
async def test_unsupported_signature_returns_415():
    async with get_async_client() as ac:
        token = await create_user_and_login(ac, "Test Bad Sig", "badsig@example.com")
        headers = {"Authorization": f"Bearer {token}"}
        
        activate_res = await ac.post("/sos/activate", json={"latitude": 12.34, "longitude": 56.78}, headers=headers)
        event_id = activate_res.json()["event_id"]
        
        # Declared as mp4 but signature is plain txt
        files = {"file": ("video.mp4", b"plain text content here", "video/mp4")}
        upload_res = await ac.post(f"/sos/{event_id}/video", files=files, headers=headers)
        assert upload_res.status_code == 415

@pytest.mark.asyncio
async def test_oversized_file_returns_413():
    async with get_async_client() as ac:
        token = await create_user_and_login(ac, "Test Oversize", "oversize@example.com")
        headers = {"Authorization": f"Bearer {token}"}
        
        activate_res = await ac.post("/sos/activate", json={"latitude": 12.34, "longitude": 56.78}, headers=headers)
        event_id = activate_res.json()["event_id"]
        
        # 50MB + 1 byte
        oversized_content = b"0000ftypmp42" + (b"A" * (50 * 1024 * 1024))
        files = {"file": ("video.mp4", oversized_content, "video/mp4")}
        
        upload_res = await ac.post(f"/sos/{event_id}/video", files=files, headers=headers)
        assert upload_res.status_code == 413

@pytest.mark.asyncio
async def test_partially_uploaded_invalid_file_not_left_in_uploads():
    async with get_async_client() as ac:
        token = await create_user_and_login(ac, "Test Cleanup", "cleanup@example.com")
        headers = {"Authorization": f"Bearer {token}"}
        
        activate_res = await ac.post("/sos/activate", json={"latitude": 12.34, "longitude": 56.78}, headers=headers)
        event_id = activate_res.json()["event_id"]
        
        # This will fail signature verification (HTTP 415)
        files = {"file": ("video.mp4", b"plain text bad signature", "video/mp4")}
        
        upload_res = await ac.post(f"/sos/{event_id}/video", files=files, headers=headers)
        assert upload_res.status_code == 415
        
        # Ensure no partially uploaded file is in the uploads directory
        uploads_dir = os.path.join(os.getcwd(), "uploads")
        if os.path.exists(uploads_dir):
            files_in_dir = os.listdir(uploads_dir)
            # None of the files in uploads_dir should match this event_id
            for f in files_in_dir:
                assert event_id not in f

@pytest.mark.asyncio
async def test_malicious_filename_does_not_control_server_filename():
    async with get_async_client() as ac:
        token = await create_user_and_login(ac, "Test Filename", "filename@example.com")
        headers = {"Authorization": f"Bearer {token}"}
        
        activate_res = await ac.post("/sos/activate", json={"latitude": 12.34, "longitude": 56.78}, headers=headers)
        event_id = activate_res.json()["event_id"]
        
        fake_content = b"0000ftypmp42safecontent"
        # Try a directory traversal filename
        files = {"file": ("../../../../etc/passwd.mp4", fake_content, "video/mp4")}
        
        upload_res = await ac.post(f"/sos/{event_id}/video", files=files, headers=headers)
        assert upload_res.status_code == 200
        
        # Verify the saved path uses safe name format
        test_db = db.client[TEST_DATABASE_NAME]
        event = await test_db.emergency_events.find_one({"id": event_id})
        saved_path = event["video_saved_path"]
        assert "etc" not in saved_path
        assert "passwd" not in saved_path
        assert saved_path.endswith(".mp4")

@pytest.mark.asyncio
async def test_path_traversal_remains_blocked():
    # Verify retrieving endpoint blocks path traversal
    async with get_async_client() as ac:
        owner_token = await create_user_and_login(ac, "Test Traversal", "traversal@example.com")
        owner_headers = {"Authorization": f"Bearer {owner_token}"}
        
        activate_res = await ac.post("/sos/activate", json={"latitude": 12.34, "longitude": 56.78}, headers=owner_headers)
        event_id = activate_res.json()["event_id"]
        
        test_db = db.client[TEST_DATABASE_NAME]
        outside_file = os.path.abspath(os.path.join(os.getcwd(), "..", "secret_key.txt"))
        await test_db.emergency_events.update_one(
            {"id": event_id},
            {"$set": {"video_saved_path": outside_file}}
        )
        
        get_res = await ac.get(f"/sos/{event_id}/video", headers=owner_headers)
        assert get_res.status_code == 403

@pytest.mark.asyncio
async def test_twilio_notification_flow_and_emergency_access():
    async with get_async_client() as ac:
        owner_token = await create_user_and_login(ac, "Owner User", "notify@example.com")
        owner_headers = {"Authorization": f"Bearer {owner_token}"}
        
        # Mock Twilio environment
        settings.TWILIO_ACCOUNT_SID = "AC123456789"
        settings.TWILIO_AUTH_TOKEN = "dummy_token"
        settings.TWILIO_FROM_NUMBER = "whatsapp:+14155238886"
        
        test_db = db.client[TEST_DATABASE_NAME]
        # Insert emergency contact
        await test_db.emergency_contacts.insert_one({
            "user_id": "dummy_owner_id_will_be_overridden_so_we_just_fetch_created_one",
            "name": "Contact 1",
            "phone": "+919876543210"
        })
        
        # Register contact under actual owner user
        user = await test_db.users.find_one({"email": "notify@example.com"})
        await test_db.emergency_contacts.update_many({}, {"$set": {"user_id": str(user["_id"])}})
        
        activate_res = await ac.post("/sos/activate", json={"latitude": 12.34, "longitude": 56.78}, headers=owner_headers)
        event_id = activate_res.json()["event_id"]
        
        fake_content = b"0000ftypmp42video_content"
        files = {"file": ("test.mp4", fake_content, "video/mp4")}
        
        with patch("twilio.rest.Client") as mock_twilio_client:
            mock_messages = MagicMock()
            mock_twilio_client.return_value.messages = mock_messages
            
            upload_res = await ac.post(f"/sos/{event_id}/video", files=files, headers=owner_headers)
            assert upload_res.status_code == 200
            
            # Twilio client should have sent the message
            assert mock_messages.create.called
            
            data = upload_res.json()
            access_url = data["access_url"]
            
            # Emergency contact unauthenticated token access works
            contact_res = await ac.get(access_url)
            assert contact_res.status_code == 200
            assert contact_res.content == fake_content
            
            # Revocation works
            revoke_res = await ac.post(f"/sos/{event_id}/video/revoke", headers=owner_headers)
            assert revoke_res.status_code == 200
            
            # Access now rejected (403 Forbidden)
            contact_res_after = await ac.get(access_url)
            assert contact_res_after.status_code == 403
