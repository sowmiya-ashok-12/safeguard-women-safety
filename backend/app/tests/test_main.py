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
    await test_db.emergency_contacts.delete_many({})
    await test_db.emergency_events.delete_many({})
    
    yield
    
    db.client.close()
    db.client = None

def get_async_client():
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://test")

@pytest.mark.asyncio
async def test_register_user():
    async with get_async_client() as ac:
        response = await ac.post("/auth/register", json={
            "name": "Test User",
            "email": "test@example.com",
            "password": "password123"
        })
    assert response.status_code == 200
    assert response.json()["name"] == "Test User"
    assert response.json()["email"] == "test@example.com"
    assert "id" in response.json()

@pytest.mark.asyncio
async def test_register_duplicate_email():
    async with get_async_client() as ac:
        await ac.post("/auth/register", json={
            "name": "Test User",
            "email": "test@example.com",
            "password": "password123"
        })
        response = await ac.post("/auth/register", json={
            "name": "Test User 2",
            "email": "test@example.com",
            "password": "password123"
        })
    assert response.status_code == 409

@pytest.mark.asyncio
async def test_login():
    async with get_async_client() as ac:
        await ac.post("/auth/register", json={
            "name": "Test User",
            "email": "test@example.com",
            "password": "password123"
        })
        response = await ac.post("/auth/login", json={
            "email": "test@example.com",
            "password": "password123"
        })
    assert response.status_code == 200
    assert "access_token" in response.json()
    
@pytest.mark.asyncio
async def test_get_me():
    async with get_async_client() as ac:
        await ac.post("/auth/register", json={
            "name": "Test User",
            "email": "test@example.com",
            "password": "password123"
        })
        login_res = await ac.post("/auth/login", json={
            "email": "test@example.com",
            "password": "password123"
        })
        token = login_res.json()["access_token"]
        
        me_res = await ac.get("/users/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "test@example.com"
