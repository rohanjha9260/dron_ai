"""Repository for learning roadmaps and actionable milestone tasks."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.roadmap import Roadmap, RoadmapTask


class RoadmapRepository:
    """Async repository managing Roadmap plans and child RoadmapTask items."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create_roadmap(
        self,
        *,
        student_id: uuid.UUID,
        target_career_path: str,
        skill_gaps_json: list[dict[str, Any]],
        phases_json: list[dict[str, Any]],
        task_rows: list[dict[str, Any]],
    ) -> Roadmap:
        """Create a new active roadmap and deactivate older ones for the same career."""
        for attempt in range(2):
            deactivate_stmt = (
                update(Roadmap)
                .where(
                    Roadmap.student_id == student_id,
                    Roadmap.target_career_path == target_career_path,
                    Roadmap.is_active.is_(True),
                )
                .values(is_active=False)
            )
            roadmap = Roadmap(
                student_id=student_id,
                target_career_path=target_career_path,
                skill_gaps_json=skill_gaps_json,
                phases_json=phases_json,
                is_active=True,
            )
            try:
                async with self.db.begin_nested():
                    await self.db.execute(deactivate_stmt)
                    self.db.add(roadmap)
                    await self.db.flush()
                break
            except IntegrityError:
                if attempt == 1:
                    raise

        for row in task_rows:
            task = RoadmapTask(
                roadmap_id=roadmap.id,
                phase_number=int(row["phase_number"]),
                phase_title=str(row["phase_title"]),
                title=str(row["title"]),
                description=row.get("description"),
                priority=str(row.get("priority", "medium")),
                estimated_hours=row.get("estimated_hours"),
            )
            self.db.add(task)
        await self.db.flush()

        loaded = await self.get_by_id_for_student(roadmap.id, student_id)
        assert loaded is not None
        return loaded

    async def list_by_student(self, student_id: uuid.UUID) -> list[Roadmap]:
        """List all roadmaps owned by ``student_id`` with milestone tasks loaded."""
        stmt = (
            select(Roadmap)
            .where(Roadmap.student_id == student_id)
            .options(selectinload(Roadmap.tasks))
            .order_by(Roadmap.created_at.desc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_by_id_for_student(
        self, roadmap_id: uuid.UUID, student_id: uuid.UUID
    ) -> Roadmap | None:
        """Fetch a single roadmap with tasks if owned by ``student_id``."""
        stmt = (
            select(Roadmap)
            .where(Roadmap.id == roadmap_id, Roadmap.student_id == student_id)
            .options(selectinload(Roadmap.tasks))
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def update_task_status(
        self,
        *,
        roadmap_id: uuid.UUID,
        task_id: uuid.UUID,
        student_id: uuid.UUID,
        is_completed: bool,
    ) -> RoadmapTask | None:
        """Toggle task completion status on a task belonging to ``student_id``."""
        stmt = (
            select(RoadmapTask)
            .join(Roadmap, RoadmapTask.roadmap_id == Roadmap.id)
            .where(
                RoadmapTask.id == task_id,
                RoadmapTask.roadmap_id == roadmap_id,
                Roadmap.student_id == student_id,
            )
        )
        task = (await self.db.execute(stmt)).scalar_one_or_none()
        if task is None:
            return None

        task.is_completed = is_completed
        task.completed_at = datetime.now(UTC) if is_completed else None
        await self.db.flush()
        return task
