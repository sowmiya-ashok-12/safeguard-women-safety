import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Depends, status
from fastapi.security import OAuth2PasswordRequestForm
from pymongo.errors import ServerSelectionTimeoutError, PyMongoError

from app.schemas.auth import UserCreate, UserResponse, Token, UserLogin
from app.services.auth_service import (
    get_password_hash,
    verify_password,
    create_access_token,
)
from app.database import get_database


router = APIRouter(prefix="/auth", tags=["auth"])


# ============================================================
# REGISTER
# ============================================================

@router.post("/register", response_model=UserResponse)
async def register(user: UserCreate):
    db = get_database()
    email = user.email.lower()

    try:
        existing_user = await db.users.find_one({"email": email})

    except ServerSelectionTimeoutError:
        print(f"DB connection error while checking user {email}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable",
        )

    except PyMongoError as e:
        print(f"DB error while checking user {email}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error",
        )

    if existing_user:
        print(f"Registration failed: Email {email} already exists")
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    hashed_password = get_password_hash(user.password)
    user_id = str(uuid.uuid4())

    new_user = {
        "_id": user_id,
        "name": user.name,
        "email": email,
        "password_hash": hashed_password,
        "created_at": datetime.now(timezone.utc),
    }

    try:
        await db.users.insert_one(new_user)

    except ServerSelectionTimeoutError:
        print(f"DB connection error while inserting user {email}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable",
        )

    except PyMongoError as e:
        print(f"DB error while inserting user {email}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error",
        )

    new_user["id"] = new_user["_id"]

    return new_user


# ============================================================
# NORMAL LOGIN
# Used by the Flutter mobile application.
# Accepts JSON:
#
# {
#   "email": "safeguard.test@gmail.com",
#   "password": "SafeGuard@123"
# }
# ============================================================

@router.post("/login", response_model=Token)
async def login(user_credentials: UserLogin):
    db = get_database()

    email = user_credentials.email.lower()
    password = user_credentials.password

    try:
        user = await db.users.find_one({"email": email})

    except ServerSelectionTimeoutError:
        print(f"DB connection error while logging in {email}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable",
        )

    except PyMongoError as e:
        print(f"DB error while logging in {email}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error",
        )

    if not user:
        print(f"Login failed: User with email {email} not found")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )

    if not verify_password(password, user["password_hash"]):
        print(f"Login failed: Incorrect password for {email}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )

    access_token = create_access_token(
        data={"sub": str(user["_id"])}
    )

    print(f"Login successful for {email}")

    return {
        "access_token": access_token,
        "token_type": "bearer",
    }


# ============================================================
# OAUTH2 LOGIN
# Used by Swagger's "Authorize" button.
#
# Swagger sends:
# username = email
# password = password
#
# IMPORTANT:
# OAuth2 requires the field to be called "username",
# even though our actual username is the user's email.
# ============================================================

@router.post("/token", response_model=Token)
async def token(
    form_data: OAuth2PasswordRequestForm = Depends(),
):
    db = get_database()

    email = form_data.username.lower()
    password = form_data.password

    try:
        user = await db.users.find_one({"email": email})

    except ServerSelectionTimeoutError:
        print(f"DB connection error while OAuth login {email}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable",
        )

    except PyMongoError as e:
        print(f"DB error while OAuth login {email}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error",
        )

    if not user:
        print(f"OAuth login failed: User with email {email} not found")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not verify_password(password, user["password_hash"]):
        print(f"OAuth login failed: Incorrect password for {email}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(
        data={"sub": str(user["_id"])}
    )

    print(f"OAuth login successful for {email}")

    return {
        "access_token": access_token,
        "token_type": "bearer",
    }