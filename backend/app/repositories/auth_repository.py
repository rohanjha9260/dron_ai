"""Authentication session, OAuth link, verification token, and audit log repository."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditLog
from app.models.auth import OAuthAccount, RefreshSession, VerificationToken


class AuthRepository:
    """Async repository for refresh sessions, OAuth accounts, tokens, and audits."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create_refresh_session(
        self,
        *,
        user_id: uuid.UUID,
        token_jti: str,
        token_hash: str,
        token_family_id: uuid.UUID,
        expires_at: datetime,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> RefreshSession:
        """Persist a new active refresh session inside a token family."""
        session = RefreshSession(
            user_id=user_id,
            token_jti=token_jti,
            token_hash=token_hash,
            token_family_id=token_family_id,
            expires_at=expires_at,
            user_agent=user_agent[:512] if user_agent else None,
            ip_address=ip_address[:64] if ip_address else None,
        )
        self.db.add(session)
        await self.db.flush()
        return session

    async def get_refresh_session_by_hash(self, token_hash: str) -> RefreshSession | None:
        """Fetch refresh session matching keyed SHA-256 token hash."""
        stmt = select(RefreshSession).where(RefreshSession.token_hash == token_hash)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_refresh_session_by_jti(self, token_jti: str) -> RefreshSession | None:
        """Fetch refresh session matching token JTI."""
        stmt = select(RefreshSession).where(RefreshSession.token_jti == token_jti)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def claim_refresh_session(
        self, session_id: uuid.UUID, *, revoked_at: datetime
    ) -> bool:
        """Atomically claim an active refresh session; return True iff one row updated."""
        stmt = (
            update(RefreshSession)
            .where(
                RefreshSession.id == session_id,
                RefreshSession.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at)
        )
        result = await self.db.execute(stmt)
        await self.db.flush()
        return int(getattr(result, "rowcount", 0) or 0) == 1

    async def revoke_family(self, family_id: uuid.UUID) -> None:
        """Revoke every active refresh session belonging to ``family_id``."""
        now = datetime.now(UTC)
        stmt = (
            update(RefreshSession)
            .where(
                RefreshSession.token_family_id == family_id,
                RefreshSession.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        await self.db.execute(stmt)
        await self.db.flush()

    async def revoke_all_user_sessions(self, user_id: uuid.UUID) -> None:
        """Revoke all active refresh sessions for a user (e.g., on password reset)."""
        now = datetime.now(UTC)
        stmt = (
            update(RefreshSession)
            .where(
                RefreshSession.user_id == user_id,
                RefreshSession.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        await self.db.execute(stmt)
        await self.db.flush()

    async def create_verification_token(
        self,
        *,
        user_id: uuid.UUID,
        purpose: str,
        token_hash: str,
        expires_at: datetime,
    ) -> VerificationToken:
        """Store a single-use hashed email verification or password reset token."""
        token = VerificationToken(
            user_id=user_id,
            purpose=purpose,
            token_hash=token_hash,
            expires_at=expires_at,
        )
        self.db.add(token)
        await self.db.flush()
        return token

    async def get_verification_token(
        self, *, token_hash: str, purpose: str
    ) -> VerificationToken | None:
        """Retrieve a verification/reset token by hash and purpose."""
        stmt = select(VerificationToken).where(
            VerificationToken.token_hash == token_hash,
            VerificationToken.purpose == purpose,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def consume_verification_token(
        self, *, token_id: uuid.UUID, used_at: datetime
    ) -> bool:
        """Atomically mark a single-use token consumed only if still unused."""
        stmt = (
            update(VerificationToken)
            .where(
                VerificationToken.id == token_id,
                VerificationToken.used_at.is_(None),
            )
            .values(used_at=used_at)
        )
        result = await self.db.execute(stmt)
        await self.db.flush()
        return int(getattr(result, "rowcount", 0) or 0) == 1

    async def invalidate_unused_tokens(self, *, user_id: uuid.UUID, purpose: str) -> None:
        """Expire prior unused tokens for ``(user_id, purpose)`` before issuing a new one."""
        now = datetime.now(UTC)
        stmt = (
            update(VerificationToken)
            .where(
                VerificationToken.user_id == user_id,
                VerificationToken.purpose == purpose,
                VerificationToken.used_at.is_(None),
            )
            .values(used_at=now)
        )
        await self.db.execute(stmt)
        await self.db.flush()

    async def get_oauth_account(
        self, *, provider: str, provider_account_id: str
    ) -> OAuthAccount | None:
        """Look up a linked external OAuth identity."""
        stmt = select(OAuthAccount).where(
            OAuthAccount.provider == provider,
            OAuthAccount.provider_account_id == provider_account_id,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def upsert_oauth_account(
        self,
        *,
        user_id: uuid.UUID,
        provider: str,
        provider_account_id: str,
        provider_username: str | None,
        provider_email: str | None,
    ) -> OAuthAccount:
        """Link or update an OAuth identity for ``user_id``."""
        existing = await self.get_oauth_account(
            provider=provider, provider_account_id=provider_account_id
        )
        if existing is not None:
            existing.provider_username = provider_username
            existing.provider_email = provider_email
            await self.db.flush()
            return existing

        account = OAuthAccount(
            user_id=user_id,
            provider=provider,
            provider_account_id=provider_account_id,
            provider_username=provider_username,
            provider_email=provider_email,
        )
        self.db.add(account)
        await self.db.flush()
        return account

    async def record_audit(
        self,
        *,
        action: str,
        actor_user_id: uuid.UUID | None = None,
        college_id: uuid.UUID | None = None,
        resource_type: str | None = None,
        resource_id: str | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
        request_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> AuditLog:
        """Append an immutable security/domain event record to audit_logs."""
        entry = AuditLog(
            actor_user_id=actor_user_id,
            college_id=college_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            ip_address=ip_address[:64] if ip_address else None,
            user_agent=user_agent[:512] if user_agent else None,
            request_id=request_id,
            metadata_json=metadata,
        )
        self.db.add(entry)
        await self.db.flush()
        return entry
