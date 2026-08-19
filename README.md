# SafeGuard - AI-Based Women Safety Mobile Application

SafeGuard is a comprehensive women's safety and emergency response mobile application.

This repository contains **Step 1** of the development phase, focusing on the foundational architecture, user authentication, and emergency contacts management.

## Project Structure

- `backend/`: FastAPI + MongoDB backend application.
- `mobile/`: Flutter mobile application.

## Prerequisites

- **Python 3.9+**
- **Flutter SDK 3.x+**
- **MongoDB** (Local instance running on `localhost:27017` or Atlas URI)

## Installation & Setup

### 1. Backend Setup

1. Navigate to the backend directory:
   ```bash
   cd backend
   ```
2. Create and activate a virtual environment:
   ```bash
   python -m venv venv
   # Windows
   .\venv\Scripts\activate
   # macOS/Linux
   source venv/bin/activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Set up environment variables:
   Copy `.env.example` to `.env` and fill in the necessary values.

5. Run the FastAPI server:
   ```bash
   uvicorn app.main:app --reload
   ```
   The API will be available at `http://localhost:8000`.
   API Documentation is available at `http://localhost:8000/docs`.

### 2. Mobile Setup

1. Navigate to the mobile directory:
   ```bash
   cd mobile
   ```
2. Install dependencies:
   ```bash
   flutter pub get
   ```
3. Update API URL:
   Ensure `lib/core/constants.dart` points to your active backend (e.g., `10.0.2.2` for Android Emulators accessing `localhost`).
4. Run the app:
   ```bash
   flutter run
   ```

## Step 1 Features

- JWT-based User Authentication (Register/Login/Logout)
- Profile Management
- Emergency Contacts CRUD (Create, Read, Update, Delete)
- Modern, accessible, and responsive UI design in Flutter.

## Future Development Phases

The following features will be implemented in subsequent phases:
- Phase 2 → SOS functionality
- Phase 3 → GPS tracking
- Phase 4 → Emergency Notifications
- Phase 5 → Live Location Tracking
- Phase 6 → Evidence Collection
- Phase 7 → AI Risk Assessment
- Phase 8 → Emergency Dashboard


## WhatsApp and browser permission fixes

See `WHATSAPP_SETUP.md` for the corrected Twilio/WhatsApp setup, public evidence URL requirements, browser permission behavior, and the in-app WhatsApp connection test.
