# SafeGuard Production Deployment & Security Architecture Guide

This document outlines the complete configuration, security hardening, database architecture, reverse proxy setup, backup strategies, and deployment procedures for the **SafeGuard Women Safety Platform** (FastAPI Backend + MongoDB + Flutter Mobile Application).

---

## 1. Backend Production Configuration

The backend is built with FastAPI and strictly adheres to 12-factor application design. All sensitive configuration is loaded via environment variables using Pydantic Settings (`app.config.Settings`).

### Environment Variables Reference

| Variable | Type | Default | Description |
|---|---|---|---|
| `APP_ENV` | String | `development` | `development`, `staging`, or `production`. In `production`, internal stack traces are hidden from error responses and strict security headers are enforced. |
| `MONGODB_URI` | String | `mongodb://localhost:27017` | MongoDB connection URI. In production, use MongoDB Atlas with SSL (`mongodb+srv://...`). |
| `DATABASE_NAME` | String | `women_safety` | Target MongoDB database name. |
| `DATABASE_MAX_POOL_SIZE` | Int | `50` | Maximum MongoDB connection pool size. |
| `DATABASE_MIN_POOL_SIZE` | Int | `10` | Minimum warm database connections. |
| `JWT_SECRET` | String | *Required* | High-entropy random secret key (minimum 32 characters) for signing authentication tokens. |
| `JWT_ALGORITHM` | String | `HS256` | JWT signing algorithm. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Int | `60` | JWT expiration duration in minutes. |
| `BASE_URL` | String | `http://127.0.0.1:8000` | Internal backend host URL. |
| `PUBLIC_BASE_URL` | String | `https://api.yourdomain.com` | **Critical:** Public HTTPS URL used to generate secure tracking links and video access URLs sent to emergency contacts. |
| `CORS_ORIGINS` | String | `*` | Comma-separated list of allowed origins (e.g. `https://safeguard.yourdomain.com,https://app.yourdomain.com`). |
| `RATE_LIMIT_ENABLED` | Boolean | `true` | Enables sliding-window rate limiting on sensitive routes. |
| `RATE_LIMIT_AUTH` | Int | `20` | Auth attempts allowed per minute per IP. |
| `RATE_LIMIT_SOS_ACTIVATE` | Int | `15` | SOS activations allowed per minute per user. |
| `RATE_LIMIT_LOCATION_UPDATE`| Int | `120` | High-frequency limit (120 req/min) so live emergency GPS updates are **never** throttled. |
| `RATE_LIMIT_UPLOAD` | Int | `20` | Video evidence chunk uploads per minute. |
| `RATE_LIMIT_TRACKING` | Int | `60` | Public tracking page requests per minute per IP. |
| `TWILIO_ACCOUNT_SID` | String | *Optional* | Twilio Account SID (only required if using automated Twilio WhatsApp). |
| `TWILIO_AUTH_TOKEN` | String | *Optional* | Twilio Auth Token. |
| `TWILIO_FROM_NUMBER` | String | *Optional* | Twilio WhatsApp sender (e.g. `whatsapp:+14155238886`). |

---

## 2. HTTPS & WebSocket Reverse Proxy Setup (Nginx)

Production deployments **MUST** be served over HTTPS. Camera streaming, live location coordinates, authentication credentials, and emergency tracking tokens must never traverse cleartext HTTP networks.

### Sample Production Nginx Configuration (`/etc/nginx/sites-available/safeguard.conf`)

```nginx
# Redirect HTTP to HTTPS
server {
    listen 80;
    server_name api.yourdomain.com;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    server_name api.yourdomain.com;

    # SSL Certificates (e.g. Let's Encrypt Certbot)
    ssl_certificate /etc/letsencrypt/live/api.yourdomain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/api.yourdomain.com/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers HIGH:!aNULL:!MD5;

    # Max body size for emergency video uploads
    client_max_body_size 60M;

    # Backend API & Health
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    # Live WebSocket Tracking Endpoint (wss://)
    location /sos/ws/ {
        proxy_pass http://127.0.0.1:8000/sos/ws/;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "Upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # WebSocket timeouts
        proxy_read_timeout 86400s;
        proxy_send_timeout 86400s;
    }
}
```

---

## 3. Database Security & Backup Strategy (MongoDB)

