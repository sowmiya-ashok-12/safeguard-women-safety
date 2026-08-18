import traceback
import sys
import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from app.database import connect_to_mongo, close_mongo_connection
from app.routes import auth, users, contacts, sos


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


app = FastAPI(
    title="SafeGuard API",
    description="Backend for AI-Based Women Safety Mobile Application",
    version="1.0.0"
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # For development
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup_db_client():
    await connect_to_mongo()


@app.on_event("shutdown")
async def shutdown_db_client():
    await close_mongo_connection()


# API ROUTES
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(contacts.router)
app.include_router(sos.router)

# Ensure Uploads Directory Exists
import os
uploads_dir = os.path.join(os.getcwd(), "uploads")
os.makedirs(uploads_dir, exist_ok=True)


@app.get("/")
async def root():
    return {"message": "Welcome to SafeGuard API"}