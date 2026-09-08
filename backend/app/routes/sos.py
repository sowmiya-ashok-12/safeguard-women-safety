import os
import secrets
import hashlib
import logging
import html
from datetime import datetime, timezone, timedelta
from typing import Optional
from uuid import uuid4

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    File,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
    Request,
    Query,
)
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

from app.database import get_database
from app.dependencies import get_current_user
from app.config import settings
from app.services.notification_service import notification_service
from app.services.rate_limiter import check_rate_limit


logger = logging.getLogger("safeguard.sos")

router = APIRouter(
    prefix="/sos",
    tags=["SOS"],
)

# Always use one consistent uploads directory
UPLOADS_DIR = os.path.abspath(
    os.path.join(
        os.path.dirname(__file__),
        "..",
        "..",
        "uploads",
    )
)

MIN_VIDEO_SIZE = 1024  # 1 KB
MAX_VIDEO_SIZE = 50 * 1024 * 1024  # 50 MB
CHUNK_SIZE = 1024 * 1024  # 1 MB


# ============================================================
# HELPERS
# ============================================================

def get_public_base_url() -> str:
    return (settings.PUBLIC_BASE_URL or settings.BASE_URL).rstrip("/")


def resolve_upload_path(file_path: str) -> str:
    """
    Resolve a stored file path and ensure it stays inside UPLOADS_DIR.
    Prevents path traversal.
    """
    uploads_root = os.path.abspath(UPLOADS_DIR)
    resolved_path = os.path.abspath(file_path)

    try:
        common_path = os.path.commonpath(
            [uploads_root, resolved_path]
        )
    except ValueError:
        raise HTTPException(
            status_code=403,
            detail="Access denied",
        )

    if common_path != uploads_root:
        raise HTTPException(
            status_code=403,
            detail="Access denied",
        )

    return resolved_path


def get_media_type(file_path: str) -> str:
    lower_path = file_path.lower()

    if lower_path.endswith(".webm"):
        return "video/webm"

    if lower_path.endswith(".mov"):
        return "video/quicktime"

    return "video/mp4"


def is_valid_video_signature(header: bytes) -> bool:
    """
    Validate basic MP4 / MOV / WebM signatures.
    """

    if len(header) < 4:
        return False

    # WebM / Matroska
    if header.startswith(b"\x1a\x45\xdf\xa3"):
        return True

    # MP4 / MOV / ISO-BMFF
    if len(header) >= 8:
        if header[4:8] == b"ftyp":
            return True

    return False


def mask_phone_number(phone: Optional[str]) -> str:
    if not phone:
        return ""

    if len(phone) < 6:
        return phone

    return f"{phone[:4]}*** **{phone[-3:]}"


def ensure_utc(value):
    if isinstance(value, datetime) and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)

    return value


# ============================================================
# WEBSOCKET CONNECTION MANAGER
# ============================================================

class ConnectionManager:

    def __init__(self):
        self.active_connections: dict[str, list[WebSocket]] = {}

    async def connect(
        self,
        tracking_token: str,
        websocket: WebSocket,
    ):
        await websocket.accept()

        if tracking_token not in self.active_connections:
            self.active_connections[tracking_token] = []

        self.active_connections[tracking_token].append(websocket)

    def disconnect(
        self,
        tracking_token: str,
        websocket: WebSocket,
    ):
        connections = self.active_connections.get(tracking_token)

        if not connections:
            return

        if websocket in connections:
            connections.remove(websocket)

        if not connections:
            self.active_connections.pop(tracking_token, None)

    async def broadcast(
        self,
        tracking_token: str,
        data: dict,
    ):
        connections = list(
            self.active_connections.get(tracking_token, [])
        )

        for connection in connections:
            try:
                await connection.send_json(data)

            except Exception:
                self.disconnect(
                    tracking_token,
                    connection,
                )


manager = ConnectionManager()


