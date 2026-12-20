from enum import Enum
import re
from typing import Literal, Optional
from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.datetime_utils import UTCDateTime


SupportedAssistantLanguage = Literal["te", "en", "hi"]


class UserRole(str, Enum):
    ADMIN = "admin"
    INSPECTOR = "inspector"
    REVIEWER = "reviewer"
    CONSUMER = "consumer"
    VIEWER = "viewer"


CONSUMER_TIER_ROLES = (UserRole.CONSUMER, UserRole.VIEWER)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    expected_role: Optional[UserRole] = None


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)
    department: Optional[str] = Field(default=None, max_length=120)
    account_type: Literal["viewer", "consumer"] = "viewer"

    @field_validator("password")
    @classmethod
    def _validate_password_strength(cls, v: str) -> str:
        if not re.search(r"[A-Za-z]", v) or not re.search(r"\d", v):
            raise ValueError("Password must be at least 8 characters and include both letters and numbers.")
        return v


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    department: Optional[str] = Field(default=None, max_length=120)
    preferred_language: Optional[SupportedAssistantLanguage] = None
    voice_output_enabled: Optional[bool] = None


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=6, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


class AdminUserCreateRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)
    role: UserRole = UserRole.VIEWER
    department: Optional[str] = Field(default=None, max_length=120)
    is_active: bool = True


class AdminUserUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    role: Optional[UserRole] = None
    department: Optional[str] = Field(default=None, max_length=120)
    is_active: Optional[bool] = None


class UserPublic(BaseModel):
    id: str
    email: str
    full_name: str
    role: UserRole
    department: Optional[str] = None
    is_active: bool
    preferred_language: Optional[SupportedAssistantLanguage] = None
    voice_output_enabled: bool = True
    created_at: UTCDateTime
    last_login_at: Optional[UTCDateTime] = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: UTCDateTime
    user: UserPublic


class SystemSettingsSchema(BaseModel):
    allow_self_registration: bool = False
    self_registration_role: UserRole = UserRole.VIEWER
    max_image_size_mb: int = Field(default=15, ge=1, le=50)
    ocr_low_confidence_threshold: float = Field(default=65.0, ge=30.0, le=95.0)
    session_expire_minutes: int = Field(default=480, ge=15, le=1440)


class SystemSettingsUpdate(BaseModel):
    allow_self_registration: Optional[bool] = None
    max_image_size_mb: Optional[int] = Field(default=None, ge=1, le=50)
    ocr_low_confidence_threshold: Optional[float] = Field(default=None, ge=30.0, le=95.0)
    session_expire_minutes: Optional[int] = Field(default=None, ge=15, le=1440)
