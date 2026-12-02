"""HttpOnly cookie helpers and double-submit signed CSRF protection."""

import hmac
import secrets
from typing import Literal, cast

from fastapi import Request, Response, status
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.core.config import get_settings
from app.core.exceptions import AppError

SameSiteMode = Literal["lax", "strict", "none"]


def _csrf_serializer() -> URLSafeTimedSerializer:
    settings = get_settings()
    return URLSafeTimedSerializer(settings.SECRET_KEY, salt="dron-ai-csrf")


def generate_csrf_token() -> str:
    """Create a cryptographically random, server-signed double-submit CSRF token."""
    nonce = secrets.token_urlsafe(24)
    return _csrf_serializer().dumps({"n": nonce})


def verify_csrf_token(token: str, *, max_age_seconds: int = 60 * 60 * 24 * 7) -> bool:
    """Validate a signed double-submit CSRF token."""
    if not token:
        return False
    try:
        data = _csrf_serializer().loads(token, max_age=max_age_seconds)
    except (BadSignature, SignatureExpired):
        return False
    return isinstance(data, dict) and isinstance(data.get("n"), str)


def set_auth_cookies(
    response: Response,
    *,
    access_token: str,
    refresh_token: str,
    csrf_token: str | None = None,
) -> str:
    """Attach HttpOnly access/refresh cookies and readable CSRF token cookie to response."""
    settings = get_settings()
    samesite = cast(SameSiteMode, settings.COOKIE_SAMESITE.lower())
    csrf_value = csrf_token or generate_csrf_token()
    auth_cookie_path = f"{settings.API_V1_PREFIX.rstrip('/')}/auth"

    response.set_cookie(
        key=settings.ACCESS_COOKIE_NAME,
        value=access_token,
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
        domain=settings.COOKIE_DOMAIN,
        secure=settings.COOKIE_SECURE,
        httponly=True,
        samesite=samesite,
    )
    response.set_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        value=refresh_token,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        path=auth_cookie_path,
        domain=settings.COOKIE_DOMAIN,
        secure=settings.COOKIE_SECURE,
        httponly=True,
        samesite=samesite,
    )
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value=csrf_value,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        path="/",
        domain=settings.COOKIE_DOMAIN,
        secure=settings.COOKIE_SECURE,
        httponly=False,
        samesite=samesite,
    )
    return csrf_value


def clear_auth_cookies(response: Response) -> None:
    """Expire authentication and CSRF cookies on logout."""
    settings = get_settings()
    auth_cookie_path = f"{settings.API_V1_PREFIX.rstrip('/')}/auth"
    response.delete_cookie(key=settings.ACCESS_COOKIE_NAME, path="/", domain=settings.COOKIE_DOMAIN)
    response.delete_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        path=auth_cookie_path,
        domain=settings.COOKIE_DOMAIN,
    )
    response.delete_cookie(key=settings.CSRF_COOKIE_NAME, path="/", domain=settings.COOKIE_DOMAIN)


def set_oauth_state_cookie(response: Response, value: str) -> None:
    """Attach a short-lived HttpOnly cookie binding GitHub OAuth state to the browser."""
    settings = get_settings()
    samesite = cast(SameSiteMode, settings.COOKIE_SAMESITE.lower())
    auth_cookie_path = f"{settings.API_V1_PREFIX.rstrip('/')}/auth"
    response.set_cookie(
        key=settings.OAUTH_STATE_COOKIE_NAME,
        value=value,
        max_age=settings.OAUTH_STATE_EXPIRE_SECONDS,
        path=auth_cookie_path,
        domain=settings.COOKIE_DOMAIN,
        secure=settings.COOKIE_SECURE,
        httponly=True,
        samesite=samesite,
    )


def clear_oauth_state_cookie(response: Response) -> None:
    """Expire the short-lived GitHub OAuth state cookie after callback handling."""
    settings = get_settings()
    samesite = cast(SameSiteMode, settings.COOKIE_SAMESITE.lower())
    auth_cookie_path = f"{settings.API_V1_PREFIX.rstrip('/')}/auth"
    response.delete_cookie(
        key=settings.OAUTH_STATE_COOKIE_NAME,
        path=auth_cookie_path,
        domain=settings.COOKIE_DOMAIN,
        secure=settings.COOKIE_SECURE,
        httponly=True,
        samesite=samesite,
    )


async def require_csrf(request: Request) -> None:
    """
    Enforce double-submit CSRF validation for cookie-authenticated unsafe requests.

    Clients authenticating solely via an explicit ``Authorization: Bearer`` header without
    relying on auth cookies bypass cookie CSRF checks safely.
    """
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return

    settings = get_settings()
    has_auth_cookie = bool(
        request.cookies.get(settings.ACCESS_COOKIE_NAME)
        or request.cookies.get(settings.REFRESH_COOKIE_NAME)
    )
    has_bearer = request.headers.get("Authorization", "").lower().startswith("bearer ")
    if has_bearer and not has_auth_cookie:
        return

    cookie_csrf = request.cookies.get(settings.CSRF_COOKIE_NAME, "")
    header_csrf = request.headers.get(settings.CSRF_HEADER_NAME, "")
    if (
        not cookie_csrf
        or not header_csrf
        or not hmac.compare_digest(cookie_csrf, header_csrf)
        or not verify_csrf_token(cookie_csrf)
    ):
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            message="CSRF validation failed",
        )