# ============================================================
# REQUEST MODELS
# ============================================================

class SOSActivateRequest(BaseModel):
    latitude: float
    longitude: float


class SOSLocationUpdateRequest(BaseModel):
    latitude: float
    longitude: float


# ============================================================
# SOS ACTIVATION
# ============================================================

@router.post("")
@router.post("/activate")
async def activate_sos(
    req: SOSActivateRequest,
    request: Request,
    current_user=Depends(get_current_user),
):
    check_rate_limit(
        request,
        settings.RATE_LIMIT_SOS_ACTIVATE,
        key_prefix="sos_activate",
        user_id=str(current_user["id"]),
    )

    database = get_database()

    now = datetime.now(timezone.utc)

    # Cancel any previous active SOS
    await database.emergency_events.update_many(
        {
            "user_id": str(current_user["id"]),
            "status": "ACTIVE",
        },
        {
            "$set": {
                "status": "CANCELLED",
                "cancelled_at": now,
            }
        },
    )

    event_id = str(uuid4())
    tracking_token = str(uuid4())

    maps_url = (
        f"https://www.google.com/maps/?q="
        f"{req.latitude},{req.longitude}"
    )

    base_url = get_public_base_url()
    tracking_url = (
        f"{base_url}/sos/track/{tracking_token}"
    )

    event = {
        "id": event_id,
        "user_id": str(current_user["id"]),
        "status": "ACTIVE",
        "activated_at": now,
        "cancelled_at": None,
        "latitude": req.latitude,
        "longitude": req.longitude,
        "maps_url": maps_url,
        "tracking_token": tracking_token,
        "last_updated_at": now,
        "video_notification_status": "skipped",
        "video_notification_sent": False,
    }

    await database.emergency_events.insert_one(event)

    # Initial location history
    await database.sos_locations.insert_one(
        {
            "id": str(uuid4()),
            "event_id": event_id,
            "latitude": req.latitude,
            "longitude": req.longitude,
            "accuracy": 0.0,
            "timestamp": now,
        }
    )

    # Emergency contacts
    contacts_cursor = database.emergency_contacts.find(
        {
            "user_id": str(current_user["id"])
        }
    )

    contacts = await contacts_cursor.to_list(
        length=100
    )

    user_name = current_user.get(
        "name",
        "SafeGuard User",
    )

    notif_summary = (
        await notification_service
        .dispatch_emergency_notification(
            user_name=user_name,
            tracking_url=tracking_url,
            contacts=contacts,
            event_id=event_id,
            database=database,
        )
    )

    if notif_summary.get("prepared_count", 0) > 0:
        notification_status = "prepared"

    elif notif_summary.get("failed_count", 0) > 0:
        notification_status = "failed"

    else:
        notification_status = "skipped"

    whatsapp_url = next(
        (
            result.get("deep_link")
            for result in notif_summary.get(
                "results",
                [],
            )
            if result.get("deep_link")
        ),
        None,
    )

    return {
        "success": True,
        "message": "SOS activated successfully",
        "event_id": event_id,
        "status": "ACTIVE",
        "activated_at": now,
        "location": {
            "latitude": req.latitude,
            "longitude": req.longitude,
        },
        "maps_url": maps_url,
        "tracking_token": tracking_token,
        "tracking_url": tracking_url,
        "notification_status": notification_status,
        "notification_sent": notif_summary.get(
            "auto_delivered",
            False,
        ),
        "whatsapp_url": whatsapp_url,
        "notifications": notif_summary,
    }


# ============================================================
# LOCATION UPDATE
# ============================================================

