"""External coding platform identity links and fetched telemetry metrics."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, JSONBType, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.user import User


class PlatformAccount(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Linked coding & professional profile handles (GitHub, LeetCode, LinkedIn)."""

    __tablename__ = "platform_accounts"

    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    github_username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    leetcode_username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    linkedin_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    github_status: Mapped[str] = mapped_column(String(32), default="unlinked", nullable=False)
    leetcode_status: Mapped[str] = mapped_column(String(32), default="unlinked", nullable=False)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sync_metadata_json: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)

    student: Mapped["User"] = relationship("User", back_populates="platform_account")


class PlatformMetric(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """External platform telemetry snapshot separated cleanly from self-assessed skills."""

    __tablename__ = "platform_metrics"
    __table_args__ = (
        Index("ix_platform_metrics_student_provider", "student_id", "provider"),
    )

    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)  # github | leetcode
    status: Mapped[str] = mapped_column(
        String(32), default="available", nullable=False
    )  # available | stale | unavailable
    total_commits: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    public_repos: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    github_stars: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    problems_solved: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    easy_solved: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    medium_solved: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    hard_solved: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    contest_rating: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    languages_json: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)
    raw_payload_json: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    student: Mapped["User"] = relationship("User", back_populates="platform_metrics")
