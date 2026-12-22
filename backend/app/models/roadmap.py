"""Personalized learning roadmap and milestone task tracking models."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import (
    Base,
    JSONBType,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)

if TYPE_CHECKING:
    from app.models.user import User


class Roadmap(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Sequenced career remediation plan generated for a target role."""

    __tablename__ = "roadmaps"
    __table_args__ = (
        Index("ix_roadmaps_student_target", "student_id", "target_career_path"),
        Index(
            "uq_roadmaps_active_student_target",
            "student_id",
            "target_career_path",
            unique=True,
            postgresql_where=text("is_active IS TRUE"),
            sqlite_where=text("is_active = 1"),
        ),
    )

    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    target_career_path: Mapped[str] = mapped_column(String(200), nullable=False)
    skill_gaps_json: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(
        JSONBType, nullable=True
    )
    phases_json: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(
        JSONBType, nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    student: Mapped["User"] = relationship("User", back_populates="roadmaps")
    tasks: Mapped[list["RoadmapTask"]] = relationship(
        "RoadmapTask",
        back_populates="roadmap",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class RoadmapTask(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Actionable milestone task within a learning roadmap."""

    __tablename__ = "roadmap_tasks"

    roadmap_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("roadmaps.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    phase_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    phase_title: Mapped[str] = mapped_column(String(200), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    priority: Mapped[str] = mapped_column(String(32), default="medium", nullable=False)
    estimated_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    roadmap: Mapped["Roadmap"] = relationship("Roadmap", back_populates="tasks")
