# SafeGuard - WhatsApp + Web Permission Fix

## What was fixed

1. Removed the Police / Emergency and Women Helpline number cards from the mobile home screen.
2. Removed the unused helpline constants from `mobile/lib/core/constants.dart`.
3. Fixed the Settings page so opening it no longer automatically requests browser permissions.
4. On Flutter Web, camera/microphone permissions are allowed to be requested by the camera feature instead of being pre-denied by `permission_handler`.
5. Added a **WhatsApp Connection** test in Settings. It sends a real test message through the backend to the configured emergency contacts.
6. Kept SOS evidence as secure links. The backend sends the tracking/evidence link through WhatsApp after an SOS/video upload.
7. Removed real Twilio credentials from the distributed project `.env`. Put fresh credentials in your local `.env`.
8. Added a public-URL requirement note: WhatsApp recipients cannot open `127.0.0.1` or `localhost` links.

## WhatsApp connection

The project uses the Twilio WhatsApp API from the FastAPI backend. The Flutter app does **not** connect directly to WhatsApp; it calls the backend, and the backend calls Twilio.

### For Twilio Sandbox testing

1. Open Twilio Console and activate the WhatsApp Sandbox.
2. Each emergency-contact WhatsApp number must join **your** Sandbox by sending the Sandbox `join <code>` message to the Sandbox number, or by using the QR code.
3. Put your Twilio Account SID, Auth Token, and WhatsApp sender in `backend/.env`.
4. Set `PUBLIC_BASE_URL` to a public HTTPS address.
5. Start MongoDB.
6. Start the FastAPI backend.
7. Start the Flutter app.
8. Add an emergency contact with a WhatsApp number.
9. Open **Settings -> WhatsApp Connection -> Test WhatsApp**.
10. If the test fails, the returned Twilio error is the first thing to check.

Twilio Sandbox recipients must have joined the specific Sandbox. A common failure is Twilio error 63015 when the recipient has not joined or their Sandbox session has expired.

## Public evidence links

For a local backend, this is not enough:

`PUBLIC_BASE_URL=http://127.0.0.1:8000`

A WhatsApp recipient's phone cannot access your computer's localhost.

For local development, expose the backend through an HTTPS tunnel and set:

`PUBLIC_BASE_URL=https://YOUR-TUNNEL-DOMAIN`

For production, use your real HTTPS backend domain.

## Run backend

```bash
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## Run Flutter Web

```bash
cd mobile
flutter pub get
flutter run -d chrome
```

Open Settings and verify the API URL first. For Chrome on the same Mac, `http://127.0.0.1:8000` is appropriate.

When SOS needs GPS/camera/microphone, Chrome will ask for the browser permissions. Choose **Allow**.

## Evidence flow

1. User activates SOS.
2. Backend sends the SOS WhatsApp alert with the tracking URL.
3. The app records video.
4. When the recording is stopped, the video is uploaded to the backend.
5. Backend creates a temporary secure evidence URL.
6. Backend sends the evidence URL to emergency contacts through WhatsApp.
7. The tracking page also displays the available evidence.

The current implementation sends the evidence as a secure link rather than attaching the video file directly to WhatsApp. This avoids WhatsApp media-size and media-format failures and lets the recipient open the protected evidence page.

## Important security note

Never commit Twilio Auth Tokens or other secrets to Git. The original uploaded project contained a Twilio credential in `.env`; the cleaned project removes it. Generate/rotate the credential in Twilio and put the replacement only in your local `.env`.

## If WhatsApp still does not send

Check these in order:

- Backend is running and the mobile app can reach it.
- Twilio Account SID/Auth Token are valid.
- `TWILIO_FROM_NUMBER` is a WhatsApp-enabled sender.
- Sandbox recipient has joined the same Sandbox.
- Contact number is in international/E.164 format.
- `PUBLIC_BASE_URL` is public HTTPS.
- The Settings WhatsApp test returns `success`.
- Check the Twilio Console message logs for the message SID/error code.