@router.post("/{event_id}/location")
async def update_sos_location(
    event_id: str,
    req: SOSLocationUpdateRequest,
    request: Request,
    current_user=Depends(get_current_user),
):
    check_rate_limit(
        request,
        settings.RATE_LIMIT_LOCATION_UPDATE,
        key_prefix="sos_location",
        user_id=str(current_user["id"]),
    )

    database = get_database()

    event = await database.emergency_events.find_one(
        {
            "id": event_id
        }
    )

    if not event:
        raise HTTPException(
            status_code=404,
            detail="SOS event not found",
        )

    if event["user_id"] != str(current_user["id"]):
        raise HTTPException(
            status_code=403,
            detail="Not authorized",
        )

    if event.get("status") != "ACTIVE":
        raise HTTPException(
            status_code=400,
            detail="Cannot update inactive SOS",
        )

    now = datetime.now(timezone.utc)

    maps_url = (
        f"https://www.google.com/maps/?q="
        f"{req.latitude},{req.longitude}"
    )

    await database.emergency_events.update_one(
        {"id": event_id},
        {
            "$set": {
                "latitude": req.latitude,
                "longitude": req.longitude,
                "maps_url": maps_url,
                "last_updated_at": now,
            }
        },
    )

    await database.sos_locations.insert_one(
        {
            "id": str(uuid4()),
            "event_id": event_id,
            "latitude": req.latitude,
            "longitude": req.longitude,
            "accuracy": 0.0,
            "timestamp": now,
        }
    )

    tracking_token = event.get("tracking_token")

    if tracking_token:
        await manager.broadcast(
            tracking_token,
            {
                "type": "location_update",
                "event_id": event_id,
                "latitude": req.latitude,
                "longitude": req.longitude,
                "accuracy": 0.0,
                "timestamp": now.isoformat(),
            },
        )

    return {
        "success": True,
        "message": "Location updated",
        "maps_url": maps_url,
    }


# ============================================================
# SOS STATUS
# ============================================================

@router.get("/status")
@router.get("/active")
async def get_sos_status(
    request: Request,
    current_user=Depends(get_current_user),
):
    check_rate_limit(
        request,
        settings.RATE_LIMIT_TRACKING,
        key_prefix="sos_status",
    )

    database = get_database()

    event = await database.emergency_events.find_one(
        {
            "user_id": str(current_user["id"]),
            "status": "ACTIVE",
        },
        sort=[("activated_at", -1)],
    )

    if not event:
        return {
            "active": False,
            "message": "No active SOS",
        }

    activated_at = ensure_utc(
        event.get("activated_at")
    )

    now = datetime.now(timezone.utc)

    duration_seconds = int(
        (now - activated_at).total_seconds()
    )

    tracking_token = event.get("tracking_token")

    tracking_url = None

    if tracking_token:
        tracking_url = (
            f"{get_public_base_url()}"
            f"/sos/track/{tracking_token}"
        )

    location_count = (
        await database.sos_locations.count_documents(
            {"event_id": event["id"]}
        )
    )

    evidence_count = (
        await database.sos_evidence.count_documents(
            {"event_id": event["id"]}
        )
    )

    if event.get("video_saved_path"):
        evidence_count += 1

    return {
        "active": True,
        "event_id": event["id"],
        "status": event["status"],
        "activated_at": activated_at.isoformat(),
        "duration_seconds": max(
            0,
            duration_seconds,
        ),
        "latitude": event.get("latitude"),
        "longitude": event.get("longitude"),
        "maps_url": event.get("maps_url"),
        "tracking_token": tracking_token,
        "tracking_url": tracking_url,
        "location_count": location_count,
        "evidence_count": evidence_count,
        "video_notification_sent": event.get(
            "video_notification_sent",
            False,
        ),
    }


# ============================================================
# CANCEL SOS
# ============================================================

