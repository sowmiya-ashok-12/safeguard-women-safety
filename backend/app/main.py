import os
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import connect_to_mongo, close_mongo_connection
from app.routes import auth, users, contacts, sos, whatsapp

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Ensure Uploads Directory Exists
uploads_dir = os.path.join(os.getcwd(), "uploads")
os.makedirs(uploads_dir, exist_ok=True)

@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        await connect_to_mongo()
    except Exception as e:
        logger.warning(f"MongoDB startup warning: {e}")
    yield
    await close_mongo_connection()

app = FastAPI(
    title="SafeGuard API",
    description="Backend for AI-Based Women Safety Mobile Application",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API ROUTES
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(contacts.router)
app.include_router(sos.router)
app.include_router(whatsapp.router)

@app.get("/")
async def root():
    return {"message": "Welcome to SafeGuard API", "status": "online"}