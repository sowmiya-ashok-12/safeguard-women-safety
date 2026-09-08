import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.database import db
from app.config import settings
from motor.motor_asyncio import AsyncIOMotorClient
from app.services.notification_service import (
    notification_service,
    NotificationState,
    normalize_phone_number,
    DemoWhatsAppDeepLinkProvider,
    TwilioWhatsAppProvider,
)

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
        "password": "password123"
    })
    login_res = await ac.post("/auth/login", json={
        "email": email,
        "password": "password123"
    })
    return login_res.json()["access_token"]

@pytest.mark.asyncio
async def test_phone_number_normalization():
    assert normalize_phone_number("9876543210") == "+919876543210"
    assert normalize_phone_number("+919876543210") == "+919876543210"
    assert normalize_phone_number("919876543210") == "+919876543210"
    assert normalize_phone_number("+1-202-555-0123") == "+12025550123"

@pytest.mark.asyncio
async def test_demo_whatsapp_deep_link_returns_prepared_not_delivered():
    provider = DemoWhatsAppDeepLinkProvider()
    result = await provider.send_notification(
        recipient="+919876543210",
        message="🚨 Test SOS Alert",
        notification_type="emergency"
    )
    assert result.status == NotificationState.PREPARED
    assert result.auto_delivered is False
    assert result.deep_link is not None
    assert "wa.me/919876543210" in result.deep_link

@pytest.mark.asyncio
async def test_twilio_unconfigured_returns_config_required():
    # Save original settings
    orig_sid = settings.TWILIO_ACCOUNT_SID
    orig_token = settings.TWILIO_AUTH_TOKEN
    settings.TWILIO_ACCOUNT_SID = None
    settings.TWILIO_AUTH_TOKEN = None

    provider = TwilioWhatsAppProvider()
    assert provider.is_configured() is False
    result = await provider.send_notification(
        recipient="+919876543210",
        message="🚨 Test SOS",
        notification_type="emergency"
    )
    assert result.status == NotificationState.CONFIG_REQUIRED
    assert result.auto_delivered is False

    # Restore settings
    settings.TWILIO_ACCOUNT_SID = orig_sid
    settings.TWILIO_AUTH_TOKEN = orig_token

@pytest.mark.asyncio
async def test_sos_activation_truthful_notifications_and_logging():
    async with get_async_client() as ac:
        token = await create_user_and_login(ac, "Notification Tester", "notif@test.com")
        headers = {"Authorization": f"Bearer {token}"}

        # Add 1 valid contact and 1 invalid phone contact
        await ac.post("/contacts", json={
            "name": "Valid Contact",
            "phone": "+919876543210",
            "relationship": "Family"
        }, headers=headers)

        await ac.post("/contacts", json={
            "name": "Malformed Contact",
            "phone": "12345",  # Passes 5-char schema min_length, but fails phone validation (< 8 digits)
            "relationship": "Friend"
        }, headers=headers)

        # 1. Activate SOS
        activate_res = await ac.post("/sos/activate", json={
            "latitude": 13.0827,
            "longitude": 80.2707
        }, headers=headers)
        assert activate_res.status_code == 200
        data = activate_res.json()

        # Verify truthful notification structure
        assert "notifications" in data
        notifs = data["notifications"]
        assert notifs["total_contacts"] == 2
        assert notifs["prepared_count"] >= 1
        assert notifs["failed_count"] >= 1
        # In demo / unconfigured mode, auto_delivered MUST be false
        assert data["notification_sent"] is False

        # Verify notification logs in MongoDB
        test_db = db.client[TEST_DATABASE_NAME]
        logs = await test_db.notification_logs.find({"event_id": data["event_id"]}).to_list(length=10)
        assert len(logs) >= 2

        # 2. Cancel SOS and verify resolution notification
        cancel_res = await ac.post("/sos/cancel", headers=headers)
        assert cancel_res.status_code == 200
        cancel_data = cancel_res.json()
        assert cancel_data["status"] == "CANCELLED"
        assert "notifications" in cancel_data
        assert cancel_data["notifications"]["prepared_count"] >= 1

        # Verify resolution logs exist
        res_logs = await test_db.notification_logs.find({
            "event_id": data["event_id"],
            "notification_type": "resolution"
        }).to_list(length=10)
        assert len(res_logs) >= 1