@router.post("/cancel")
async def cancel_sos(
    current_user=Depends(get_current_user),
):
    database = get_database()

    event = await database.emergency_events.find_one(
        {
            "user_id": str(current_user["id"]),
            "status": "ACTIVE",
        },
        sort=[("activated_at", -1)],
    )

    if not event:
        raise HTTPException(
            status_code=404,
            detail="No active SOS found",
        )

    cancelled_at = datetime.now(timezone.utc)

    await database.emergency_events.update_one(
        {
            "id": event["id"]
        },
        {
            "$set": {
                "status": "CANCELLED",
                "cancelled_at": cancelled_at,
            }
        },
    )

    tracking_token = event.get("tracking_token")

    if tracking_token:
        await manager.broadcast(
            tracking_token,
            {
                "type": "status_update",
                "event_id": event["id"],
                "status": "CANCELLED",
                "cancelled_at": (
                    cancelled_at.isoformat()
                ),
                "message": (
                    "Emergency resolved. "
                    "Live tracking ended."
                ),
            },
        )

    contacts_cursor = (
        database.emergency_contacts.find(
            {
                "user_id": str(
                    current_user["id"]
                )
            }
        )
    )

    contacts = await contacts_cursor.to_list(
        length=100
    )

    notif_summary = (
        await notification_service
        .dispatch_resolution_notification(
            user_name=current_user.get(
                "name",
                "SafeGuard User",
            ),
            contacts=contacts,
            event_id=event["id"],
            database=database,
        )
    )

    return {
        "success": True,
        "message": "SOS cancelled",
        "event_id": event["id"],
        "status": "CANCELLED",
        "resolution_notification_sent": (
            notif_summary.get(
                "auto_delivered",
                False,
            )
        ),
        "notifications": notif_summary,
    }


# ============================================================
# VIDEO UPLOAD HELPER
# ============================================================

async def save_uploaded_video(
    file: UploadFile,
    event_id: str,
    prefix: str = "video",
):
    """
    Stream uploaded video directly to disk.

    Does NOT keep the entire video in memory.
    """

    allowed_mime_types = {
        "video/mp4",
        "video/quicktime",
        "video/webm",
    }

    if file.content_type not in allowed_mime_types:
        raise HTTPException(
            status_code=415,
            detail="Unsupported Media Type",
        )

    extension_map = {
        "video/mp4": ".mp4",
        "video/quicktime": ".mov",
        "video/webm": ".webm",
    }

    extension = extension_map[file.content_type]

    os.makedirs(
        UPLOADS_DIR,
        exist_ok=True,
    )

    filename = (
        f"{prefix}_{event_id}_"
        f"{uuid4()}{extension}"
    )

    file_path = os.path.join(
        UPLOADS_DIR,
        filename,
    )

    resolved_path = resolve_upload_path(
        file_path
    )

    total_bytes = 0
    first_chunk = True

    try:

        with open(
            resolved_path,
            "wb",
        ) as buffer:

            while True:

                chunk = await file.read(
                    CHUNK_SIZE
                )

                if not chunk:
                    break

                total_bytes += len(chunk)

                if total_bytes > MAX_VIDEO_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail=(
                            "Video exceeds "
                            "50 MB limit"
                        ),
                    )

                if first_chunk:
                    first_chunk = False

                    if not is_valid_video_signature(
                        chunk
                    ):
                        raise HTTPException(
                            status_code=415,
                            detail=(
                                "Invalid video "
                                "signature"
                            ),
                        )

                buffer.write(chunk)

        if total_bytes < MIN_VIDEO_SIZE:
            raise HTTPException(
                status_code=400,
                detail="Video file is too small",
            )

        return (
            resolved_path,
            total_bytes,
            file.content_type,
        )

    except Exception:

        if os.path.exists(resolved_path):
            os.remove(resolved_path)

        raise

    finally:
        await file.close()


# ============================================================
# MAIN VIDEO UPLOAD
# ============================================================

