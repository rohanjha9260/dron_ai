"""AI mock interview session and individual question evaluation models."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import (
    Base,
    JSONBType,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)

if TYPE_CHECKING:
    from app.models.user import User


class InterviewSession(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Mock technical, system design, or behavioral interview session."""

    __tablename__ = "interview_sessions"

    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    target_role: Mapped[str] = mapped_column(String(150), nullable=False)
    difficulty: Mapped[str] = mapped_column(String(64), default="Senior", nullable=False)
    mode: Mapped[str] = mapped_column(String(32), default="written", nullable=False)
    overall_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    readiness_grade: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="in_progress", nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    summary_json: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)

    student: Mapped["User"] = relationship("User", back_populates="interview_sessions")
    responses: Mapped[list["InterviewResponse"]] = relationship(
        "InterviewResponse",
        back_populates="session",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class InterviewResponse(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Candidate answer and structured evaluation metrics for an interview prompt."""

    __tablename__ = "interview_responses"

    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("interview_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    question_code: Mapped[str] = mapped_column(String(100), nullable=False)
    question_title: Mapped[str] = mapped_column(String(300), nullable=False)
    answer_text: Mapped[str] = mapped_column(Text, nullable=False)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    feedback_json: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)

    session: Mapped["InterviewSession"] = relationship(
        "InterviewSession", back_populates="responses"
    )
