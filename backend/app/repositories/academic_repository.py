"""Repository for student semester academic records."""

import uuid

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.academic import AcademicRecord


class AcademicRepository:
    """Async repository managing student semester AcademicRecord entries."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list_by_student(self, student_id: uuid.UUID) -> list[AcademicRecord]:
        """Return semester records ordered chronologically by semester."""
        stmt = (
            select(AcademicRecord)
            .where(AcademicRecord.student_id == student_id)
            .order_by(AcademicRecord.semester.asc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_latest(self, student_id: uuid.UUID) -> AcademicRecord | None:
        """Return the highest-semester academic record for ``student_id``."""
        stmt = (
            select(AcademicRecord)
            .where(AcademicRecord.student_id == student_id)
            .order_by(AcademicRecord.semester.desc())
            .limit(1)
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_semester(self, student_id: uuid.UUID, semester: int) -> AcademicRecord | None:
        """Fetch a single semester record for ``student_id``."""
        stmt = select(AcademicRecord).where(
            AcademicRecord.student_id == student_id,
            AcademicRecord.semester == semester,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def upsert_semester(
        self,
        *,
        student_id: uuid.UUID,
        college_id: uuid.UUID | None,
        semester: int,
        cgpa: float,
        attendance_pct: float = 0.0,
        active_backlogs: int = 0,
        source: str = "manual",
    ) -> AcademicRecord:
        """Insert or update a semester academic record."""
        existing = await self.get_semester(student_id, semester)
        if existing is not None:
            existing.cgpa = cgpa
            existing.attendance_pct = attendance_pct
            existing.active_backlogs = active_backlogs
            existing.source = source
            await self.db.flush()
            return existing

        record = AcademicRecord(
            student_id=student_id,
            college_id=college_id,
            semester=semester,
            cgpa=cgpa,
            attendance_pct=attendance_pct,
            active_backlogs=active_backlogs,
            source=source,
        )
        try:
            async with self.db.begin_nested():
                self.db.add(record)
                await self.db.flush()
            return record
        except IntegrityError:
            existing = await self.get_semester(student_id, semester)
            if existing is None:
                raise
            existing.cgpa = cgpa
            existing.attendance_pct = attendance_pct
            existing.active_backlogs = active_backlogs
            existing.source = source
            await self.db.flush()
            return existing

    async def delete_semester(self, student_id: uuid.UUID, semester: int) -> bool:
        """Delete a semester record if owned by ``student_id``."""
        stmt = delete(AcademicRecord).where(
            AcademicRecord.student_id == student_id,
            AcademicRecord.semester == semester,
        )
        result = await self.db.execute(stmt)
        await self.db.flush()
        return int(getattr(result, "rowcount", 0) or 0) > 0
