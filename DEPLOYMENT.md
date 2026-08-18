# SafeGuard Deployment Documentation

This document outlines the steps and configuration required to deploy the SafeGuard Women Safety Platform (FastAPI Backend + Flutter Mobile Application) into a production environment.

## 1. Backend Production Configuration
The backend loads all configurations securely via environment variables using Pydantic Settings. Do not hardcode secrets or production URLs in code.

### Required Environment Variables
Configure these variables in your hosting environment (e.g., Render, Railway, Heroku, or a local `.env` file):

```env
MONGODB_URI=mongodb+srv://<username>:<password>@<cluster>.mongodb.net/?retryWrites=true&w=majority
DATABASE_NAME=women_safety
JWT_SECRET=your_super_strong_cryptographically_secure_random_jwt_key_here
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60

# Production URLs (Required for generating contact link notifications)
BASE_URL=https://api.yourdomain.com
PUBLIC_BASE_URL=https://api.yourdomain.com

# Twilio Credentials (Required for WhatsApp emergency notifications)
TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_AUTH_TOKEN=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_FROM_NUMBER=whatsapp:+14155238886
```

> [!IMPORTANT]
> The backend MUST be served behind a secure reverse proxy (such as Nginx, Caddy, or Cloudflare) with **HTTPS enabled**. Emergency video contact links will fail or expose tokens if transmitted over unencrypted HTTP.

---

## 2. Flutter Mobile Configuration
Production builds of the Flutter application must communicate over secure HTTPS endpoints and point to your public domain.

### Build-Time Configuration
Instead of hardcoding development IP addresses, compile the application using `--dart-define` to inject your production backend API URL at compile-time:

```bash
flutter build apk --release --dart-define=API_BASE_URL=https://api.yourdomain.com
```

- If no custom `API_BASE_URL` is passed at build time, it defaults back to `http://10.0.2.2:8000` for Android emulator compatibility.
- Users can still manually override or input custom backend endpoints under their Profile Screen settings which is stored inside secure Shared Preferences.

### Android Security & Build Settings
- **Debug Builds:** Cleartext (HTTP) traffic is permitted exclusively for local development and testing via configuration merges under `mobile/android/app/src/debug/AndroidManifest.xml`.
- **Release/Production Builds:** Cleartext traffic is disabled globally. All connections must use secure HTTPS endpoints (`usesCleartextTraffic="false"`).

---

## 3. Database Production Guidelines
- Deploy a managed database such as **MongoDB Atlas** (M0 Free Tier or higher).
- Restrict network access using IP Access Lists (Whitelisting only the backend server IP).
- Enable Database Authentication and Role-Based Access Control (RBAC).

---

## 4. Twilio WhatsApp sandbox opt-in
For Sandbox testing, contacts must send the opt-in message (e.g. `join <sandbox-name>`) to the Twilio sandbox phone number before they can receive emergency locations and video URLs.
