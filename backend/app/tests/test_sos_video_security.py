import os
import pytest
from urllib.parse import parse_qs, unquote, urlparse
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
        
        # Valid MP4 signature (ftyp box at offset 4) and >= 1024 bytes
        valid_mp4_content = b"\x00\x00\x00\x18ftypmp42" + (b"A" * 2000)
        files = {"file": ("video.mp4", valid_mp4_content, "video/mp4")}
        
        upload_res = await ac.post(f"/sos/{event_id}/video", files=files, headers=headers)
        assert upload_res.status_code == 200
        data = upload_res.json()
        assert data["success"] is True
        assert data["video_size"] == len(valid_mp4_content)
        assert data["video_content_type"] == "video/mp4"
        assert "video_saved_path" not in data
        assert "access_token" not in data
        assert "access_url" in data
        test_db = db.client[TEST_DATABASE_NAME]
        db_event = await test_db.emergency_events.find_one({"id": event_id})
        assert os.path.exists(db_event["video_saved_path"])
        assert os.path.getsize(db_event["video_saved_path"]) == len(valid_mp4_content)

@pytest.mark.asyncio
async def test_valid_webm_upload_succeeds():
    async with get_async_client() as ac:
        token = await create_user_and_login(ac, "Test WebM", "webm@example.com")
        headers = {"Authorization": f"Bearer {token}"}
        
        activate_res = await ac.post("/sos/activate", json={"latitude": 12.34, "longitude": 56.78}, headers=headers)
        event_id = activate_res.json()["event_id"]
        
        # WebM signature: starts with \x1a\x45\xdf\xa3 (EBML header) and >= 1024 bytes
        valid_webm_content = b"\x1a\x45\xdf\xa3\x9f\x42\x86\x81\x01\x42\xf7\x81\x01\x42\xf2\x81\x04" + (b"W" * 2000)
        files = {"file": ("emergency_video.webm", valid_webm_content, "video/webm")}
        
        upload_res = await ac.post(f"/sos/{event_id}/video", files=files, headers=headers)
        assert upload_res.status_code == 200
        data = upload_res.json()
        assert data["success"] is True
        assert data["video_size"] == len(valid_webm_content)
        assert data["video_content_type"] == "video/webm"
        db_event = await db.client[TEST_DATABASE_NAME].emergency_events.find_one({"id": event_id})
        assert db_event["video_saved_path"].endswith(".webm")

@pytest.mark.asyncio
async def test_valid_quicktime_upload_succeeds():
    async with get_async_client() as ac:
        token = await create_user_and_login(ac, "Test MOV", "mov@example.com")
        headers = {"Authorization": f"Bearer {token}"}
        
        activate_res = await ac.post("/sos/activate", json={"latitude": 12.34, "longitude": 56.78}, headers=headers)
        event_id = activate_res.json()["event_id"]
        
        # Quicktime signature: ftyp box at offset 4 and >= 1024 bytes
        valid_mov_content = b"\x00\x00\x00\x14ftypqt  " + (b"M" * 2000)
        files = {"file": ("video.mov", valid_mov_content, "video/quicktime")}
        
        upload_res = await ac.post(f"/sos/{event_id}/video", files=files, headers=headers)
        assert upload_res.status_code == 200
        data = upload_res.json()
        assert data["success"] is True
        assert data["video_size"] == len(valid_mov_content)
        db_event = await db.client[TEST_DATABASE_NAME].emergency_events.find_one({"id": event_id})
        assert db_event["video_saved_path"].endswith(".mov")

@pytest.mark.asyncio
async def test_invalid_tiny_file_rejected_with_400():
    async with get_async_client() as ac:
        token = await create_user_and_login(ac, "Test Tiny", "tiny@example.com")
        headers = {"Authorization": f"Bearer {token}"}
        
        activate_res = await ac.post("/sos/activate", json={"latitude": 12.34, "longitude": 56.78}, headers=headers)
        event_id = activate_res.json()["event_id"]
        
        # Tiny file < 1024 bytes (even with valid signature)
        tiny_content = b"\x1a\x45\xdf\xa3tiny"
        files = {"file": ("video.webm", tiny_content, "video/webm")}
        upload_res = await ac.post(f"/sos/{event_id}/video", files=files, headers=headers)
        assert upload_res.status_code == 400
        assert "too small" in upload_res.json()["detail"].lower()

