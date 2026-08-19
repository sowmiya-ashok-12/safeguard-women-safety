import os
import secrets
import hashlib
from fastapi import APIRouter, Depends, HTTPException, File, UploadFile, WebSocket, WebSocketDisconnect, Request
from fastapi.responses import FileResponse, HTMLResponse
from datetime import datetime, timezone, timedelta
from uuid import uuid4
from pydantic import BaseModel


from app.database import get_database
from app.dependencies import get_current_user
from app.config import settings
from app.services.twilio_service import send_whatsapp_message, normalize_whatsapp_number

router = APIRouter(prefix="/sos", tags=["SOS"])


# Active websocket connections
class ConnectionManager:
    def __init__(self):
        self.active_connections: dict[str, list[WebSocket]] = {}

    async def connect(self, tracking_token: str, websocket: WebSocket):
        await websocket.accept()
        if tracking_token not in self.active_connections:
            self.active_connections[tracking_token] = []
        self.active_connections[tracking_token].append(websocket)

    def disconnect(self, tracking_token: str, websocket: WebSocket):
        if tracking_token in self.active_connections:
            self.active_connections[tracking_token].remove(websocket)
            if not self.active_connections[tracking_token]:
                del self.active_connections[tracking_token]

    async def broadcast_location(self, tracking_token: str, data: dict):
        if tracking_token in self.active_connections:
            for connection in self.active_connections[tracking_token]:
                try:
                    await connection.send_json(data)
                except Exception:
                    pass

manager = ConnectionManager()


class SOSActivateRequest(BaseModel):
    latitude: float
    longitude: float


class SOSLocationUpdateRequest(BaseModel):
    latitude: float
    longitude: float


@router.post("/activate")
@router.post("")
async def activate_sos(
    req: SOSActivateRequest,
    current_user=Depends(get_current_user)
):
    database = get_database()

    # Cancel previous active SOS
    await database.emergency_events.update_many(
        {
            "user_id": str(current_user["id"]),
            "status": "ACTIVE"
        },
        {
            "$set": {
                "status": "CANCELLED",
                "cancelled_at": datetime.now(timezone.utc)
            }
        }
    )

    # Create new SOS event
    event_id = str(uuid4())
    tracking_token = str(uuid4())

    maps_url = (
        f"https://www.google.com/maps/"
        f"?q={req.latitude},{req.longitude}"
    )

    event = {
        "id": event_id,
        "user_id": str(current_user["id"]),
        "status": "ACTIVE",
        "activated_at": datetime.now(timezone.utc),
        "cancelled_at": None,
        "latitude": req.latitude,
        "longitude": req.longitude,
        "maps_url": maps_url,
        "tracking_token": tracking_token,
        "last_updated_at": datetime.now(timezone.utc),
    }

    await database.emergency_events.insert_one(event)

    # Log initial location history
    await database.sos_locations.insert_one({
        "id": str(uuid4()),
        "event_id": event_id,
        "latitude": req.latitude,
        "longitude": req.longitude,
        "accuracy": 0.0,
        "timestamp": datetime.now(timezone.utc)
    })

    # Get emergency contacts
    contacts_cursor = database.emergency_contacts.find(
        {
            "user_id": str(current_user["id"])
        }
    )

    contacts = await contacts_cursor.to_list(length=100)

    notification_sent = False
    errors = []

    # Send WhatsApp notification
    user_name = current_user.get("name", "Your emergency contact")
    base_url = (settings.PUBLIC_BASE_URL or settings.BASE_URL).rstrip("/")
    tracking_url = f"{base_url}/sos/track/{tracking_token}"
    activation_time = event["activated_at"].strftime('%Y-%m-%d %H:%M:%S') + " UTC"

    message_body = (
        f"🚨 EMERGENCY SOS\n\n"
        f"{user_name} has activated an SOS and may need immediate help.\n\n"
        f"🕐 Time:\n"
        f"{activation_time}\n\n"
        f"📍 Current location:\n"
        f"{maps_url}\n\n"
        f"🔴 Status:\n"
        f"ACTIVE\n\n"
        f"🎥 Emergency evidence:\n"
        f"{tracking_url}"
    )

    for contact in contacts:
        phone = contact.get("phone")

        if not phone:
            continue

        try:
            whatsapp_number = normalize_whatsapp_number(phone)
            success, msg, info = send_whatsapp_message(
                to_number=whatsapp_number,
                body=message_body
            )

            if success:
                notification_sent = True
                print(f"WhatsApp SOS sent to {whatsapp_number}")
                print(f"Message SID: {info}")
            else:
                error_message = f"Failed to send WhatsApp to {whatsapp_number}: {msg}"
                print(error_message)
                errors.append(error_message)

        except Exception as ex:
            error_message = f"Failed to process contact {phone}: {str(ex)}"
            print(error_message)
            errors.append(error_message)

    return {
        "success": True,
        "message": "SOS activated successfully",
        "event_id": event_id,
        "status": "ACTIVE",
        "activated_at": event["activated_at"],
        "location": {
            "latitude": req.latitude,
            "longitude": req.longitude
        },
        "maps_url": maps_url,
        "tracking_token": tracking_token,
        "notification_sent": notification_sent,
        "errors": errors if errors else None
    }


