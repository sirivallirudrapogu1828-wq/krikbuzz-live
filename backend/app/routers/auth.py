import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status

from app.database import DuplicateKeyError, get_db
from app.schemas import AuthResponse, LoginRequest, SignupRequest
from app.security import (
    create_access_token,
    get_current_user,
    hash_password,
    serialize_user,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def signup(payload: SignupRequest):
    db = get_db()
    email = payload.email.strip().lower()

    existing = await db.users.find_one({"email": email})
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    user_doc = {
        "id": str(uuid.uuid4()),
        "name": payload.name,
        "email": email,
        "password_hash": hash_password(payload.password),
        "role": "fan",  # Server-enforced: public signup can NEVER create admin
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    try:
        await db.users.insert_one(user_doc)
    except DuplicateKeyError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    token = create_access_token(
        user_id=user_doc["id"],
        email=user_doc["email"],
        role=user_doc["role"],
        name=user_doc["name"],
    )
    return {"token": token, "user": serialize_user(user_doc)}


@router.post("/login", response_model=AuthResponse)
async def login(payload: LoginRequest):
    db = get_db()
    email = payload.email.strip().lower()

    user = await db.users.find_one({"email": email})
    if not user or not verify_password(payload.password, user.get("password_hash", "")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    token = create_access_token(
        user_id=user["id"],
        email=user["email"],
        role=user["role"],
        name=user["name"],
    )
    return {"token": token, "user": serialize_user(user)}


@router.get("/me")
async def get_me(user: dict = Depends(get_current_user)):
    return {"user": serialize_user(user)}