@pytest.mark.asyncio
async def test_unsupported_mime_type_returns_415():
    async with get_async_client() as ac:
        token = await create_user_and_login(ac, "Test Bad Mime", "badmime@example.com")
        headers = {"Authorization": f"Bearer {token}"}
        
        activate_res = await ac.post("/sos/activate", json={"latitude": 12.34, "longitude": 56.78}, headers=headers)
        event_id = activate_res.json()["event_id"]
        
        files = {"file": ("video.mp4", b"\x00\x00\x00\x18ftypmp42" + b"X" * 1500, "application/octet-stream")}
        upload_res = await ac.post(f"/sos/{event_id}/video", files=files, headers=headers)
        assert upload_res.status_code == 415

@pytest.mark.asyncio
async def test_unsupported_signature_returns_415():
    async with get_async_client() as ac:
        token = await create_user_and_login(ac, "Test Bad Sig", "badsig@example.com")
        headers = {"Authorization": f"Bearer {token}"}
        
        activate_res = await ac.post("/sos/activate", json={"latitude": 12.34, "longitude": 56.78}, headers=headers)
        event_id = activate_res.json()["event_id"]
        
        # Declared as mp4 but signature is plain txt and >= 1 KB
        files = {"file": ("video.mp4", b"plain text content here" + (b"Z" * 1500), "video/mp4")}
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
        oversized_content = b"\x00\x00\x00\x18ftypmp42" + (b"A" * (50 * 1024 * 1024))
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
        files = {"file": ("video.mp4", b"plain text bad signature" + (b"A" * 1500), "video/mp4")}
        
        upload_res = await ac.post(f"/sos/{event_id}/video", files=files, headers=headers)
        assert upload_res.status_code == 415
        
        # Ensure no partially uploaded file is in the uploads directory
        uploads_dir = os.path.join(os.getcwd(), "uploads")
        if os.path.exists(uploads_dir):
            files_in_dir = os.listdir(uploads_dir)
            for f in files_in_dir:
                assert event_id not in f

@pytest.mark.asyncio
async def test_malicious_filename_does_not_control_server_filename():
    async with get_async_client() as ac:
        token = await create_user_and_login(ac, "Test Filename", "filename@example.com")
        headers = {"Authorization": f"Bearer {token}"}
        
        activate_res = await ac.post("/sos/activate", json={"latitude": 12.34, "longitude": 56.78}, headers=headers)
        event_id = activate_res.json()["event_id"]
        
        valid_content = b"\x00\x00\x00\x18ftypmp42" + (b"S" * 2000)
        files = {"file": ("../../../../etc/passwd.mp4", valid_content, "video/mp4")}
        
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
        user = await test_db.users.find_one({"email": "notify@example.com"})
        await test_db.emergency_contacts.insert_one({
            "user_id": str(user["_id"]),
            "name": "Contact 1",
            "phone": "+919876543210"
        })
        
        activate_res = await ac.post("/sos/activate", json={"latitude": 12.34, "longitude": 56.78}, headers=owner_headers)
        event_id = activate_res.json()["event_id"]
        
        valid_content = b"\x00\x00\x00\x18ftypmp42" + (b"V" * 2000)
        files = {"file": ("test.mp4", valid_content, "video/mp4")}
        
        with patch("twilio.rest.Client") as mock_twilio_client:
            mock_messages = MagicMock()
            mock_twilio_client.return_value.messages = mock_messages
            
            upload_res = await ac.post(f"/sos/{event_id}/video", files=files, headers=owner_headers)
            assert upload_res.status_code == 200
            
            data = upload_res.json()
            assert not mock_messages.create.called
            assert data["video_notification_sent"] is False
            assert data["notification_status"] == "prepared"
            access_url = data["access_url"]
            
            # Emergency contact unauthenticated token access works
            contact_res = await ac.get(access_url)
            assert contact_res.status_code == 200
            assert contact_res.content == valid_content
            
            # Revocation works
            revoke_res = await ac.post(f"/sos/{event_id}/video/revoke", headers=owner_headers)
            assert revoke_res.status_code == 200
            
            # Access now rejected (403 Forbidden)
            contact_res_after = await ac.get(access_url)
            assert contact_res_after.status_code == 403

