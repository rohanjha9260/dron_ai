"""Authentication, token rotation, verification, and GitHub OAuth business logic."""

import logging
import secrets
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

import httpx
from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import request_id_ctx
from app.core.security import (
    create_access_token,
    create_oauth_state_token,
    create_refresh_token,
    decode_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    verify_oauth_state_token,
    verify_password,
)
from app.models.platform import PlatformAccount
from app.models.rbac import TENANT_SCOPED_ROLES, RoleName
from app.models.user import User
from app.repositories.auth_repository import AuthRepository
from app.repositories.user_repository import UserRepository
from app.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    UserProfileSummary,
    UserRead,
)

logger = logging.getLogger(__name__)

_DUMMY_PASSWORD_HASH = hash_password("dron-ai-constant-time-dummy-password")

TokenDispatchHook = Callable[[str, str, str], Awaitable[None]]


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


async def _default_token_dispatcher(purpose: str, email: str, raw_token: str) -> None:
    """Default development dispatcher logging token delivery events without printing secrets."""
    logger.info("Dispatched single-use %s token to %s (len=%d)", purpose, email, len(raw_token))


async def _fetch_github_dict(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    error_message: str,
    headers: dict[str, str],
    data: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Execute a GitHub OAuth/API request and decode a JSON object or raise 502."""
    try:
        resp = (
            await client.post(url, headers=headers, data=data)
            if method == "POST"
            else await client.get(url, headers=headers)
        )
    except httpx.HTTPError as exc:
        raise AppError(status_code=status.HTTP_502_BAD_GATEWAY, message=error_message) from exc
    if resp.status_code != 200:
        raise AppError(status_code=status.HTTP_502_BAD_GATEWAY, message=error_message)
    try:
        payload = resp.json()
    except ValueError as exc:
        raise AppError(status_code=status.HTTP_502_BAD_GATEWAY, message=error_message) from exc
    if not isinstance(payload, dict):
        raise AppError(status_code=status.HTTP_502_BAD_GATEWAY, message=error_message)
    return payload


@dataclass(slots=True)
class IssuedAuthBundle:
    """Complete authentication result paired with tokens for cookie/header attachment."""

    user: UserRead
    access_token: str
    refresh_token: str
    expires_in: int


def user_to_read_schema(user: User) -> UserRead:
    """Convert an eagerly loaded User ORM object to its safe Pydantic schema."""
    roles = [
        ur.role.name
        for ur in user.user_roles
        if ur.role is not None
        and (ur.role.name not in TENANT_SCOPED_ROLES or ur.college_id is not None)
    ]
    if not roles:
        roles = [RoleName.STUDENT.value]
    profile_summary = (
        UserProfileSummary.model_validate(user.profile) if user.profile is not None else None
    )
    return UserRead(
        id=user.id,
        email=user.email,
        college_id=user.college_id,
        is_active=user.is_active,
        is_verified=user.is_verified,
        is_guest=user.is_guest,
        roles=sorted(set(roles)),
        profile=profile_summary,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


class AuthService:
    """Service coordinating authentication, RBAC, session rotation, and OAuth."""

    def __init__(
        self,
        db: AsyncSession,
        *,
        token_dispatcher: TokenDispatchHook | None = None,
        http_client_factory: Callable[[], httpx.AsyncClient] | None = None,
    ) -> None:
        self.db = db
        self.users = UserRepository(db)
        self.auth = AuthRepository(db)
        self._dispatch_token = token_dispatcher or _default_token_dispatcher
        self._http_client_factory = http_client_factory or (
            lambda: httpx.AsyncClient(timeout=10.0)
        )

    async def _issue_session_bundle(
        self,
        user: User,
        *,
        family_id: uuid.UUID | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> IssuedAuthBundle:
        settings = get_settings()
        user_read = user_to_read_schema(user)
        access_token, _access_jti, _access_exp = create_access_token(
            user_id=user.id,
            roles=user_read.roles,
            college_id=user.college_id,
            email=user.email,
        )
        session_family = family_id or uuid.uuid4()
        refresh_token, refresh_jti, refresh_hash, refresh_exp = create_refresh_token(
            user_id=user.id,
            family_id=session_family,
        )
        session = await self.auth.create_refresh_session(
            user_id=user.id,
            token_jti=refresh_jti,
            token_hash=refresh_hash,
            token_family_id=session_family,
            expires_at=refresh_exp,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        await self.users.touch_last_login(user)
        # Re-read updated last_login_at into schema
        user_read = user_to_read_schema(user)
        _ = session
        return IssuedAuthBundle(
            user=user_read,
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )

    async def register(
        self,
        payload: RegisterRequest,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> IssuedAuthBundle:
        """Register a new student account, send verification token, and open a session."""
        settings = get_settings()
        if payload.email == "guest@dron.ai":
            raise AppError(status_code=status.HTTP_409_CONFLICT, message="Email is reserved")

        existing = await self.users.get_by_email(payload.email)
        if existing is not None:
            raise AppError(
                status_code=status.HTTP_409_CONFLICT,
                message="Email is already registered",
            )

        college_id: uuid.UUID | None = None
        if payload.college_code:
            college = await self.users.get_college_by_code(payload.college_code)
            if college is None:
                raise AppError(
                    status_code=status.HTTP_404_NOT_FOUND,
                    message="College code not found",
                )
            college_id = college.id

        user = await self.users.create_student_account(
            email=payload.email,
            password_hash=hash_password(payload.password),
            full_name=payload.full_name,
            cohort_year=payload.cohort_year,
            academic_branch=payload.academic_branch,
            college_id=college_id,
            is_verified=False,
        )

        raw_verify, verify_hash = generate_opaque_token()
        verify_ttl = timedelta(hours=settings.EMAIL_VERIFICATION_EXPIRE_HOURS)
        await self.auth.create_verification_token(
            user_id=user.id,
            purpose="email_verify",
            token_hash=verify_hash,
            expires_at=datetime.now(UTC) + verify_ttl,
        )

        bundle = await self._issue_session_bundle(
            user, ip_address=ip_address, user_agent=user_agent
        )
        await self.auth.record_audit(
            action="auth.register",
            actor_user_id=user.id,
            college_id=user.college_id,
            resource_type="user",
            resource_id=str(user.id),
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id_ctx.get(),
        )
        await self.db.commit()
        await self._dispatch_token("email_verify", user.email, raw_verify)
        return bundle

    async def login(
        self,
        payload: LoginRequest,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> IssuedAuthBundle:
        """Authenticate credentials (supporting Argon2id and transparent bcrypt upgrade)."""
        user = await self.users.get_by_email(payload.email)
        valid_pw = False
        needs_rehash = False
        if user is None or not user.is_active or not user.password_hash:
            # Perform dummy Argon2id work so missing/passwordless accounts match credential timing
            verify_password(payload.password, _DUMMY_PASSWORD_HASH)
        else:
            valid_pw, needs_rehash = verify_password(payload.password, user.password_hash)

        if user is None or not user.is_active or not valid_pw:
            await self.auth.record_audit(
                action="auth.login.failed",
                actor_user_id=user.id if user else None,
                college_id=user.college_id if user else None,
                resource_type="user",
                resource_id=str(user.id) if user else None,
                ip_address=ip_address,
                user_agent=user_agent,
                request_id=request_id_ctx.get(),
                metadata={"email": payload.email},
            )
            await self.db.commit()
            raise AppError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                message="Invalid email or password",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if needs_rehash:
            user.password_hash = hash_password(payload.password)
            await self.db.flush()

        bundle = await self._issue_session_bundle(
            user, ip_address=ip_address, user_agent=user_agent
        )
        await self.auth.record_audit(
            action="auth.login.success",
            actor_user_id=user.id,
            college_id=user.college_id,
            resource_type="user",
            resource_id=str(user.id),
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id_ctx.get(),
            metadata={"upgraded_legacy_hash": needs_rehash},
        )
        await self.db.commit()
        return bundle

    async def refresh(
        self,
        raw_refresh_token: str,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> IssuedAuthBundle:
        """
        Rotate a refresh token inside its family; revoke the entire family on reuse.
        """
        claims = decode_token(raw_refresh_token, expected_type="refresh")
        token_hash_val = hash_token(raw_refresh_token)
        session = await self.auth.get_refresh_session_by_hash(token_hash_val)
        if session is None:
            raise AppError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                message="Refresh session not found",
                headers={"WWW-Authenticate": "Bearer"},
            )

        now = datetime.now(UTC)
        claimed = await self.auth.claim_refresh_session(session.id, revoked_at=now)
        if not claimed:
            # Compromised or replayed rotated token: invalidate full family
            await self.auth.revoke_family(session.token_family_id)
            await self.auth.record_audit(
                action="auth.refresh.reuse_detected",
                actor_user_id=session.user_id,
                resource_type="refresh_session",
                resource_id=str(session.id),
                ip_address=ip_address,
                user_agent=user_agent,
                request_id=request_id_ctx.get(),
                metadata={"family_id": str(session.token_family_id)},
            )
            await self.db.commit()
            raise AppError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                message="Refresh token reuse detected; session family revoked",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if _ensure_utc(session.expires_at) <= now:
            await self.db.commit()
            raise AppError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                message="Refresh session expired",
                headers={"WWW-Authenticate": "Bearer"},
            )

        user_id = uuid.UUID(str(claims["sub"]))
        user = await self.users.get_by_id(user_id)
        if user is None or not user.is_active:
            await self.auth.revoke_family(session.token_family_id)
            await self.db.commit()
            raise AppError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                message="Account is inactive",
                headers={"WWW-Authenticate": "Bearer"},
            )

        settings = get_settings()
        user_read = user_to_read_schema(user)
        new_access_token, _a_jti, _a_exp = create_access_token(
            user_id=user.id,
            roles=user_read.roles,
            college_id=user.college_id,
            email=user.email,
        )
        new_refresh, new_jti, new_hash, new_exp = create_refresh_token(
            user_id=user.id,
            family_id=session.token_family_id,
        )
        new_session = await self.auth.create_refresh_session(
            user_id=user.id,
            token_jti=new_jti,
            token_hash=new_hash,
            token_family_id=session.token_family_id,
            expires_at=new_exp,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        session.replaced_by_session_id = new_session.id
        await self.db.flush()
        await self.auth.record_audit(
            action="auth.refresh",
            actor_user_id=user.id,
            college_id=user.college_id,
            resource_type="refresh_session",
            resource_id=str(new_session.id),
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id_ctx.get(),
        )
        await self.db.commit()
        return IssuedAuthBundle(
            user=user_read,
            access_token=new_access_token,
            refresh_token=new_refresh,
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )

    async def logout(
        self,
        *,
        raw_refresh_token: str | None,
        actor_user_id: uuid.UUID | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> None:
        """Revoke the caller's active refresh token family and log sign-out."""
        revoked_user_id = actor_user_id
        if raw_refresh_token:
            token_hash_val = hash_token(raw_refresh_token)
            session = await self.auth.get_refresh_session_by_hash(token_hash_val)
            if session is not None:
                revoked_user_id = session.user_id
                await self.auth.revoke_family(session.token_family_id)
        await self.auth.record_audit(
            action="auth.logout",
            actor_user_id=revoked_user_id,
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id_ctx.get(),
        )
        await self.db.commit()

    async def verify_email(
        self,
        raw_token: str,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> None:
        """Validate single-use email verification token and mark user verified."""
        record = await self.auth.get_verification_token(
            token_hash=hash_token(raw_token),
            purpose="email_verify",
        )
        now = datetime.now(UTC)
        if (
            record is None
            or record.used_at is not None
            or _ensure_utc(record.expires_at) <= now
        ):
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                message="Invalid or expired verification token",
            )

        user = await self.users.get_by_id(record.user_id)
        if user is None:
            raise AppError(status_code=status.HTTP_404_NOT_FOUND, message="Account not found")

        consumed = await self.auth.consume_verification_token(
            token_id=record.id, used_at=now
        )
        if not consumed:
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                message="Invalid or expired verification token",
            )
        user.is_verified = True
        await self.auth.record_audit(
            action="auth.email_verified",
            actor_user_id=user.id,
            college_id=user.college_id,
            resource_type="user",
            resource_id=str(user.id),
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id_ctx.get(),
        )
        await self.db.commit()

    async def resend_verification(
        self,
        email: str,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> None:
        """Reissue email verification token cleanly without disclosing account existence."""
        user = await self.users.get_by_email(email)
        if user is None or user.is_verified:
            return

        settings = get_settings()
        await self.auth.invalidate_unused_tokens(user_id=user.id, purpose="email_verify")
        raw_token, token_hash_val = generate_opaque_token()
        verify_ttl = timedelta(hours=settings.EMAIL_VERIFICATION_EXPIRE_HOURS)
        await self.auth.create_verification_token(
            user_id=user.id,
            purpose="email_verify",
            token_hash=token_hash_val,
            expires_at=datetime.now(UTC) + verify_ttl,
        )
        await self.auth.record_audit(
            action="auth.verification_resent",
            actor_user_id=user.id,
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id_ctx.get(),
        )
        await self.db.commit()
        await self._dispatch_token("email_verify", user.email, raw_token)

    async def request_password_reset(
        self,
        email: str,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> None:
        """Issue a single-use password reset token if the account exists (no enumeration)."""
        user = await self.users.get_by_email(email)
        if user is None or not user.is_active:
            return

        settings = get_settings()
        await self.auth.invalidate_unused_tokens(user_id=user.id, purpose="password_reset")
        raw_token, token_hash_val = generate_opaque_token()
        reset_ttl = timedelta(minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES)
        await self.auth.create_verification_token(
            user_id=user.id,
            purpose="password_reset",
            token_hash=token_hash_val,
            expires_at=datetime.now(UTC) + reset_ttl,
        )
        await self.auth.record_audit(
            action="auth.password_reset.requested",
            actor_user_id=user.id,
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id_ctx.get(),
        )
        await self.db.commit()
        await self._dispatch_token("password_reset", user.email, raw_token)

    async def reset_password(
        self,
        *,
        raw_token: str,
        new_password: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> None:
        """Reset password with Argon2id and revoke every existing refresh session."""
        record = await self.auth.get_verification_token(
            token_hash=hash_token(raw_token),
            purpose="password_reset",
        )
        now = datetime.now(UTC)
        if (
            record is None
            or record.used_at is not None
            or _ensure_utc(record.expires_at) <= now
        ):
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                message="Invalid or expired password reset token",
            )

        user = await self.users.get_by_id(record.user_id)
        if user is None or not user.is_active:
            raise AppError(status_code=status.HTTP_404_NOT_FOUND, message="Account not found")

        consumed = await self.auth.consume_verification_token(
            token_id=record.id, used_at=now
        )
        if not consumed:
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                message="Invalid or expired password reset token",
            )
        user.password_hash = hash_password(new_password)
        await self.auth.revoke_all_user_sessions(user.id)
        await self.auth.record_audit(
            action="auth.password_reset.completed",
            actor_user_id=user.id,
            college_id=user.college_id,
            resource_type="user",
            resource_id=str(user.id),
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id_ctx.get(),
        )
        await self.db.commit()

    def build_github_login_url(self) -> tuple[str, str, str]:
        """Construct GitHub OAuth authorization URL with browser-bound nonce and signed state."""
        settings = get_settings()
        if not settings.GITHUB_CLIENT_ID or not settings.GITHUB_CLIENT_SECRET:
            raise AppError(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                message="GitHub OAuth is not configured on this server",
            )

        nonce = secrets.token_urlsafe(24)
        state = create_oauth_state_token({"nonce": nonce})
        query = urlencode(
            {
                "client_id": settings.GITHUB_CLIENT_ID,
                "redirect_uri": settings.GITHUB_REDIRECT_URI,
                "scope": "read:user user:email",
                "state": state,
            }
        )
        return f"https://github.com/login/oauth/authorize?{query}", state, nonce

    async def handle_github_callback(
        self,
        *,
        code: str,
        state: str,
        expected_nonce: str | None,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> IssuedAuthBundle:
        """Verify state & browser nonce, exchange code, link/provision user, and open session."""
        settings = get_settings()
        if not settings.GITHUB_CLIENT_ID or not settings.GITHUB_CLIENT_SECRET:
            raise AppError(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                message="GitHub OAuth is not configured on this server",
            )

        if not expected_nonce:
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                message="Invalid or mismatched OAuth state",
            )
        verify_oauth_state_token(
            state,
            expected_nonce=expected_nonce,
            max_age_seconds=settings.OAUTH_STATE_EXPIRE_SECONDS,
        )

        async with self._http_client_factory() as client:
            token_data = await _fetch_github_dict(
                client,
                "POST",
                "https://github.com/login/oauth/access_token",
                error_message="Failed to exchange GitHub OAuth code",
                headers={"Accept": "application/json"},
                data={
                    "client_id": settings.GITHUB_CLIENT_ID,
                    "client_secret": settings.GITHUB_CLIENT_SECRET,
                    "code": code,
                    "redirect_uri": settings.GITHUB_REDIRECT_URI,
                },
            )
            gh_token = token_data.get("access_token")
            if not gh_token:
                raise AppError(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    message="GitHub OAuth code exchange rejected",
                )

            gh_headers = {
                "Authorization": f"Bearer {gh_token}",
                "Accept": "application/vnd.github+json",
            }
            gh_user = await _fetch_github_dict(
                client,
                "GET",
                "https://api.github.com/user",
                error_message="Unable to fetch GitHub user profile",
                headers=gh_headers,
            )
            gh_id = str(gh_user.get("id", ""))
            gh_login = gh_user.get("login")
            gh_name = gh_user.get("name") or gh_login or "GitHub Student"

            if not gh_id:
                raise AppError(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    message="GitHub profile missing user ID",
                )

            primary_email = gh_user.get("email")
            email_verified = False
            try:
                emails_resp = await client.get(
                    "https://api.github.com/user/emails", headers=gh_headers
                )
                emails_data = emails_resp.json() if emails_resp.status_code == 200 else None
            except (httpx.HTTPError, ValueError) as exc:
                raise AppError(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    message="Unable to fetch GitHub user profile",
                ) from exc
            if isinstance(emails_data, list):
                verified_emails = [
                    item
                    for item in emails_data
                    if isinstance(item, dict) and item.get("verified") is True
                ]
                primary_match = next(
                    (item for item in verified_emails if item.get("primary")), None
                )
                chosen = primary_match or (verified_emails[0] if verified_emails else None)
                if chosen and chosen.get("email"):
                    primary_email = chosen["email"]
                    email_verified = True

        if not primary_email:
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                message="A verified email address from GitHub is required",
            )
        normalized_email = str(primary_email).strip().lower()

        oauth_link = await self.auth.get_oauth_account(
            provider="github", provider_account_id=gh_id
        )
        user: User | None = None
        if oauth_link is not None:
            user = await self.users.get_by_id(oauth_link.user_id)
        if user is None and email_verified:
            user = await self.users.get_by_email(normalized_email)
        if user is None:
            user = await self.users.create_student_account(
                email=normalized_email,
                password_hash=None,
                full_name=str(gh_name)[:150],
                is_verified=email_verified,
                github_username=str(gh_login) if gh_login else None,
            )
        elif not user.is_active:
            raise AppError(
                status_code=status.HTTP_403_FORBIDDEN,
                message="Account is disabled",
            )
        else:
            if email_verified and not user.is_verified:
                # Neutralize unverified pre-registered credentials/sessions before auto-linking
                user.password_hash = None
                await self.auth.revoke_all_user_sessions(user.id)
                user.is_verified = True
            # Sync linked GitHub handle onto PlatformAccount if unset
            pa_stmt = select(PlatformAccount).where(PlatformAccount.student_id == user.id)
            pa = (await self.db.execute(pa_stmt)).scalar_one_or_none()
            if pa is not None and gh_login and not pa.github_username:
                pa.github_username = str(gh_login)
                pa.github_status = "linked"

        await self.auth.upsert_oauth_account(
            user_id=user.id,
            provider="github",
            provider_account_id=gh_id,
            provider_username=str(gh_login) if gh_login else None,
            provider_email=normalized_email,
        )

        bundle = await self._issue_session_bundle(
            user, ip_address=ip_address, user_agent=user_agent
        )
        await self.auth.record_audit(
            action="auth.oauth_github",
            actor_user_id=user.id,
            college_id=user.college_id,
            resource_type="user",
            resource_id=str(user.id),
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id_ctx.get(),
            metadata={"github_login": gh_login},
        )
        await self.db.commit()
        return bundle