@router.post("/{event_id}/video")
async def upload_sos_video(
    event_id: str,
    request: Request,
    file: UploadFile = File(...),
    current_user=Depends(get_current_user),
):
    check_rate_limit(
        request,
        settings.RATE_LIMIT_UPLOAD,
        key_prefix="sos_upload",
        user_id=str(current_user["id"]),
    )

    database = get_database()

    event = await database.emergency_events.find_one(
        {"id": event_id}
    )

    if not event:
        raise HTTPException(
            status_code=404,
            detail="SOS event not found",
        )

    if event["user_id"] != str(current_user["id"]):
        raise HTTPException(
            status_code=403,
            detail="Not authorized",
        )

    file_path, total_bytes, content_type = (
        await save_uploaded_video(
            file=file,
            event_id=event_id,
            prefix="sos_video",
        )
    )

    now = datetime.now(timezone.utc)

    raw_token = secrets.token_urlsafe(32)

    token_hash = hashlib.sha256(
        raw_token.encode("utf-8")
    ).hexdigest()

    expires_at = (
        now + timedelta(hours=24)
    )

    base_url = get_public_base_url()

    secure_access_url = (
        f"{base_url}/sos/video/access/"
        f"{raw_token}"
    )

    tracking_token = event.get(
        "tracking_token"
    )

    tracking_url = None

    if tracking_token:
        tracking_url = (
            f"{base_url}/sos/track/"
            f"{tracking_token}"
        )

    await database.emergency_events.update_one(
        {
            "id": event_id
        },
        {
            "$set": {
                "video_saved_path": file_path,
                "video_token_hash": token_hash,
                "video_token_created_at": now,
                "video_token_expires_at": expires_at,
                "video_token_revoked": False,
                "video_notification_status": "skipped",
                "video_notification_sent": False,
            }
        },
    )

    # Get emergency contacts
    contacts_cursor = (
        database.emergency_contacts.find(
            {
                "user_id": str(
                    current_user["id"]
                )
            }
        )
    )

    contacts = await contacts_cursor.to_list(
        length=100
    )

    notif_summary = (
        await notification_service
        .dispatch_combined_emergency_notification(
            user_name=current_user.get(
                "name",
                "SafeGuard User",
            ),
            tracking_url=tracking_url,
            secure_video_url=secure_access_url,
            contacts=contacts,
            event_id=event_id,
            database=database,
        )
    )

    if notif_summary.get(
        "prepared_count",
        0,
    ) > 0:

        notification_status = "prepared"

    elif notif_summary.get(
        "failed_count",
        0,
    ) > 0:

        notification_status = "failed"

    else:

        notification_status = "skipped"

    await database.emergency_events.update_one(
        {
            "id": event_id
        },
        {
            "$set": {
                "video_notification_status": (
                    notification_status
                ),
                "video_notification_sent": (
                    notif_summary.get(
                        "auto_delivered",
                        False,
                    )
                ),
            }
        },
    )

    whatsapp_url = next(
        (
            result.get("deep_link")
            for result in notif_summary.get(
                "results",
                [],
            )
            if result.get("deep_link")
        ),
        None,
    )

    logger.info(
        "VIDEO SAVED event_id=%s size=%s",
        event_id,
        total_bytes,
    )

    return {
        "success": True,
        "message": "Video uploaded successfully",
        "video_size": total_bytes,
        "video_content_type": content_type,
        "tracking_url": tracking_url,
        "access_url": secure_access_url,
        "video_access_url": secure_access_url,
        "expires_at": expires_at.isoformat(),
        "notification_status": notification_status,
        "video_notification_sent": (
            notif_summary.get(
                "auto_delivered",
                False,
            )
        ),
        "whatsapp_url": whatsapp_url,
        "notifications": notif_summary,
    }


# ============================================================
# SECURE VIDEO ACCESS
# ============================================================

