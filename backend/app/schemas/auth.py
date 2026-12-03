"""Pydantic v2 authentication, verification, and RBAC user schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import NormalizedEmail


class RegisterRequest(BaseModel):
    """Payload to register a new student account."""

    email: NormalizedEmail
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=150)
    cohort_year: int | None = Field(default=None, ge=1900, le=2100)
    academic_branch: str | None = Field(default=None, max_length=100)
    college_code: str | None = Field(default=None, max_length=64)

    @field_validator("full_name")
    @classmethod
    def strip_full_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("full_name must contain at least 2 characters")
        return cleaned


class LoginRequest(BaseModel):
    """Payload for password-based authentication."""

    email: NormalizedEmail
    password: str = Field(..., min_length=1, max_length=128)


class UserProfileSummary(BaseModel):
    """Embedded student profile details returned with user payloads."""

    model_config = ConfigDict(from_attributes=True)

    full_name: str
    cohort_year: int | None = None
    academic_branch: str | None = None
    target_career_slug: str | None = None
    bio: str | None = None


class UserRead(BaseModel):
    """Public authenticated user representation (never exposes password hashes)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    college_id: uuid.UUID | None = None
    is_active: bool
    is_verified: bool
    is_guest: bool
    roles: list[str]
    profile: UserProfileSummary | None = None
    last_login_at: datetime | None = None
    created_at: datetime


class AuthResponse(BaseModel):
    """Authentication response returning user identity, CSRF token, and metadata."""

    success: bool = True
    message: str
    user: UserRead
    csrf_token: str
    access_token: str | None = None
    token_type: str = "bearer"
    expires_in: int


class CsrfTokenResponse(BaseModel):
    """CSRF double-submit cookie initialization payload."""

    success: bool = True
    csrf_token: str


class VerifyEmailRequest(BaseModel):
    """Token submission to confirm account email ownership."""

    token: str = Field(..., min_length=16, max_length=512)


class ResendVerificationRequest(BaseModel):
    """Request to reissue an email verification token."""

    email: NormalizedEmail


class ForgotPasswordRequest(BaseModel):
    """Request to initiate password reset flow."""

    email: NormalizedEmail


class ResetPasswordRequest(BaseModel):
    """Password reset payload using single-use reset token."""

    token: str = Field(..., min_length=16, max_length=512)
    new_password: str = Field(..., min_length=8, max_length=128)


class OAuthUrlResponse(BaseModel):
    """Authorization redirect URL payload for OAuth initiation."""

    success: bool = True
    authorization_url: str
    state: str