@pytest.mark.asyncio
async def test_demo_provider_returns_prepared_status():
    async with get_async_client() as ac:
        token = await create_user_and_login(ac, "Demo User", "demo@example.com")
        headers = {"Authorization": f"Bearer {token}"}
        
        # Clear Twilio settings so DemoWhatsAppDeepLinkProvider is used
        settings.TWILIO_ACCOUNT_SID = None
        settings.TWILIO_AUTH_TOKEN = None
        settings.TWILIO_FROM_NUMBER = None
        
        test_db = db.client[TEST_DATABASE_NAME]
        user = await test_db.users.find_one({"email": "demo@example.com"})
        await test_db.emergency_contacts.insert_one({
            "user_id": str(user["_id"]),
            "name": "Guardian",
            "phone": "+919876543210"
        })
        
        activate_res = await ac.post("/sos/activate", json={"latitude": 12.34, "longitude": 56.78}, headers=headers)
        event_id = activate_res.json()["event_id"]
        
        valid_content = b"\x1a\x45\xdf\xa3" + (b"W" * 2000)
        files = {"file": ("demo.webm", valid_content, "video/webm")}
        
        upload_res = await ac.post(f"/sos/{event_id}/video", files=files, headers=headers)
        assert upload_res.status_code == 200
        data = upload_res.json()
        assert data["success"] is True
        # Demo deep link provider should report prepared, NOT falsely claim sent
        assert data["video_notification_sent"] is False
        assert data["notification_status"] == "prepared"


@pytest.mark.asyncio
async def test_video_upload_prepares_one_combined_tracking_and_video_alert():
    settings.PUBLIC_BASE_URL = "https://public.example.test"
    async with get_async_client() as ac:
        token = await create_user_and_login(ac, "Combined User", "combined@example.com")
        headers = {"Authorization": f"Bearer {token}"}
        test_db = db.client[TEST_DATABASE_NAME]
        user = await test_db.users.find_one({"email": "combined@example.com"})
        await test_db.emergency_contacts.insert_one({
            "user_id": str(user["_id"]),
            "name": "Guardian",
            "phone": "+919876543210",
        })

        activate_res = await ac.post(
            "/sos/activate",
            json={"latitude": 12.34, "longitude": 56.78},
            headers=headers,
        )
        activate_data = activate_res.json()
        tracking_url = activate_data["tracking_url"]
        assert tracking_url.startswith("https://public.example.test/sos/track/")
        assert activate_data["notification_status"] == "prepared"

        video_content = b"\x1a\x45\xdf\xa3" + (b"W" * 2000)
        upload_res = await ac.post(
            f"/sos/{activate_data['event_id']}/video",
            files={"file": ("emergency.webm", video_content, "video/webm")},
            headers=headers,
        )
        assert upload_res.status_code == 200
        data = upload_res.json()
        assert data["tracking_url"] == tracking_url
        assert data["access_url"].startswith("https://public.example.test/sos/video/access/")
        assert data["notification_status"] == "prepared"
        assert data["whatsapp_url"].startswith("https://wa.me/")
        assert "video_saved_path" not in data
        assert "access_token" not in data

        message = unquote(parse_qs(urlparse(data["whatsapp_url"]).query)["text"][0])
        assert tracking_url in message
        assert data["access_url"] in message
        assert "SAFEGUARD EMERGENCY ALERT" in message

        combined_logs = await test_db.notification_logs.count_documents({
            "event_id": activate_data["event_id"],
            "notification_type": "combined_emergency",
        })
        assert combined_logs == 1

        duplicate_res = await ac.post(
            f"/sos/{activate_data['event_id']}/video",
            files={"file": ("emergency.webm", video_content, "video/webm")},
            headers=headers,
        )
        assert duplicate_res.status_code == 200
        assert duplicate_res.json()["notification_status"] == "skipped"
        assert await test_db.notification_logs.count_documents({
            "event_id": activate_data["event_id"],
            "notification_type": "combined_emergency",
        }) == 1

        third_upload_res = await ac.post(
            f"/sos/{activate_data['event_id']}/video",
            files={"file": ("emergency.webm", video_content, "video/webm")},
            headers=headers,
        )
        assert third_upload_res.status_code == 200
        assert third_upload_res.json()["notification_status"] == "skipped"
        assert await test_db.notification_logs.count_documents({
            "event_id": activate_data["event_id"],
            "notification_type": "combined_emergency",
        }) == 1
