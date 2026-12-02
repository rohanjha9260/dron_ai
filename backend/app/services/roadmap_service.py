"""Skill-gap analyzer and personalized learning roadmap persistence service."""

import re
import uuid
from typing import Any

from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.core.logging import request_id_ctx
from app.core.ml import (
    ensure_ml_engine_on_path,
    get_career_recommender_instance,
    skill_assessment_to_10d,
)
from app.models.roadmap import Roadmap, RoadmapTask
from app.repositories.auth_repository import AuthRepository
from app.repositories.metrics_repository import MetricsRepository
from app.repositories.roadmap_repository import RoadmapRepository
from app.repositories.user_repository import UserRepository


def _estimate_task_hours(duration_str: str, task_count: int) -> float:
    match = re.search(r"(\d+)", duration_str)
    weeks = int(match.group(1)) if match else 4
    total_hours = float(weeks * 5)
    return round(total_hours / max(1, task_count), 1)


class RoadmapService:
    """Service coordinating gap analysis, roadmap generation, and task progress."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.users = UserRepository(db)
        self.metrics = MetricsRepository(db)
        self.roadmaps = RoadmapRepository(db)
        self.auth = AuthRepository(db)

    async def generate_roadmap(
        self,
        student_id: uuid.UUID,
        *,
        target_career: str,
        max_phases: int = 5,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> Roadmap:
        """Compute skill gaps vs target career, generate phased plan, and persist tasks."""
        user = await self.users.get_by_id(student_id)
        if user is None:
            raise AppError(status_code=status.HTTP_404_NOT_FOUND, message="Student not found")

        skills = await self.metrics.get_skill_assessment(student_id)
        if skills is None:
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                message="Incomplete profile — cannot generate roadmap. Missing: skill assessment.",
            )

        recommender = get_career_recommender_instance()
        if recommender is None:
            raise AppError(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                message="Career recommender not available. Please contact an administrator.",
            )

        cleaned_target = target_career.strip()
        try:
            career_vec = recommender.get_career_vector(cleaned_target)
        except ValueError as exc:
            raise AppError(status_code=status.HTTP_400_BAD_REQUEST, message=str(exc)) from exc

        ensure_ml_engine_on_path()
        from ml_engine.recommenders import analyze_gaps, generate_plan

        student_vec = skill_assessment_to_10d(skills)
        skill_gaps = analyze_gaps(student_vector=student_vec, career_vector=career_vec)
        phases = generate_plan(skill_gaps=skill_gaps, max_phases=max_phases)

        task_rows: list[dict[str, Any]] = []
        for phase in phases:
            tasks = list(phase.get("tasks", []))
            est = _estimate_task_hours(str(phase.get("duration", "4 weeks")), len(tasks))
            for task_title in tasks:
                task_rows.append(
                    {
                        "phase_number": int(phase["phase"]),
                        "phase_title": str(phase["title"]),
                        "title": str(task_title),
                        "description": str(phase.get("milestone", "")),
                        "priority": str(phase.get("priority", "medium")),
                        "estimated_hours": est,
                    }
                )

        try:
            roadmap = await self.roadmaps.create_roadmap(
                student_id=student_id,
                target_career_path=cleaned_target,
                skill_gaps_json=skill_gaps,
                phases_json=phases,
                task_rows=task_rows,
            )
            await self.auth.record_audit(
                action="roadmap.generated",
                actor_user_id=student_id,
                college_id=user.college_id,
                resource_type="roadmap",
                resource_id=str(roadmap.id),
                ip_address=ip_address,
                user_agent=user_agent,
                request_id=request_id_ctx.get(),
                metadata={"target_career": cleaned_target, "task_count": len(task_rows)},
            )
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        return roadmap

    async def list_roadmaps(self, student_id: uuid.UUID) -> list[Roadmap]:
        """List all saved roadmaps for ``student_id``."""
        return await self.roadmaps.list_by_student(student_id)

    async def get_roadmap(self, student_id: uuid.UUID, roadmap_id: uuid.UUID) -> Roadmap:
        """Fetch a single roadmap owned by ``student_id``."""
        roadmap = await self.roadmaps.get_by_id_for_student(roadmap_id, student_id)
        if roadmap is None:
            raise AppError(status_code=status.HTTP_404_NOT_FOUND, message="Roadmap not found")
        return roadmap

    async def update_task(
        self,
        *,
        student_id: uuid.UUID,
        roadmap_id: uuid.UUID,
        task_id: uuid.UUID,
        is_completed: bool,
    ) -> RoadmapTask:
        """Toggle task completion on an owned roadmap milestone."""
        try:
            task = await self.roadmaps.update_task_status(
                roadmap_id=roadmap_id,
                task_id=task_id,
                student_id=student_id,
                is_completed=is_completed,
            )
            if task is None:
                raise AppError(
                    status_code=status.HTTP_404_NOT_FOUND, message="Roadmap task not found"
                )
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        return task
