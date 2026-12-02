"""Career catalog and cosine-similarity student career match models."""

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, Float, ForeignKey, Index, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import (
    Base,
    CreatedAtMixin,
    JSONBType,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)

if TYPE_CHECKING:
    from app.models.prediction import Prediction
    from app.models.user import User


class CareerPath(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Canonical target career role with ideal skill benchmark vector."""

    __tablename__ = "career_paths"

    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    ideal_vector_json: Mapped[dict[str, Any] | list[float]] = mapped_column(
        JSONBType, nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    matches: Mapped[list["CareerMatch"]] = relationship(
        "CareerMatch",
        back_populates="career_path",
        passive_deletes=True,
    )


class CareerMatch(Base, UUIDPrimaryKeyMixin, CreatedAtMixin):
    """Computed cosine similarity career ranking for a student."""

    __tablename__ = "career_matches"
    __table_args__ = (
        Index("ix_career_matches_student_rank", "student_id", "rank"),
    )

    prediction_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("predictions.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    career_path_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("career_paths.id", ondelete="SET NULL"),
        nullable=True,
    )
    career_title: Mapped[str] = mapped_column(String(200), nullable=False)
    match_pct: Mapped[float] = mapped_column(Float, nullable=False)
    rank: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    gap_summary_json: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(
        JSONBType, nullable=True
    )

    prediction: Mapped["Prediction | None"] = relationship(
        "Prediction", back_populates="career_matches"
    )
    student: Mapped["User"] = relationship("User", back_populates="career_matches")
    career_path: Mapped["CareerPath | None"] = relationship(
        "CareerPath", back_populates="matches"
    )
