from datetime import datetime, timezone
from typing import Any, Dict, Tuple

from fastapi import APIRouter, Depends, HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.deps import get_current_user, get_token_payload_and_user
from app.core.config import settings
from app.core.database import get_database
from app.core.security import create_access_token, hash_password, verify_password
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    TokenResponse,
    UserPublic,
    UserRole,
)

router = APIRouter(prefix="/auth", tags=["Authentication & Profile"])


def _doc_to_public(doc: Dict[str, Any]) -> UserPublic:
    return UserPublic(
        id=str(doc["_id"]),
        email=doc["email"],
        full_name=doc["full_name"],
        role=UserRole(doc["role"]),
        department=doc.get("department"),
        is_active=doc["is_active"],
        created_at=doc["created_at"],
        last_login_at=doc.get("last_login_at"),
    )


@router.get("/registration-status")
async def registration_status(db: AsyncIOMotorDatabase = Depends(get_database)):
    cfg = await db.system_settings.find_one({"_id": "global"}) or {}
    return {"allow_self_registration": bool(cfg.get("allow_self_registration", False))}


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, db: AsyncIOMotorDatabase = Depends(get_database)) -> TokenResponse:
    cfg = await db.system_settings.find_one({"_id": "global"}) or {}
    if not cfg.get("allow_self_registration", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Self-registration is currently disabled by Administrator.",
        )

    email = payload.email.lower().strip()
    if await db.users.find_one({"email": email}):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    now = datetime.now(timezone.utc)
    # Self-registration is strictly restricted to read-only Viewer role to prevent privilege escalation
    assigned_role = UserRole.VIEWER.value
    user_doc = {
        "email": email,
        "full_name": payload.full_name.strip(),
        "password_hash": hash_password(payload.password),
        "role": assigned_role,
        "department": payload.department.strip() if payload.department else "External / Viewer",
        "is_active": True,
        "created_at": now,
        "last_login_at": now,
    }
    res = await db.users.insert_one(user_doc)
    user_doc["_id"] = res.inserted_id

    exp_mins = int(cfg.get("session_expire_minutes", settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    token, expires_at, _ = create_access_token(subject=email, role=assigned_role, expire_minutes=exp_mins)
    await db.audit_logs.insert_one({
        "actor_email": email,
        "action": "USER_SELF_REGISTERED",
        "resource_type": "user",
        "resource_id": str(res.inserted_id),
        "details": {"role": assigned_role},
        "timestamp": now,
    })
    return TokenResponse(access_token=token, expires_at=expires_at, user=_doc_to_public(user_doc))


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest, db: AsyncIOMotorDatabase = Depends(get_database)) -> TokenResponse:
    email = payload.email.lower().strip()
    now = datetime.now(timezone.utc)
    user_doc = await db.users.find_one({"email": email})
    if not user_doc or not verify_password(payload.password, user_doc["password_hash"]):
        await db.audit_logs.insert_one({
            "actor_email": email,
            "action": "AUTH_LOGIN_FAILED",
            "resource_type": "auth",
            "resource_id": email,
            "details": {"reason": "invalid_credentials"},
            "timestamp": now,
        })
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    if not user_doc.get("is_active", True):
        await db.audit_logs.insert_one({
            "actor_email": email,
            "action": "AUTH_LOGIN_BLOCKED",
            "resource_type": "auth",
            "resource_id": email,
            "details": {"reason": "account_disabled"},
            "timestamp": now,
        })
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled")

    await db.users.update_one({"_id": user_doc["_id"]}, {"$set": {"last_login_at": now}})
    user_doc["last_login_at"] = now

    cfg = await db.system_settings.find_one({"_id": "global"}) or {}
    exp_mins = int(cfg.get("session_expire_minutes", settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    token, expires_at, _ = create_access_token(subject=email, role=user_doc["role"], expire_minutes=exp_mins)

    await db.audit_logs.insert_one({
        "actor_email": email,
        "action": "AUTH_LOGIN_SUCCESS",
        "resource_type": "auth",
        "resource_id": email,
        "details": {"role": user_doc["role"]},
        "timestamp": now,
    })
    return TokenResponse(access_token=token, expires_at=expires_at, user=_doc_to_public(user_doc))


@router.post("/logout")
async def logout(
    ctx: Tuple[Dict[str, Any], UserPublic] = Depends(get_token_payload_and_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    payload, user = ctx
    jti = payload.get("jti")
    exp_ts = payload.get("exp")
    now = datetime.now(timezone.utc)
    if jti and exp_ts:
        await db.revoked_tokens.update_one(
            {"jti": jti},
            {
                "$set": {
                    "jti": jti,
                    "actor_email": user.email,
                    "expires_at": datetime.fromtimestamp(int(exp_ts), tz=timezone.utc),
                    "revoked_at": now,
                }
            },
            upsert=True,
        )
    await db.audit_logs.insert_one({
        "actor_email": user.email,
        "action": "AUTH_LOGOUT",
        "resource_type": "auth",
        "resource_id": user.email,
        "details": {},
        "timestamp": now,
    })
    return {"status": "logged_out"}


@router.get("/me", response_model=UserPublic)
async def me(current_user: UserPublic = Depends(get_current_user)) -> UserPublic:
    return current_user


@router.patch("/me", response_model=UserPublic)
async def update_profile(
    payload: ProfileUpdateRequest,
    current_user: UserPublic = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> UserPublic:
    updates = payload.model_dump(exclude_unset=True)
    if updates:
        await db.users.update_one({"email": current_user.email}, {"$set": updates})
        await db.audit_logs.insert_one({
            "actor_email": current_user.email,
            "action": "PROFILE_UPDATED",
            "resource_type": "user",
            "resource_id": current_user.id,
            "details": {"fields": list(updates.keys())},
            "timestamp": datetime.now(timezone.utc),
        })
    doc = await db.users.find_one({"email": current_user.email})
    return _doc_to_public(doc)  # type: ignore[arg-type]


@router.post("/change-password")
async def change_password(
    payload: ChangePasswordRequest,
    current_user: UserPublic = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    user_doc = await db.users.find_one({"email": current_user.email})
    if not user_doc or not verify_password(payload.current_password, user_doc["password_hash"]):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")

    await db.users.update_one(
        {"_id": user_doc["_id"]},
        {"$set": {"password_hash": hash_password(payload.new_password)}},
    )
    await db.audit_logs.insert_one({
        "actor_email": current_user.email,
        "action": "PASSWORD_CHANGED",
        "resource_type": "user",
        "resource_id": current_user.id,
        "details": {},
        "timestamp": datetime.now(timezone.utc),
    })
    return {"status": "password_updated"}