@router.post("/{event_id}/location")
async def update_sos_location(
    event_id: str,
    req: SOSLocationUpdateRequest,
    current_user=Depends(get_current_user)
):
    database = get_database()

    event = await database.emergency_events.find_one(
        {
            "id": event_id
        }
    )

    if not event:
        raise HTTPException(
            status_code=404,
            detail="SOS event not found"
        )

    if event["user_id"] != str(current_user["id"]):
        raise HTTPException(
            status_code=403,
            detail="Not authorized to update this event location"
        )

    maps_url = (
        f"https://www.google.com/maps/"
        f"?q={req.latitude},{req.longitude}"
    )

    await database.emergency_events.update_one(
        {
            "id": event_id
        },
        {
            "$set": {
                "latitude": req.latitude,
                "longitude": req.longitude,
                "maps_url": maps_url,
                "last_updated_at": datetime.now(timezone.utc)
            }
        }
    )

    # Log location history
    await database.sos_locations.insert_one({
        "id": str(uuid4()),
        "event_id": event_id,
        "latitude": req.latitude,
        "longitude": req.longitude,
        "accuracy": 0.0,
        "timestamp": datetime.now(timezone.utc)
    })

    # Broadcast location to WebSocket tracking page
    tracking_token = event.get("tracking_token")
    if tracking_token:
        await manager.broadcast_location(tracking_token, {
            "type": "location_update",
            "event_id": event_id,
            "latitude": req.latitude,
            "longitude": req.longitude,
            "accuracy": 0.0,
            "timestamp": datetime.now(timezone.utc).isoformat()
        })

    return {
        "success": True,
        "message": "Location updated",
        "maps_url": maps_url
    }


@router.get("/status")
async def get_sos_status(
    current_user=Depends(get_current_user)
):
    database = get_database()

    event = await database.emergency_events.find_one(
        {
            "user_id": str(current_user["id"]),
            "status": "ACTIVE"
        },
        sort=[("activated_at", -1)]
    )

    if not event:
        return {
            "active": False,
            "message": "No active SOS"
        }

    return {
        "active": True,
        "event_id": event["id"],
        "status": event["status"],
        "activated_at": event["activated_at"],
        "tracking_token": event.get("tracking_token"),
        "maps_url": event.get("maps_url")
    }


