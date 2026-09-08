import os
import logging
from datetime import datetime, timezone
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import settings
from app.database import db, connect_to_mongo, close_mongo_connection
from app.routes import auth, users, contacts, sos, whatsapp

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)

# Ensure Uploads Directory Exists
uploads_dir = os.path.join(os.getcwd(), "uploads")
os.makedirs(uploads_dir, exist_ok=True)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        if settings.APP_ENV == "production":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response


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

# 1. Security Headers
app.add_middleware(SecurityHeadersMiddleware)

# 2. CORS Middleware
allowed_origins = settings.allowed_origins_list
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True if allowed_origins != ["*"] else True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.exception(f"Unhandled exception on {request.method} {request.url.path}: {exc}")
    if settings.APP_ENV == "production":
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "An internal server error occurred. Please try again later."}
        )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": str(exc)}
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


@app.get("/health")
async def health_check():
    db_status = "disconnected"
    if db.client is not None:
        try:
            await db.client.admin.command("ping")
            db_status = "connected"
        except Exception:
            db_status = "degraded"

    return {
        "status": "healthy" if db_status == "connected" else "degraded",
        "app_env": settings.APP_ENV,
        "version": "1.0.0",
        "database": db_status,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }