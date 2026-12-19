from typing import Any, Callable, Dict, Iterable, Tuple
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.database import get_database
from app.core.security import decode_access_token
from app.schemas.auth import UserPublic, UserRole

bearer_scheme = HTTPBearer(auto_error=False)


async def get_token_payload_and_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> Tuple[Dict[str, Any], UserPublic]:
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing authentication token")

    try:
        payload = decode_access_token(credentials.credentials)
        email = payload.get("sub")
        jti = payload.get("jti")
        if not email:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject")
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired. Please sign in again.")
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication token")

    if jti:
        revoked = await db.revoked_tokens.find_one({"jti": jti}, {"_id": 1})
        if revoked:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session has been logged out")

    user_doc = await db.users.find_one({"email": email})
    if not user_doc or not user_doc.get("is_active", True):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Inactive or unknown user")

    pref_lang = user_doc.get("preferred_language")
    if pref_lang not in {"te", "en", "hi"}:
        pref_lang = None
    user = UserPublic(
        id=str(user_doc["_id"]),
        email=user_doc["email"],
        full_name=user_doc["full_name"],
        role=UserRole(user_doc["role"]),
        department=user_doc.get("department"),
        is_active=user_doc["is_active"],
        preferred_language=pref_lang,
        voice_output_enabled=bool(user_doc.get("voice_output_enabled", True)),
        created_at=user_doc["created_at"],
        last_login_at=user_doc.get("last_login_at"),
    )
    return payload, user


async def get_current_user(
    ctx: Tuple[Dict[str, Any], UserPublic] = Depends(get_token_payload_and_user),
) -> UserPublic:
    return ctx[1]


def require_roles(allowed_roles: Iterable[UserRole]) -> Callable[..., UserPublic]:
    allowed = {r.value for r in allowed_roles}

    async def _guard(current_user: UserPublic = Depends(get_current_user)) -> UserPublic:
        if current_user.role.value not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{current_user.role.value}' is not authorized for this operation",
            )
        return current_user

    return _guard