### Security Best Practices
1. **Network Whitelisting:** Bind MongoDB only to internal docker networks (`127.0.0.1`) or restrict MongoDB Atlas access to your production server IP.
2. **Authentication:** Never run MongoDB without authentication enabled.
3. **Database Indexes:** SafeGuard automatically initializes indexes on startup for:
   - `users.email` (unique)
   - `emergency_contacts.user_id`
   - `emergency_events.id`, `user_id`, `tracking_token`, `video_token_hash`
   - `sos_evidence.event_id`, `secure_token_hash`
   - `sos_locations.event_id + timestamp`

### Automated Backup Script (`backup_mongodb.sh`)

```bash
#!/bin/bash
# SafeGuard Automated MongoDB Backup Script
set -e

BACKUP_DIR="/var/backups/safeguard_mongo"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
DEST="$BACKUP_DIR/safeguard_backup_$TIMESTAMP"

mkdir -p "$BACKUP_DIR"

echo "Creating MongoDB backup..."
mongodump --uri="$MONGODB_URI" --db=women_safety --out="$DEST" --gzip

# Retain backups for 14 days
find "$BACKUP_DIR" -type d -mtime +14 -exec rm -rf {} +

echo "Backup completed: $DEST"
```

### Restore Procedure (`restore_mongodb.sh`)

```bash
#!/bin/bash
# SafeGuard MongoDB Restore
set -e
BACKUP_PATH="$1"

if [ -z "$BACKUP_PATH" ]; then
    echo "Usage: ./restore_mongodb.sh <path_to_backup_folder>"
    exit 1
fi

echo "Restoring MongoDB database from $BACKUP_PATH..."
mongorestore --uri="$MONGODB_URI" --db=women_safety --gzip "$BACKUP_PATH/women_safety"
echo "Restore complete."
```

---

## 4. Containerized Deployment (Docker & Compose)

SafeGuard provides a multi-stage production Docker image and Docker Compose specification.

### 1. Configure Environment
```bash
cp backend/.env.example backend/.env
# Edit backend/.env with your production secrets
```

### 2. Launch Stack
```bash
docker-compose up -d --build
```

### 3. Check Health Status
```bash
curl http://localhost:8000/health
```
Expected output:
```json
{
  "status": "healthy",
  "app_env": "production",
  "version": "1.0.0",
  "database": "connected",
  "timestamp": "2026-09-05T..."
}
```

---

## 5. Flutter Mobile Production Release

### Build Command
Compile the Flutter mobile application with the injected production API URL:

```bash
flutter build apk --release --dart-define=API_BASE_URL=https://api.yourdomain.com
```

### Platform Security Verification
1. **Android (`AndroidManifest.xml`):**
   - Release builds enforce `usesCleartextTraffic="false"`.
   - `FOREGROUND_SERVICE` and `FOREGROUND_SERVICE_LOCATION` permissions are declared.
   - Persistent foreground notification: `"SafeGuard SOS Active — Live location sharing is running"`.
2. **iOS (`Info.plist`):**
   - `UIBackgroundModes` configured with `location`.
   - `NSLocationAlwaysAndWhenInUseUsageDescription` and `NSCameraUsageDescription` configured.
3. **Storage Security:**
   - JWT tokens are encrypted on-device using `flutter_secure_storage` (Android Keystore / iOS Keychain).

---

## 6. Production Security Checklist

- [x] All default secrets replaced (`JWT_SECRET` generated with `openssl rand -hex 32`).
- [x] CORS origins restricted to approved web domains.
- [x] Security headers middleware enabled (`X-Content-Type-Options`, `X-Frame-Options`, `X-XSS-Protection`, `Strict-Transport-Security`).
- [x] Rate limiting active on auth, SOS activation, and video uploads.
- [x] High-frequency emergency GPS location updates allowed without throttling (120 req/min).
- [x] Cross-user access controls tested and verified on all SOS, evidence, and contact endpoints.
- [x] Sensitive tokens (evidence access, tracking) hashed with SHA-256 in MongoDB.
- [x] Uploaded video MIME types, magic bytes, and paths verified with traversal protections.
- [x] Health check endpoint (`GET /health`) active without exposing database connection strings.
- [x] Unhandled exceptions in production return generic error responses without stack traces.
