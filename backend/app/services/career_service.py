"""Cosine Similarity career path recommendation service."""

import uuid
from typing import Any

from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.core.logging import request_id_ctx
from app.core.ml import get_career_recommender_instance, skill_assessment_to_10d
from app.models.career import CareerMatch, CareerPath
from app.repositories.auth_repository import AuthRepository
from app.repositories.career_repository import CareerRepository
from app.repositories.metrics_repository import MetricsRepository
from app.repositories.user_repository import UserRepository


class CareerService:
    """Service coordinating career catalog discovery and cosine similarity matching."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.users = UserRepository(db)
        self.metrics = MetricsRepository(db)
        self.careers = CareerRepository(db)
        self.auth = AuthRepository(db)

    async def _ensure_catalog(self) -> list[CareerPath]:
        recommender = get_career_recommender_instance()
        if recommender is None:
            raise AppError(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                message="Career recommender not available. Please contact an administrator.",
            )
        paths = await self.careers.seed_paths_from_catalog(recommender.get_catalog())
        return paths

    async def list_career_paths(self) -> list[CareerPath]:
        """Return active CareerPath catalog seeded from career_vectors.json."""
        paths = await self._ensure_catalog()
        await self.db.commit()
        return paths

    async def recommend_careers(
        self,
        student_id: uuid.UUID,
        *,
        top_k: int = 5,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> list[dict[str, Any]]:
        """Rank careers via Cosine Similarity and persist CareerMatch rows."""
        user = await self.users.get_by_id(student_id)
        if user is None:
            raise AppError(status_code=status.HTTP_404_NOT_FOUND, message="Student not found")

        skills = await self.metrics.get_skill_assessment(student_id)
        if skills is None:
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                message="Incomplete profile — cannot recommend careers. Missing: skill assessment.",
            )

        await self._ensure_catalog()
        recommender = get_career_recommender_instance()
        assert recommender is not None

        student_vec = skill_assessment_to_10d(skills)
        recs = recommender.recommend(student_vec, top_k=top_k)
        saved_matches = await self.careers.save_matches(student_id=student_id, items=recs)

        await self.auth.record_audit(
            action="career.recommended",
            actor_user_id=student_id,
            college_id=user.college_id,
            resource_type="career_match",
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id_ctx.get(),
            metadata={"top_k": top_k},
        )
        await self.db.commit()

        return [
            {
                "career": m.career_title,
                "match_pct": m.match_pct,
                "description": str(recs[idx].get("description", "")),
                "rank": m.rank,
                "career_path_id": m.career_path_id,
            }
            for idx, m in enumerate(saved_matches)
        ]

    async def list_recent_matches(
        self, student_id: uuid.UUID, *, limit: int = 20
    ) -> list[CareerMatch]:
        """Return persisted CareerMatch history for ``student_id``."""
        return await self.careers.list_recent_matches(student_id, limit=limit)
