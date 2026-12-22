"""FastAPI authentication and RBAC authorization dependencies."""

import uuid
from collections.abc import Callable, Coroutine
from typing import Annotated, Any

from fastapi import Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import decode_token
from app.db.session import get_db
from app.models.rbac import TENANT_SCOPED_ROLES, RoleName
from app.models.user import User
from app.repositories.user_repository import UserRepository

DbSessionDep = Annotated[AsyncSession, Depends(get_db)]


def _extract_access_token(request: Request) -> str | None:
    settings = get_settings()
    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if token:
            return token
    cookie_token = request.cookies.get(settings.ACCESS_COOKIE_NAME)
    return cookie_token or None


async def get_current_user(
    request: Request,
    db: DbSessionDep,
) -> User:
    """Resolve the currently authenticated user from Bearer header or HttpOnly cookie."""
    token = _extract_access_token(request)
    if not token:
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            message="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    claims = decode_token(token, expected_type="access")
    try:
        user_id = uuid.UUID(str(claims["sub"]))
    except ValueError as exc:
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            message="Invalid authentication subject",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    repo = UserRepository(db)
    user = await repo.get_by_id(user_id)
    if user is None or not user.is_active:
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            message="User account not found or inactive",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


CurrentUserDep = Annotated[User, Depends(get_current_user)]


def get_client_meta(request: Request) -> tuple[str | None, str | None]:
    """Extract client IP address and User-Agent safely for audit trails."""
    ip = request.client.host if request.client else None
    ua = request.headers.get("User-Agent")
    return ip, ua


def require_roles(
    *allowed_roles: RoleName | str,
) -> Callable[[CurrentUserDep], Coroutine[Any, Any, User]]:
    """Build a FastAPI dependency enforcing that the caller holds at least one allowed role."""
    normalized_allowed = {
        str(r.value if isinstance(r, RoleName) else r) for r in allowed_roles
    }

    async def _enforce_roles(user: CurrentUserDep) -> User:
        user_roles = {
            ur.role.name
            for ur in user.user_roles
            if ur.role is not None
            and (ur.role.name not in TENANT_SCOPED_ROLES or ur.college_id is not None)
        }
        if not user_roles & normalized_allowed:
            raise AppError(
                status_code=status.HTTP_403_FORBIDDEN,
                message="Insufficient permissions for this resource",
            )
        return user

    return _enforce_roles