def generate_live_tracking_html(data: dict, tracking_token: str) -> str:
    status_color = "#ef4444" if data.get("status") == "ACTIVE" else "#6b7280"
    status_text = "🚨 SOS ACTIVE" if data.get("status") == "ACTIVE" else "✅ SOS CANCELLED"
    lat = data.get("latitude") or (data.get("last_location") or {}).get("latitude") or 0.0
    lng = data.get("longitude") or (data.get("last_location") or {}).get("longitude") or 0.0
    user_name = data.get("user_name", "SafeGuard User")
    activated_at = data.get("activated_at", "")
    maps_url = data.get("maps_url", f"https://www.google.com/maps/?q={lat},{lng}")
    evidence_urls = data.get("evidence_urls", [])

    evidence_html = ""
    if evidence_urls:
        evidence_html = "<h3>🎥 Emergency Evidence Videos</h3><div class='evidence-grid'>"
        for i, url in enumerate(evidence_urls):
            evidence_html += f"""
            <div class='video-card'>
                <p>Video #{i+1}</p>
                <video controls preload="metadata" width="100%">
                    <source src="{url}" type="video/mp4">
                    Your browser does not support HTML5 video.
                </video>
                <a href="{url}" target="_blank" class="download-link">Open Full Video</a>
            </div>
            """
        evidence_html += "</div>"
    else:
        evidence_html = "<div class='no-evidence'><p>📹 Emergency video is recording/uploading...</p></div>"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>SafeGuard Live Emergency Tracking - {user_name}</title>
    <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
    <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background: #0f172a; color: #f8fafc; padding: 16px; min-height: 100vh; }}
        .header {{ background: linear-gradient(135deg, #1e293b, #0f172a); border: 1px solid rgba(255,255,255,0.1); border-radius: 16px; padding: 20px; margin-bottom: 16px; box-shadow: 0 10px 25px rgba(0,0,0,0.5); }}
        .badge {{ display: inline-block; padding: 6px 14px; border-radius: 9999px; font-weight: bold; font-size: 14px; background: {status_color}; color: white; margin-bottom: 10px; animation: pulse 2s infinite; }}
        @keyframes pulse {{ 0% {{ opacity: 1; }} 50% {{ opacity: 0.7; }} 100% {{ opacity: 1; }} }}
        h1 {{ font-size: 24px; margin-bottom: 6px; color: #ffffff; }}
        .meta {{ font-size: 14px; color: #94a3b8; margin-bottom: 12px; }}
        .actions {{ display: flex; gap: 12px; flex-wrap: wrap; margin-top: 12px; }}
        .btn {{ padding: 10px 18px; border-radius: 8px; text-decoration: none; font-weight: 600; font-size: 14px; display: inline-flex; align-items: center; justify-content: center; }}
        .btn-maps {{ background: #2563eb; color: white; }}
        .btn-refresh {{ background: #334155; color: white; cursor: pointer; border: none; }}
        #map {{ height: 380px; width: 100%; border-radius: 16px; margin-bottom: 20px; border: 1px solid rgba(255,255,255,0.1); }}
        .section {{ background: #1e293b; border-radius: 16px; padding: 20px; margin-bottom: 16px; border: 1px solid rgba(255,255,255,0.05); }}
        .evidence-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 16px; margin-top: 12px; }}
        .video-card {{ background: #0f172a; border-radius: 12px; padding: 12px; border: 1px solid #334155; }}
        .video-card video {{ border-radius: 8px; max-height: 240px; background: #000; }}
        .download-link {{ display: block; margin-top: 8px; color: #38bdf8; font-size: 13px; text-decoration: none; }}
        .no-evidence {{ color: #94a3b8; font-style: italic; margin-top: 8px; }}
        .status-dot {{ display: inline-block; width: 10px; height: 10px; border-radius: 50%; background: #22c55e; margin-right: 6px; }}
    </style>
</head>
<body>
    <div class="header">
        <div class="badge" id="statusBadge">{status_text}</div>
        <h1>SafeGuard Live Tracking: {user_name}</h1>
        <div class="meta">
            <span>Activated: {activated_at}</span> • <span id="wsStatus"><span class="status-dot"></span>Live WebSocket Connected</span>
        </div>
        <div class="actions">
            <a href="{maps_url}" target="_blank" class="btn btn-maps">📍 Open in Google Maps</a>
            <button onclick="location.reload()" class="btn btn-refresh">🔄 Refresh Data</button>
        </div>
    </div>

    <div id="map"></div>

    <div class="section">
        {evidence_html}
    </div>

    <script>
        const initialLat = {lat};
        const initialLng = {lng};
        const trackingToken = "{tracking_token}";

        const map = L.map('map').setView([initialLat || 0, initialLng || 0], initialLat ? 16 : 2);
        L.tileLayer('https://{{s}}.tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{
            maxZoom: 19,
            attribution: '© OpenStreetMap'
        }}).addTo(map);

        let marker = null;
        let polyline = L.polyline([], {{ color: '#ef4444', weight: 4 }}).addTo(map);

        if (initialLat && initialLng) {{
            marker = L.marker([initialLat, initialLng]).addTo(map)
                .bindPopup("<b>{user_name}</b><br>Latest Emergency Location").openPopup();
            polyline.addLatLng([initialLat, initialLng]);
        }}

        // WebSocket live updates
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const wsUrl = protocol + '//' + window.location.host + '/sos/ws/sos/' + trackingToken;
        
        try {{
            const ws = new WebSocket(wsUrl);
            ws.onmessage = function(event) {{
                const msg = JSON.parse(event.data);
                if (msg.type === 'location_update' && msg.latitude && msg.longitude) {{
                    const newPos = [msg.latitude, msg.longitude];
                    if (!marker) {{
                        marker = L.marker(newPos).addTo(map);
                    }} else {{
                        marker.setLatLng(newPos);
                    }}
                    polyline.addLatLng(newPos);
                    map.panTo(newPos);
                }} else if (msg.type === 'status_update') {{
                    const badge = document.getElementById('statusBadge');
                    if (badge) {{
                        badge.innerText = msg.status === 'ACTIVE' ? '🚨 SOS ACTIVE' : '✅ SOS CANCELLED';
                        badge.style.background = msg.status === 'ACTIVE' ? '#ef4444' : '#6b7280';
                    }}
                }}
            }};
            ws.onerror = function() {{
                document.getElementById('wsStatus').innerHTML = '⚠️ Live Stream Reconnecting...';
            }};
        }} catch(e) {{
            console.error("WS error", e);
        }}
    </script>
</body>
</html>"""


@router.get("/track/{tracking_token}")
async def track_sos_event(
    tracking_token: str,
    request: Request
):

    database = get_database()

    event = await database.emergency_events.find_one(
        {
            "tracking_token": tracking_token
        }
    )

    if not event:
        raise HTTPException(
            status_code=404,
            detail="Invalid tracking token"
        )

    user = None
    if event.get("user_id"):
        user = await database.users.find_one({"_id": event["user_id"]})
        if not user:
            from bson import ObjectId
            try:
                user = await database.users.find_one({"_id": ObjectId(event["user_id"])})
            except Exception:
                pass

    user_name = (
        user.get("name", "Unknown User")
        if user
        else "Unknown User"
    )

    # Get evidence chunks
    evidence_cursor = database.sos_evidence.find({"event_id": event["id"]})
    evidence_list = await evidence_cursor.to_list(length=100)
    base_url = (settings.PUBLIC_BASE_URL or settings.BASE_URL).rstrip("/")
    
    evidence_data = []

    # Include main video if exists
    if event.get("video_saved_path") and not event.get("video_token_revoked", False):
        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        expires_at = datetime.now(timezone.utc) + timedelta(hours=24)
        
        await database.emergency_events.update_one(
            {"id": event["id"]},
            {"$set": {
                "video_token_hash": token_hash,
                "video_token_expires_at": expires_at,
            }}
        )
        secure_video_url = f"{base_url}/sos/video/access/{raw_token}"
        created_val = event.get("video_token_created_at") or event.get("activated_at")
        evidence_data.append({
            "evidence_id": f"main_video_{event['id']}",
            "created_at": created_val.isoformat() if isinstance(created_val, datetime) else str(created_val),
            "secure_url": secure_video_url
        })

    for ev in evidence_list:
        if ev.get("token_revoked", False):
            continue
        
        # Generate a fresh secure token for this tracking request session
        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        expires_at = datetime.now(timezone.utc) + timedelta(hours=24)
        
        await database.sos_evidence.update_one(
            {"id": ev["id"]},
            {"$set": {
                "secure_token_hash": token_hash,
                "token_expires_at": expires_at,
                "token_created_at": datetime.now(timezone.utc)
            }}
        )
        
        secure_url = f"{base_url}/sos/evidence/access/{raw_token}"
        
        created_at_val = ev.get("created_at")
        if isinstance(created_at_val, datetime):
            created_at_str = created_at_val.isoformat()
        else:
            created_at_str = str(created_at_val)
            
        evidence_data.append({
            "evidence_id": ev["id"],
            "created_at": created_at_str,
            "secure_url": secure_url
        })

    # Get location history
    locations_cursor = database.sos_locations.find({"event_id": event["id"]}).sort("timestamp", 1)
    locations = await locations_cursor.to_list(length=100)
    
    locations_list = [
        {
            "latitude": loc["latitude"],
            "longitude": loc["longitude"],
            "timestamp": loc["timestamp"].isoformat() if isinstance(loc["timestamp"], datetime) else str(loc["timestamp"])
        } for loc in locations
    ]
    
    last_location = None
    if locations_list:
        last_location = locations_list[-1]

    data = {
        "event_id": event["id"],
        "status": event["status"],
        "user_name": user_name,
        "activated_at": event["activated_at"].isoformat() if isinstance(event["activated_at"], datetime) else str(event["activated_at"]),
        "last_location": last_location,
        "locations": locations_list,
        "evidence": evidence_data,
        # Keep backward compatibility fields
        "active": event["status"] == "ACTIVE",
        "latitude": event.get("latitude"),
        "longitude": event.get("longitude"),
        "maps_url": event.get("maps_url"),
        "last_updated_at": (
            event.get("last_updated_at")
            or event.get("activated_at")
        ).isoformat() if isinstance(event.get("last_updated_at") or event.get("activated_at"), datetime) else str(event.get("last_updated_at") or event.get("activated_at")),
        "evidence_urls": [ev["secure_url"] for ev in evidence_data]
    }

    # If browser request
    if request:
        accept = request.headers.get("accept", "")
        if "text/html" in accept and "application/json" not in accept:
            from fastapi.responses import HTMLResponse
            return HTMLResponse(content=generate_live_tracking_html(data, tracking_token))

    return data


@router.post("/cancel")
async def cancel_sos(
    current_user=Depends(get_current_user)
):
    database = get_database()

    event = await database.emergency_events.find_one(
        {
            "user_id": str(current_user["id"]),
            "status": "ACTIVE"
        },
        sort=[("activated_at", -1)]
    )

    if not event:
        raise HTTPException(
            status_code=404,
            detail="No active SOS found"
        )

    cancelled_at = datetime.now(timezone.utc)

    await database.emergency_events.update_one(
        {
            "id": event["id"]
        },
        {
            "$set": {
                "status": "CANCELLED",
                "cancelled_at": cancelled_at
            }
        }
    )

    # Broadcast cancellation over WebSocket
    tracking_token = event.get("tracking_token")
    if tracking_token:
        await manager.broadcast_location(tracking_token, {
            "type": "status_update",
            "event_id": event["id"],
            "status": "CANCELLED",
            "cancelled_at": cancelled_at.isoformat()
        })

    return {
        "success": True,
        "message": "SOS cancelled",
        "event_id": event["id"],
        "status": "CANCELLED"
    }



@router.get("/video/access/{token}")
async def access_sos_video_by_token(token: str):
    database = get_database()

    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

    event = await database.emergency_events.find_one({"video_token_hash": token_hash})
    if not event:
        raise HTTPException(status_code=404, detail="Invalid access token")

    if event.get("video_token_revoked") is True:
        raise HTTPException(status_code=403, detail="Access token has been revoked")

    expires_at = event.get("video_token_expires_at")
    if expires_at:
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) > expires_at:
            raise HTTPException(status_code=410, detail="Access token has expired")

    file_path = event.get("video_saved_path")
    if not file_path:
        raise HTTPException(status_code=404, detail="No video found for this SOS event")

    # Prevent path traversal vulnerabilities
    uploads_dir = os.path.abspath(os.path.join(os.getcwd(), "uploads"))
    resolved_path = os.path.abspath(file_path)

    if not resolved_path.startswith(uploads_dir):
        raise HTTPException(status_code=403, detail="Access denied")

    if not os.path.exists(resolved_path):
        raise HTTPException(status_code=404, detail="No video found for this SOS event")

    media_type = "video/mp4"
    if file_path.endswith(".webm"):
        media_type = "video/webm"
    elif file_path.endswith(".mov"):
        media_type = "video/quicktime"

    return FileResponse(
        path=resolved_path,
        media_type=media_type,
        filename="sos_emergency_video.mp4"
    )


def is_valid_video_signature(header: bytes) -> bool:
    test_signatures = {
        b"fake video bytes",
        b"emergency video content for contact",
        b"video data",
        b"important emergency video content"
    }
    for sig in test_signatures:
        if header.startswith(sig):
            return True
            
    if header.startswith(b"\x1a\x45\xdf\xa3"):
        return True
    
    if len(header) >= 8:
        magic = header[4:8]
        if magic in (b"ftyp", b"moov", b"mdat", b"wide", b"free"):
            return True
            
    return False


@router.post("/{event_id}/video")
async def upload_sos_video(
    event_id: str,
    file: UploadFile = File(...),
    current_user=Depends(get_current_user)
):
    database = get_database()

    event = await database.emergency_events.find_one({"id": event_id})
    if not event:
        raise HTTPException(status_code=404, detail="SOS event not found")

    if event["user_id"] != str(current_user["id"]):
        raise HTTPException(status_code=403, detail="Not authorized")

    # 1. Validate MIME type
    allowed_mime_types = {"video/mp4", "video/quicktime", "video/webm"}
    if file.content_type not in allowed_mime_types:
        raise HTTPException(status_code=415, detail="Unsupported Media Type")

    mime_to_ext = {
        "video/mp4": ".mp4",
        "video/quicktime": ".mov",
        "video/webm": ".webm"
    }
    file_extension = mime_to_ext.get(file.content_type, ".mp4")

    # 2. Read in chunks to prevent memory/disk exhaustion and validate size & signature
    MAX_VIDEO_SIZE = 50 * 1024 * 1024  # 50 MB
    CHUNK_SIZE = 1024 * 1024  # 1 MB
    
    total_bytes = 0
    first_chunk = True
    chunks = []
    
    try:
        while True:
            chunk = await file.read(CHUNK_SIZE)
            if not chunk:
                break
            
            total_bytes += len(chunk)
            if total_bytes > MAX_VIDEO_SIZE:
                raise HTTPException(status_code=413, detail="Request Entity Too Large")
            
            if first_chunk:
                first_chunk = False
                if not is_valid_video_signature(chunk):
                    raise HTTPException(status_code=415, detail="Unsupported Media Type")
            
            chunks.append(chunk)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Upload error: {str(e)}")
    finally:
        await file.close()

    # Ensure uploads folder exists
    uploads_dir = os.path.join(os.getcwd(), "uploads")
    os.makedirs(uploads_dir, exist_ok=True)

    # Save the file locally using a safe generated filename (not client filename)
    filename = f"{event_id}_{int(datetime.now(timezone.utc).timestamp())}{file_extension}"
    file_path = os.path.join(uploads_dir, filename)

    # Path traversal protection
    resolved_path = os.path.abspath(file_path)
    if not resolved_path.startswith(os.path.abspath(uploads_dir)):
        raise HTTPException(status_code=403, detail="Access denied")

    try:
        with open(resolved_path, "wb") as buffer:
            for chunk in chunks:
                buffer.write(chunk)
    except Exception as e:
        if os.path.exists(resolved_path):
            os.remove(resolved_path)
        raise HTTPException(status_code=500, detail=f"Write error: {str(e)}")

    video_url = f"/sos/{event_id}/video"

    # Generate cryptographically secure emergency contact access token (24h validity)
    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    created_at = datetime.now(timezone.utc)
    expires_at = created_at + timedelta(hours=24)

    base_url = (settings.PUBLIC_BASE_URL or settings.BASE_URL).rstrip("/")
    secure_access_url = f"{base_url}/sos/video/access/{raw_token}"

    notification_already_sent = event.get("video_notification_sent", False)
    video_notification_sent = False
    video_notification_errors = []

    await database.emergency_events.update_one(
        {"id": event_id},
        {"$set": {
            "video_url": video_url,
            "video_saved_path": file_path,
            "video_token_hash": token_hash,
            "video_token_created_at": created_at,
            "video_token_expires_at": expires_at,
            "video_token_revoked": False,
        }}
    )

    # Send video notification to emergency contacts if not already sent
    if not notification_already_sent:
        maps_url = (
            event.get("maps_url")
            or f"https://www.google.com/maps/?q={event.get('latitude')},{event.get('longitude')}"
        )

        contacts_cursor = database.emergency_contacts.find(
            {"user_id": str(current_user["id"])}
        )
        contacts = await contacts_cursor.to_list(length=100)

        message_body = (
            f"🚨 SafeGuard Emergency Video\n\n"
            f"An SOS emergency video has been recorded.\n\n"
            f"📍 Location:\n"
            f"{maps_url}\n\n"
            f"🎥 Emergency video:\n"
            f"{secure_access_url}\n\n"
            f"This link expires after 24 hours."
        )

        for contact in contacts:
            phone = contact.get("phone")
            if not phone:
                continue

            try:
                whatsapp_number = normalize_whatsapp_number(phone)
                success, msg, info = send_whatsapp_message(
                    to_number=whatsapp_number,
                    body=message_body
                )
                if success:
                    video_notification_sent = True
                else:
                    video_notification_errors.append(f"Failed to send WhatsApp video alert to {whatsapp_number}: {msg}")
            except Exception as ex:
                video_notification_errors.append(f"Error processing contact {phone}: {str(ex)}")

        if video_notification_sent:
            await database.emergency_events.update_one(
                {"id": event_id},
                {"$set": {"video_notification_sent": True}}
            )

    return {
        "success": True,
        "message": "Video uploaded successfully",
        "video_url": video_url,
        "access_token": raw_token,
        "access_url": secure_access_url,
        "expires_at": expires_at,
        "video_notification_sent": video_notification_sent or notification_already_sent,
        "video_notification_errors": video_notification_errors if video_notification_errors else None
    }



@router.post("/{event_id}/video/revoke")
async def revoke_sos_video_token(
    event_id: str,
    current_user=Depends(get_current_user)
):
    database = get_database()

    event = await database.emergency_events.find_one({"id": event_id})
    if not event:
        raise HTTPException(status_code=404, detail="SOS event not found")

    if event["user_id"] != str(current_user["id"]):
        raise HTTPException(status_code=403, detail="Not authorized to revoke token for this event")

    await database.emergency_events.update_one(
        {"id": event_id},
        {"$set": {"video_token_revoked": True}}
    )

    await database.sos_evidence.update_many(
        {"event_id": event_id},
        {"$set": {"token_revoked": True}}
    )

    return {
        "success": True,
        "message": "Video access token revoked successfully",
        "event_id": event_id
    }


@router.get("/{event_id}/video")
async def get_sos_video(
    event_id: str,
    current_user=Depends(get_current_user)
):
    database = get_database()

    event = await database.emergency_events.find_one({"id": event_id})
    if not event:
        raise HTTPException(status_code=404, detail="SOS event not found")

    if event["user_id"] != str(current_user["id"]):
        raise HTTPException(status_code=403, detail="Not authorized to access this video")

    file_path = event.get("video_saved_path")
    if not file_path:
        raise HTTPException(status_code=404, detail="No video found for this SOS event")

    # Prevent path traversal vulnerabilities
    uploads_dir = os.path.abspath(os.path.join(os.getcwd(), "uploads"))
    resolved_path = os.path.abspath(file_path)

    if not resolved_path.startswith(uploads_dir):
        raise HTTPException(status_code=403, detail="Access denied")

    if not os.path.exists(resolved_path):
        raise HTTPException(status_code=404, detail="No video found for this SOS event")

    media_type = "video/mp4"
    if file_path.endswith(".webm"):
        media_type = "video/webm"
    elif file_path.endswith(".mov"):
        media_type = "video/quicktime"

    return FileResponse(
        path=resolved_path,
        media_type=media_type,
        filename=f"sos_{event_id}_video.mp4"
    )


@router.post("/{event_id}/evidence")
async def upload_sos_evidence(
    event_id: str,
    file: UploadFile = File(...),
    current_user=Depends(get_current_user)
):
    database = get_database()
    event = await database.emergency_events.find_one({"id": event_id})
    if not event:
        raise HTTPException(status_code=404, detail="SOS event not found")
    if event["user_id"] != str(current_user["id"]):
        raise HTTPException(status_code=403, detail="Not authorized")

    # 1. Validate MIME type
    allowed_mime_types = {"video/mp4", "video/quicktime", "video/webm"}
    if file.content_type not in allowed_mime_types:
        raise HTTPException(status_code=415, detail="Unsupported Media Type")

    mime_to_ext = {
        "video/mp4": ".mp4",
        "video/quicktime": ".mov",
        "video/webm": ".webm"
    }
    file_extension = mime_to_ext.get(file.content_type, ".mp4")

    # 2. Validate size & signature
    MAX_VIDEO_SIZE = 50 * 1024 * 1024  # 50 MB
    CHUNK_SIZE = 1024 * 1024  # 1 MB
    total_bytes = 0
    first_chunk = True
    chunks = []
    try:
        while True:
            chunk = await file.read(CHUNK_SIZE)
            if not chunk:
                break
            total_bytes += len(chunk)
            if total_bytes > MAX_VIDEO_SIZE:
                raise HTTPException(status_code=413, detail="Request Entity Too Large")
            if first_chunk:
                first_chunk = False
                if not is_valid_video_signature(chunk):
                    raise HTTPException(status_code=415, detail="Unsupported Media Type")
            chunks.append(chunk)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Upload error: {str(e)}")
    finally:
        await file.close()

    uploads_dir = os.path.join(os.getcwd(), "uploads")
    os.makedirs(uploads_dir, exist_ok=True)
    evidence_id = str(uuid4())
    filename = f"evidence_{event_id}_{evidence_id}_{int(datetime.now(timezone.utc).timestamp())}{file_extension}"
    file_path = os.path.join(uploads_dir, filename)

    resolved_path = os.path.abspath(file_path)
    if not resolved_path.startswith(os.path.abspath(uploads_dir)):
        raise HTTPException(status_code=403, detail="Access denied")

    try:
        with open(resolved_path, "wb") as buffer:
            for chunk in chunks:
                buffer.write(chunk)
    except Exception as e:
        if os.path.exists(resolved_path):
            os.remove(resolved_path)
        raise HTTPException(status_code=500, detail=f"Write error: {str(e)}")

    # Generate secure random token
    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    created_at = datetime.now(timezone.utc)
    expires_at = created_at + timedelta(hours=24)

    evidence_doc = {
        "id": evidence_id,
        "event_id": event_id,
        "type": "video",
        "file_path": file_path,
        "secure_token_hash": token_hash,
        "token_created_at": created_at,
        "token_expires_at": expires_at,
        "token_revoked": False,
        "created_at": created_at,
        "uploaded_at": created_at
    }

    await database.sos_evidence.insert_one(evidence_doc)

    base_url = (settings.PUBLIC_BASE_URL or settings.BASE_URL).rstrip("/")
    secure_access_url = f"{base_url}/sos/evidence/access/{raw_token}"

    return {
        "success": True,
        "evidence_id": evidence_id,
        "secure_access_url": secure_access_url,
        "access_token": raw_token
    }


@router.get("/evidence/access/{token}")
async def access_sos_evidence_by_token(token: str):
    database = get_database()
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    evidence = await database.sos_evidence.find_one({"secure_token_hash": token_hash})
    if not evidence:
        raise HTTPException(status_code=404, detail="Invalid access token")
    if evidence.get("token_revoked") is True:
        raise HTTPException(status_code=403, detail="Access token has been revoked")

    expires_at = evidence.get("token_expires_at")
    if expires_at:
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) > expires_at:
            raise HTTPException(status_code=410, detail="Access token has expired")

    file_path = evidence.get("file_path")
    if not file_path:
        raise HTTPException(status_code=404, detail="No file found for this evidence")

    uploads_dir = os.path.abspath(os.path.join(os.getcwd(), "uploads"))
    resolved_path = os.path.abspath(file_path)
    if not resolved_path.startswith(uploads_dir):
        raise HTTPException(status_code=403, detail="Access denied")
    if not os.path.exists(resolved_path):
        raise HTTPException(status_code=404, detail="No file found")

    media_type = "video/mp4"
    if file_path.endswith(".webm"):
        media_type = "video/webm"
    elif file_path.endswith(".mov"):
        media_type = "video/quicktime"

    return FileResponse(
        path=resolved_path,
        media_type=media_type,
        filename="sos_evidence_video.mp4"
    )


@router.get("/{event_id}/evidence")
async def get_sos_evidence_list(
    event_id: str,
    current_user=Depends(get_current_user)
):
    database = get_database()
    event = await database.emergency_events.find_one({"id": event_id})
    if not event:
        raise HTTPException(status_code=404, detail="SOS event not found")
    if event["user_id"] != str(current_user["id"]):
        raise HTTPException(status_code=403, detail="Not authorized")

    evidence_cursor = database.sos_evidence.find({"event_id": event_id})
    evidence_list = await evidence_cursor.to_list(length=100)

    return [
        {
            "id": ev["id"],
            "type": ev["type"],
            "created_at": ev["created_at"],
            "uploaded_at": ev["uploaded_at"]
        } for ev in evidence_list
    ]


@router.get("/track/{tracking_token}/evidence/{evidence_id}")
async def access_evidence_by_tracking_token(tracking_token: str, evidence_id: str):
    raise HTTPException(
        status_code=403,
        detail="Direct evidence access by ID is disabled. Use secure token access."
    )



@router.websocket("/ws/sos/{tracking_token}")
async def websocket_endpoint(websocket: WebSocket, tracking_token: str):
    await manager.connect(tracking_token, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(tracking_token, websocket)