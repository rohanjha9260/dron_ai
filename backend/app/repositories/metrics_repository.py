"""Repository for platform accounts, fetched telemetry metrics, and skill assessments."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.platform import PlatformAccount, PlatformMetric
from app.models.skill import SkillAssessment


class MetricsRepository:
    """Async repository for external telemetry snapshots and student skill assessments."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_platform_account(self, student_id: uuid.UUID) -> PlatformAccount | None:
        """Return the student's linked PlatformAccount if present."""
        stmt = select(PlatformAccount).where(PlatformAccount.student_id == student_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_or_create_platform_account(self, student_id: uuid.UUID) -> PlatformAccount:
        """Fetch or initialize a PlatformAccount row for ``student_id``."""
        existing = await self.get_platform_account(student_id)
        if existing is not None:
            return existing
        account = PlatformAccount(student_id=student_id)
        self.db.add(account)
        await self.db.flush()
        return account

    async def get_skill_assessment(self, student_id: uuid.UUID) -> SkillAssessment | None:
        """Return the student's SkillAssessment row if present."""
        stmt = select(SkillAssessment).where(SkillAssessment.student_id == student_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_or_create_skill_assessment(self, student_id: uuid.UUID) -> SkillAssessment:
        """Fetch or initialize a SkillAssessment row for ``student_id``."""
        existing = await self.get_skill_assessment(student_id)
        if existing is not None:
            return existing
        skill = SkillAssessment(student_id=student_id)
        self.db.add(skill)
        await self.db.flush()
        return skill

    async def record_platform_metric(
        self,
        *,
        student_id: uuid.UUID,
        provider: str,
        status: str,
        total_commits: int = 0,
        public_repos: int = 0,
        github_stars: int = 0,
        problems_solved: int = 0,
        easy_solved: int = 0,
        medium_solved: int = 0,
        hard_solved: int = 0,
        contest_rating: float = 0.0,
        languages_json: dict[str, Any] | None = None,
        raw_payload_json: dict[str, Any] | None = None,
        last_error: str | None = None,
        fetched_at: datetime | None = None,
    ) -> PlatformMetric:
        """Persist a provider telemetry snapshot."""
        metric = PlatformMetric(
            student_id=student_id,
            provider=provider,
            status=status,
            total_commits=total_commits,
            public_repos=public_repos,
            github_stars=github_stars,
            problems_solved=problems_solved,
            easy_solved=easy_solved,
            medium_solved=medium_solved,
            hard_solved=hard_solved,
            contest_rating=contest_rating,
            languages_json=languages_json,
            raw_payload_json=raw_payload_json,
            last_error=last_error,
            fetched_at=fetched_at,
        )
        self.db.add(metric)
        await self.db.flush()
        return metric

    async def get_latest_metric(
        self,
        student_id: uuid.UUID,
        provider: str,
        *,
        only_available: bool = False,
    ) -> PlatformMetric | None:
        """Return newest PlatformMetric snapshot for ``(student_id, provider)``."""
        stmt = select(PlatformMetric).where(
            PlatformMetric.student_id == student_id,
            PlatformMetric.provider == provider,
        )
        if only_available:
            stmt = stmt.where(PlatformMetric.status == "available")
        stmt = stmt.order_by(PlatformMetric.created_at.desc()).limit(1)
        return (await self.db.execute(stmt)).scalar_one_or_none()
