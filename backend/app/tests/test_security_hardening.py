import pytest
import time
from datetime import datetime, timedelta, timezone
from httpx import AsyncClient, ASGITransport
from jose import jwt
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


# ============================================================
# 1. JWT SECURITY TESTS
# ============================================================

@pytest.mark.asyncio
async def test_jwt_expired_token_rejected():
    async with get_async_client() as ac:
        # Generate an expired token
        past_time = datetime.now(timezone.utc) - timedelta(minutes=10)
        expired_token = jwt.encode(
            {"sub": "test_user_id", "exp": past_time},
            settings.JWT_SECRET,
            algorithm=settings.JWT_ALGORITHM,
        )

        res = await ac.get("/users/me", headers={"Authorization": f"Bearer {expired_token}"})
        assert res.status_code == 401
        assert "Could not validate credentials" in res.json()["detail"]


@pytest.mark.asyncio
async def test_jwt_invalid_signature_rejected():
    async with get_async_client() as ac:
        # Token signed with wrong secret
        fake_token = jwt.encode(
            {"sub": "test_user_id", "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
            "wrong_secret_key_12345",
            algorithm=settings.JWT_ALGORITHM,
        )

        res = await ac.get("/users/me", headers={"Authorization": f"Bearer {fake_token}"})
        assert res.status_code == 401


@pytest.mark.asyncio
async def test_jwt_missing_token_rejected():
    async with get_async_client() as ac:
        res = await ac.get("/users/me")
        assert res.status_code == 401


# ============================================================
# 2. CROSS-USER AUTHORIZATION TESTS
# ============================================================

@pytest.mark.asyncio
async def test_cross_user_sos_and_evidence_authorization():
    async with get_async_client() as ac:
        # 1. Register User A
        reg_a = await ac.post("/auth/register", json={
            "name": "User A",
            "email": "user_a@test.com",
            "password": "PasswordA@123"
        })
        assert reg_a.status_code == 200
        login_a = await ac.post("/auth/login", json={
            "email": "user_a@test.com",
            "password": "PasswordA@123"
        })
        token_a = login_a.json()["access_token"]
        headers_a = {"Authorization": f"Bearer {token_a}"}

        # 2. Register User B
        reg_b = await ac.post("/auth/register", json={
            "name": "User B",
            "email": "user_b@test.com",
            "password": "PasswordB@123"
        })
        assert reg_b.status_code == 200
        login_b = await ac.post("/auth/login", json={
            "email": "user_b@test.com",
            "password": "PasswordB@123"
        })
        token_b = login_b.json()["access_token"]
        headers_b = {"Authorization": f"Bearer {token_b}"}

        # 3. User A activates SOS
        sos_res = await ac.post("/sos/activate", json={"latitude": 12.9716, "longitude": 77.5946}, headers=headers_a)
        assert sos_res.status_code == 200
        event_id = sos_res.json()["event_id"]

        # 4. User B attempts to update User A's location -> 403 Forbidden
        loc_res = await ac.post(
            f"/sos/{event_id}/location",
            json={"latitude": 13.0827, "longitude": 80.2707},
            headers=headers_b
        )
        assert loc_res.status_code == 403
        assert "Not authorized" in loc_res.json()["detail"]

        # 5. User B attempts to upload video to User A's event -> 403 Forbidden
        valid_video = b"\x00\x00\x00\x18ftypmp42" + (b"\x00" * 1500)
        files = {"file": ("test.mp4", valid_video, "video/mp4")}
        vid_res = await ac.post(f"/sos/{event_id}/video", files=files, headers=headers_b)
        assert vid_res.status_code == 403

        # 6. User B attempts to upload evidence chunk to User A's event -> 403 Forbidden
        ev_files = {"file": ("chunk.mp4", valid_video, "video/mp4")}
        ev_res = await ac.post(f"/sos/{event_id}/evidence", files=ev_files, headers=headers_b)
        assert ev_res.status_code == 403

        # 7. User B attempts to list User A's evidence -> 403 Forbidden
        list_res = await ac.get(f"/sos/{event_id}/evidence", headers=headers_b)
        assert list_res.status_code == 403

        # 8. User B attempts to revoke User A's video token -> 403 Forbidden
        revoke_res = await ac.post(f"/sos/{event_id}/video/revoke", headers=headers_b)
        assert revoke_res.status_code == 403

        # 9. User B attempts to get User A's video directly -> 403 Forbidden
        get_vid = await ac.get(f"/sos/{event_id}/video", headers=headers_b)
        assert get_vid.status_code == 403


@pytest.mark.asyncio
async def test_cross_user_contact_authorization():
    async with get_async_client() as ac:
        # Register User A & User B
        await ac.post("/auth/register", json={"name": "User A", "email": "a_contact@test.com", "password": "PasswordA@123"})
        login_a = await ac.post("/auth/login", json={"email": "a_contact@test.com", "password": "PasswordA@123"})
        token_a = login_a.json()["access_token"]
        headers_a = {"Authorization": f"Bearer {token_a}"}

        await ac.post("/auth/register", json={"name": "User B", "email": "b_contact@test.com", "password": "PasswordB@123"})
        login_b = await ac.post("/auth/login", json={"email": "b_contact@test.com", "password": "PasswordB@123"})
        token_b = login_b.json()["access_token"]
        headers_b = {"Authorization": f"Bearer {token_b}"}

        # User A creates a contact
        contact_res = await ac.post("/contacts", json={
            "name": "Mom",
            "phone": "+919876543210",
            "relationship": "Mother"
        }, headers=headers_a)
        assert contact_res.status_code == 201
        contact_id = contact_res.json()["id"]

        # User B attempts to update User A's contact -> 403 Forbidden
        up_res = await ac.put(f"/contacts/{contact_id}", json={
            "name": "Hacked Mom",
            "phone": "+919999999999",
            "relationship": "Hacker"
        }, headers=headers_b)
        assert up_res.status_code == 403

        # User B attempts to delete User A's contact -> 403 Forbidden
        del_res = await ac.delete(f"/contacts/{contact_id}", headers=headers_b)
        assert del_res.status_code == 403


# ============================================================
# 3. HEALTH CHECK & SECURITY HEADERS
# ============================================================

@pytest.mark.asyncio
async def test_health_check_endpoint():
    async with get_async_client() as ac:
        res = await ac.get("/health")
        assert res.status_code == 200
        data = res.json()
        assert data["status"] in ("healthy", "degraded")
        assert "version" in data
        assert "database" in data
        assert "timestamp" in data
        # Ensure no internal credentials leaked
        assert "mongodb://" not in str(data)
        assert "secret" not in str(data).lower()


@pytest.mark.asyncio
async def test_security_headers():
    async with get_async_client() as ac:
        res = await ac.get("/")
        assert res.status_code == 200
        assert res.headers.get("x-content-type-options") == "nosniff"
        assert res.headers.get("x-frame-options") == "DENY"
        assert res.headers.get("x-xss-protection") == "1; mode=block"


# ============================================================
# 4. RATE LIMITING PROTECTION
# ============================================================

@pytest.mark.asyncio
async def test_rate_limiting_on_auth():
    async with get_async_client() as ac:
        # Set a small temporary rate limit threshold
        original_limit = settings.RATE_LIMIT_AUTH
        settings.RATE_LIMIT_AUTH = 3
        limiter.reset()

        try:
            # 3 attempts should pass
            for _ in range(3):
                res = await ac.post("/auth/login", json={
                    "email": "nonexistent@test.com",
                    "password": "password123"
                })
                # 401 because credentials are fake, but NOT rate limited (429)
                assert res.status_code == 401

            # 4th attempt exceeds limit -> 429 Too Many Requests
            res_exceeded = await ac.post("/auth/login", json={
                "email": "nonexistent@test.com",
                "password": "password123"
            })
            assert res_exceeded.status_code == 429
            assert "Rate limit exceeded" in res_exceeded.json()["detail"]
            assert "Retry-After" in res_exceeded.headers
        finally:
            settings.RATE_LIMIT_AUTH = original_limit
            limiter.reset()
