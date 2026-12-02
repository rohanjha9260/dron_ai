"""Academic semester progression model with integrity constraints."""

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.user import User


class AcademicRecord(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Semester-level academic performance record matching legacy academic_history."""

    __tablename__ = "academic_records"
    __table_args__ = (
        UniqueConstraint("student_id", "semester", name="uq_academic_records_student_semester"),
        Index("ix_academic_records_student_id", "student_id"),
        CheckConstraint("semester >= 1 AND semester <= 12", name="ck_academic_semester_range"),
        CheckConstraint("cgpa >= 0.0 AND cgpa <= 10.0", name="ck_academic_cgpa_range"),
        CheckConstraint(
            "attendance_pct >= 0.0 AND attendance_pct <= 100.0",
            name="ck_academic_attendance_range",
        ),
        CheckConstraint("active_backlogs >= 0", name="ck_academic_backlogs_nonnegative"),
    )

    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    college_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("colleges.id", ondelete="SET NULL"),
        nullable=True,
    )
    semester: Mapped[int] = mapped_column(Integer, nullable=False)
    cgpa: Mapped[float] = mapped_column(Float, nullable=False)
    attendance_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    active_backlogs: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    source: Mapped[str] = mapped_column(String(32), default="manual", nullable=False)

    student: Mapped["User"] = relationship("User", back_populates="academic_records")
