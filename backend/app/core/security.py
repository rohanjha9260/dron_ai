"""Core security primitives: Argon2id hashing, legacy bcrypt upgrade, JWT, and HMAC tokens."""

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import bcrypt
import jwt
from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import status
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.core.config import get_settings
from app.core.exceptions import AppError

_ARGON2_HASHER = PasswordHasher(
    time_cost=2,
    memory_cost=65536,
    parallelism=2,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)

_JWT_ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _ARGON2_HASHER.hash(password)


def verify_password(password: str, stored_hash: str | None) -> tuple[bool, bool]:
    """
    Verify plaintext password against Argon2id or legacy bcrypt hash.

    Returns:
        Tuple ``(is_valid, needs_rehash)`` so migrated legacy bcrypt users
        are transparently upgraded to Argon2id upon login.
    """
    if not stored_hash:
        return False, False

    if stored_hash.startswith("$argon2"):
        try:
            _ARGON2_HASHER.verify(stored_hash, password)
        except (VerifyMismatchError, InvalidHashError):
            return False, False
        return True, _ARGON2_HASHER.check_needs_rehash(stored_hash)

    if stored_hash.startswith(("$2a$", "$2b$", "$2y$")):
        try:
            valid = bcrypt.checkpw(
                password.encode("utf-8")[:72],
                stored_hash.encode("utf-8"),
            )
            return valid, valid
        except ValueError:
            return False, False

    return False, False


def hash_token(raw_token: str) -> str:
    """Derive a keyed SHA-256 hex digest for storing refresh/verification tokens safely."""
    settings = get_settings()
    return hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        raw_token.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def generate_opaque_token(nbytes: int = 32) -> tuple[str, str]:
    """Generate a URL-safe random token and its keyed SHA-256 digest."""
    raw = secrets.token_urlsafe(nbytes)
    return raw, hash_token(raw)


def create_access_token(
    *,
    user_id: uuid.UUID,
    roles: list[str],
    college_id: uuid.UUID | None = None,
    email: str | None = None,
) -> tuple[str, str, datetime]:
    """Mint a short-lived signed JWT access token."""
    settings = get_settings()
    now = datetime.now(UTC)
    expires_at = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    jti = uuid.uuid4().hex
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "jti": jti,
        "type": "access",
        "roles": roles,
        "college_id": str(college_id) if college_id else None,
        "email": email,
        "iat": now,
        "exp": expires_at,
    }
    encoded = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=_JWT_ALGORITHM)
    return encoded, jti, expires_at


def create_refresh_token(
    *,
    user_id: uuid.UUID,
    family_id: uuid.UUID,
) -> tuple[str, str, str, datetime]:
    """Mint a rotating signed JWT refresh token returning ``(raw_jwt, jti, token_hash, exp)``."""
    settings = get_settings()
    now = datetime.now(UTC)
    expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    jti = uuid.uuid4().hex
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "jti": jti,
        "fam": str(family_id),
        "type": "refresh",
        "iat": now,
        "exp": expires_at,
    }
    encoded = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=_JWT_ALGORITHM)
    return encoded, jti, hash_token(encoded), expires_at


def decode_token(token: str, *, expected_type: str = "access") -> dict[str, Any]:
    """Decode and validate a JWT token, enforcing token type and signature."""
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[_JWT_ALGORITHM])
    except jwt.PyJWTError as exc:
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            message="Invalid or expired authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if payload.get("type") != expected_type or not payload.get("sub"):
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            message="Invalid token type",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return dict(payload)


def create_oauth_state_token(data: dict[str, Any]) -> str:
    """Create a short-lived signed state parameter for GitHub OAuth CSRF defense."""
    settings = get_settings()
    serializer = URLSafeTimedSerializer(settings.SECRET_KEY, salt="dron-ai-github-oauth")
    return serializer.dumps(data)


def verify_oauth_state_token(
    state: str,
    *,
    expected_nonce: str | None = None,
    max_age_seconds: int = 600,
) -> dict[str, Any]:
    """Validate signed GitHub OAuth state and verify optional browser-bound nonce."""
    settings = get_settings()
    serializer = URLSafeTimedSerializer(settings.SECRET_KEY, salt="dron-ai-github-oauth")
    try:
        payload = serializer.loads(state, max_age=max_age_seconds)
    except (BadSignature, SignatureExpired) as exc:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            message="Invalid or expired OAuth state",
        ) from exc
    if not isinstance(payload, dict):
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            message="Malformed OAuth state",
        )
    if expected_nonce is not None:
        nonce = payload.get("nonce")
        if (
            not isinstance(nonce, str)
            or not nonce
            or not hmac.compare_digest(nonce, expected_nonce)
        ):
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                message="Invalid or mismatched OAuth state",
            )
    return payload
