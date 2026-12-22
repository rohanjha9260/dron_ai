"""Repository for AI mock interview sessions and graded responses."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.interview import InterviewResponse, InterviewSession


class InterviewRepository:
    """Async repository managing InterviewSession and InterviewResponse records."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create_session(
        self,
        *,
        student_id: uuid.UUID,
        target_role: str,
        difficulty: str,
        mode: str,
    ) -> InterviewSession:
        """Create a new in-progress mock interview session."""
        session = InterviewSession(
            student_id=student_id,
            target_role=target_role,
            difficulty=difficulty,
            mode=mode,
            status="in_progress",
        )
        self.db.add(session)
        await self.db.flush()
        loaded = await self.get_session_for_student(session.id, student_id)
        assert loaded is not None
        return loaded

    async def list_sessions(self, student_id: uuid.UUID) -> list[InterviewSession]:
        """List all interview sessions owned by ``student_id`` newest-first."""
        stmt = (
            select(InterviewSession)
            .where(InterviewSession.student_id == student_id)
            .options(selectinload(InterviewSession.responses))
            .order_by(InterviewSession.created_at.desc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_session_for_student(
        self, session_id: uuid.UUID, student_id: uuid.UUID
    ) -> InterviewSession | None:
        """Fetch an interview session and responses owned by ``student_id``."""
        stmt = (
            select(InterviewSession)
            .where(
                InterviewSession.id == session_id,
                InterviewSession.student_id == student_id,
            )
            .options(selectinload(InterviewSession.responses))
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def add_response(
        self,
        *,
        session_id: uuid.UUID,
        question_code: str,
        question_title: str,
        answer_text: str,
        duration_seconds: int | None,
        score: float,
        feedback_json: dict[str, Any],
    ) -> InterviewResponse:
        """Persist a scored interview answer under ``session_id``."""
        response = InterviewResponse(
            session_id=session_id,
            question_code=question_code,
            question_title=question_title,
            answer_text=answer_text,
            duration_seconds=duration_seconds,
            score=score,
            feedback_json=feedback_json,
        )
        self.db.add(response)
        await self.db.flush()
        return response

    async def complete_session(
        self,
        session: InterviewSession,
        *,
        overall_score: float,
        readiness_grade: str,
        summary_json: dict[str, Any],
    ) -> InterviewSession:
        """Finalize an interview session with overall score and readiness summary."""
        session.overall_score = overall_score
        session.readiness_grade = readiness_grade
        session.summary_json = summary_json
        session.status = "completed"
        session.completed_at = datetime.now(UTC)
        await self.db.flush()
        return session