@router.get("/video/access/{token}")
async def access_sos_video_by_token(
    token: str,
):
    database = get_database()

    token_hash = hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()

    event = await database.emergency_events.find_one(
        {
            "video_token_hash": token_hash
        }
    )

    if not event:
        raise HTTPException(
            status_code=404,
            detail="Invalid access token",
        )

    if event.get(
        "video_token_revoked",
        False,
    ):
        raise HTTPException(
            status_code=403,
            detail="Access token revoked",
        )

    expires_at = ensure_utc(
        event.get(
            "video_token_expires_at"
        )
    )

    if (
        expires_at
        and datetime.now(timezone.utc)
        > expires_at
    ):
        raise HTTPException(
            status_code=410,
            detail="Access token expired",
        )

    file_path = event.get(
        "video_saved_path"
    )

    if not file_path:
        raise HTTPException(
            status_code=404,
            detail="Video not found",
        )

    resolved_path = resolve_upload_path(
        file_path
    )

    if not os.path.exists(
        resolved_path
    ):
        raise HTTPException(
            status_code=404,
            detail="Video file not found",
        )

    return FileResponse(
        path=resolved_path,
        media_type=get_media_type(
            resolved_path
        ),
        filename="sos_emergency_video.mp4",
    )


# ============================================================
# AUTHENTICATED VIDEO ACCESS
# ============================================================

@router.get("/{event_id}/video")
async def get_sos_video(
    event_id: str,
    current_user=Depends(get_current_user),
):
    database = get_database()

    event = await database.emergency_events.find_one(
        {"id": event_id}
    )

    if not event:
        raise HTTPException(
            status_code=404,
            detail="SOS event not found",
        )

    if event["user_id"] != str(current_user["id"]):
        raise HTTPException(
            status_code=403,
            detail="Not authorized",
        )

    file_path = event.get(
        "video_saved_path"
    )

    if not file_path:
        raise HTTPException(
            status_code=404,
            detail="No video found",
        )

    resolved_path = resolve_upload_path(
        file_path
    )

    if not os.path.exists(
        resolved_path
    ):
        raise HTTPException(
            status_code=404,
            detail="Video file missing",
        )

    return FileResponse(
        path=resolved_path,
        media_type=get_media_type(
            resolved_path
        ),
        filename=f"sos_{event_id}.mp4",
    )


# ============================================================
# REVOKE VIDEO ACCESS
# ============================================================

@router.post("/{event_id}/video/revoke")
async def revoke_sos_video_token(
    event_id: str,
    current_user=Depends(get_current_user),
):
    database = get_database()

    event = await database.emergency_events.find_one(
        {"id": event_id}
    )

    if not event:
        raise HTTPException(
            status_code=404,
            detail="SOS event not found",
        )

    if event["user_id"] != str(current_user["id"]):
        raise HTTPException(
            status_code=403,
            detail="Not authorized",
        )

    await database.emergency_events.update_one(
        {
            "id": event_id
        },
        {
            "$set": {
                "video_token_revoked": True
            }
        },
    )

    await database.sos_evidence.update_many(
        {
            "event_id": event_id
        },
        {
            "$set": {
                "token_revoked": True
            }
        },
    )

    return {
        "success": True,
        "message": (
            "Video access revoked successfully"
        ),
        "event_id": event_id,
    }


# ============================================================
# WEBSOCKET
# ============================================================

@router.websocket("/ws/sos/{tracking_token}")
async def websocket_endpoint(
    websocket: WebSocket,
    tracking_token: str,
):
    database = get_database()

    event = (
        await database.emergency_events.find_one(
            {
                "tracking_token": tracking_token
            }
        )
    )

    if not event:
        await websocket.close(
            code=1008,
            reason="Invalid tracking token",
        )
        return

    await manager.connect(
        tracking_token,
        websocket,
    )

    try:

        # Send initial status
        await websocket.send_json(
            {
                "type": "status_update",
                "event_id": event["id"],
                "status": event.get("status"),
            }
        )

        while True:
            await websocket.receive_text()

    except WebSocketDisconnect:
        manager.disconnect(
            tracking_token,
            websocket,
        )

    except Exception as exc:

        logger.warning(
            "WebSocket error: %s",
            exc,
        )

        manager.disconnect(
            tracking_token,
            websocket,
        )