from datetime import datetime, timezone
import math
from typing import Any, Dict, Optional

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.deps import require_roles
from app.core.database import get_database
from app.core.datetime_utils import ensure_utc
from app.core.security import hash_password
from app.schemas.auth import (
    AdminUserCreateRequest,
    AdminUserUpdateRequest,
    SystemSettingsSchema,
    SystemSettingsUpdate,
    UserPublic,
    UserRole,
)

router = APIRouter(prefix="/admin", tags=["Administration & Security"])


def _to_user_public(doc: Dict[str, Any]) -> UserPublic:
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


@router.get("/users")
async def list_users(
    search: Optional[str] = Query(default=None),
    role: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _: UserPublic = Depends(require_roles([UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    query: Dict[str, Any] = {}
    if role:
        query["role"] = role
    if search:
        query["$or"] = [
            {"email": {"$regex": search, "$options": "i"}},
            {"full_name": {"$regex": search, "$options": "i"}},
            {"department": {"$regex": search, "$options": "i"}},
        ]
    total = await db.users.count_documents(query)
    total_pages = max(1, math.ceil(total / page_size))
    skip = (page - 1) * page_size
    docs = (
        await db.users.find(query, {"password_hash": 0})
        .sort("created_at", -1)
        .skip(skip)
        .limit(page_size)
        .to_list(length=page_size)
    )
    return {
        "items": [_to_user_public(d) for d in docs],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }


@router.post("/users", response_model=UserPublic, status_code=status.HTTP_201_CREATED)
async def admin_create_user(
    payload: AdminUserCreateRequest,
    current_user: UserPublic = Depends(require_roles([UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> UserPublic:
    email = payload.email.lower().strip()
    if await db.users.find_one({"email": email}):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"User '{email}' already exists")

    now = datetime.now(timezone.utc)
    doc = {
        "email": email,
        "full_name": payload.full_name.strip(),
        "password_hash": hash_password(payload.password),
        "role": payload.role.value,
        "department": payload.department.strip() if payload.department else None,
        "is_active": payload.is_active,
        "created_at": now,
        "last_login_at": None,
    }
    res = await db.users.insert_one(doc)
    doc["_id"] = res.inserted_id

    await db.audit_logs.insert_one({
        "actor_email": current_user.email,
        "actor_role": current_user.role.value,
        "action": "ADMIN_USER_CREATED",
        "resource_type": "user",
        "resource_id": str(res.inserted_id),
        "details": {"email": email, "role": payload.role.value},
        "timestamp": now,
    })
    return _to_user_public(doc)


@router.patch("/users/{user_id}", response_model=UserPublic)
async def admin_update_user(
    user_id: str,
    payload: AdminUserUpdateRequest,
    current_user: UserPublic = Depends(require_roles([UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> UserPublic:
    try:
        oid = ObjectId(user_id)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid user_id")

    target = await db.users.find_one({"_id": oid}, {"password_hash": 0})
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    if target["email"] == current_user.email:
        if payload.is_active is False:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Administrator cannot deactivate own account")
        if payload.role is not None and payload.role != UserRole.ADMIN:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Administrator cannot demote own role")

    updates = payload.model_dump(exclude_unset=True, mode="json")
    if updates:
        await db.users.update_one({"_id": oid}, {"$set": updates})
        await db.audit_logs.insert_one({
            "actor_email": current_user.email,
            "actor_role": current_user.role.value,
            "action": "ADMIN_USER_UPDATED",
            "resource_type": "user",
            "resource_id": user_id,
            "details": {"target_email": target["email"], "updates": updates},
            "timestamp": datetime.now(timezone.utc),
        })

    updated = await db.users.find_one({"_id": oid}, {"password_hash": 0})
    return _to_user_public(updated)  # type: ignore[arg-type]


@router.get("/settings", response_model=SystemSettingsSchema)
async def get_settings(
    _: UserPublic = Depends(require_roles([UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> SystemSettingsSchema:
    doc = await db.system_settings.find_one({"_id": "global"}) or {}
    return SystemSettingsSchema(**{k: v for k, v in doc.items() if k in SystemSettingsSchema.model_fields})


@router.patch("/settings", response_model=SystemSettingsSchema)
async def update_settings(
    payload: SystemSettingsUpdate,
    current_user: UserPublic = Depends(require_roles([UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> SystemSettingsSchema:
    updates = payload.model_dump(exclude_unset=True, mode="json")
    if updates:
        now = datetime.now(timezone.utc)
        updates["updated_at"] = now
        updates["updated_by"] = current_user.email
        await db.system_settings.update_one({"_id": "global"}, {"$set": updates}, upsert=True)
        await db.audit_logs.insert_one({
            "actor_email": current_user.email,
            "actor_role": current_user.role.value,
            "action": "ADMIN_SETTINGS_UPDATED",
            "resource_type": "settings",
            "resource_id": "global",
            "details": {k: v for k, v in updates.items() if k not in ("updated_at", "updated_by")},
            "timestamp": now,
        })
    doc = await db.system_settings.find_one({"_id": "global"}) or {}
    return SystemSettingsSchema(**{k: v for k, v in doc.items() if k in SystemSettingsSchema.model_fields})


@router.get("/audit-logs")
async def get_audit_logs(
    action: Optional[str] = Query(default=None),
    actor_email: Optional[str] = Query(default=None),
    resource_type: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _: UserPublic = Depends(require_roles([UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    query: Dict[str, Any] = {}
    if action:
        query["action"] = {"$regex": action, "$options": "i"}
    if actor_email:
        query["actor_email"] = {"$regex": actor_email, "$options": "i"}
    if resource_type:
        query["resource_type"] = resource_type

    total = await db.audit_logs.count_documents(query)
    total_pages = max(1, math.ceil(total / page_size))
    skip = (page - 1) * page_size
    docs = (
        await db.audit_logs.find(query, {"_id": 0})
        .sort("timestamp", -1)
        .skip(skip)
        .limit(page_size)
        .to_list(length=page_size)
    )
    for d in docs:
        ts = ensure_utc(d.get("timestamp"))
        if ts is not None:
            d["timestamp"] = ts.isoformat()
    return {
        "items": docs,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }
