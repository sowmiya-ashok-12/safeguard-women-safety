import uuid
from datetime import datetime
from fastapi import APIRouter, HTTPException, Depends, status
from pymongo.errors import ServerSelectionTimeoutError, PyMongoError
from fastapi.security import OAuth2PasswordRequestForm
from app.schemas.auth import UserCreate, UserResponse, Token, UserLogin
from app.services.auth_service import get_password_hash, verify_password, create_access_token
from app.database import get_database

router = APIRouter(prefix="/auth", tags=["auth"])

@router.post("/register", response_model=UserResponse)
async def register(user: UserCreate):
    db = get_database()
    email = user.email.lower()
    
    try:
        existing_user = await db.users.find_one({"email": email})
    except ServerSelectionTimeoutError:
        print(f"DB connection error while checking user {email}")
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Database unavailable")
    except PyMongoError as e:
        print(f"DB error while checking user {email}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Database error")
    if existing_user:
        print(f"Registration failed: Email {email} already exists")
        raise HTTPException(status_code=409, detail="Email already registered")
        
    hashed_password = get_password_hash(user.password)
    user_id = str(uuid.uuid4())
    new_user = {
        "_id": user_id,
        "name": user.name,
        "email": email,
        "password_hash": hashed_password,
        "created_at": datetime.utcnow()
    }
    
    try:
        await db.users.insert_one(new_user)
    except ServerSelectionTimeoutError:
        print(f"DB connection error while inserting user {email}")
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Database unavailable")
    except PyMongoError as e:
        print(f"DB error while inserting user {email}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Database error")
    new_user["id"] = new_user["_id"]
    return new_user

@router.post("/login", response_model=Token)
async def login(user_credentials: UserLogin):
    db = get_database()
    email = user_credentials.email.lower()
    
    user = await db.users.find_one({"email": email})
    if not user:
        print(f"Login failed: User with email {email} not found")
        raise HTTPException(status_code=401, detail="Invalid credentials")
        
    if not verify_password(user_credentials.password, user["password_hash"]):
        print(f"Login failed: Incorrect password for {email}")
        raise HTTPException(status_code=401, detail="Invalid credentials")
        
    access_token = create_access_token(data={"sub": str(user["_id"])})
    print(f"Login successful for {email}")
    return {"access_token": access_token, "token_type": "bearer"}
