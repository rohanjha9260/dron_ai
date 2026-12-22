"""User identity and normalized student profile models."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import (
    Base,
    JSONBType,
    SoftDeleteMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)

if TYPE_CHECKING:
    from app.models.academic import AcademicRecord
    from app.models.auth import OAuthAccount, RefreshSession, VerificationToken
    from app.models.career import CareerMatch
    from app.models.college import College
    from app.models.interview import InterviewSession
    from app.models.platform import PlatformAccount, PlatformMetric
    from app.models.prediction import Prediction
    from app.models.rbac import UserRole
    from app.models.roadmap import Roadmap
    from app.models.skill import SkillAssessment


class User(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """Core user identity record supporting Argon2id credentials, OAuth, and RBAC."""

    __tablename__ = "users"

    legacy_student_id: Mapped[int | None] = mapped_column(
        Integer,
        unique=True,
        nullable=True,
        index=True,
    )
    college_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("colleges.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_guest: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    college: Mapped["College | None"] = relationship("College", back_populates="users")
    profile: Mapped["StudentProfile | None"] = relationship(
        "StudentProfile",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    user_roles: Mapped[list["UserRole"]] = relationship(
        "UserRole",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    refresh_sessions: Mapped[list["RefreshSession"]] = relationship(
        "RefreshSession",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    oauth_accounts: Mapped[list["OAuthAccount"]] = relationship(
        "OAuthAccount",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    verification_tokens: Mapped[list["VerificationToken"]] = relationship(
        "VerificationToken",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    academic_records: Mapped[list["AcademicRecord"]] = relationship(
        "AcademicRecord",
        back_populates="student",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    platform_account: Mapped["PlatformAccount | None"] = relationship(
        "PlatformAccount",
        back_populates="student",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    platform_metrics: Mapped[list["PlatformMetric"]] = relationship(
        "PlatformMetric",
        back_populates="student",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    skill_assessment: Mapped["SkillAssessment | None"] = relationship(
        "SkillAssessment",
        back_populates="student",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    predictions: Mapped[list["Prediction"]] = relationship(
        "Prediction",
        back_populates="student",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    career_matches: Mapped[list["CareerMatch"]] = relationship(
        "CareerMatch",
        back_populates="student",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    roadmaps: Mapped[list["Roadmap"]] = relationship(
        "Roadmap",
        back_populates="student",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    interview_sessions: Mapped[list["InterviewSession"]] = relationship(
        "InterviewSession",
        back_populates="student",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class StudentProfile(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Normalized academic & career profile separated from authentication credentials."""

    __tablename__ = "student_profiles"
    __table_args__ = (
        CheckConstraint(
            "cohort_year IS NULL OR (cohort_year >= 1900 AND cohort_year <= 2100)",
            name="ck_student_profiles_cohort_year",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    cohort_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    academic_branch: Mapped[str | None] = mapped_column(String(100), nullable=True)
    target_career_slug: Mapped[str | None] = mapped_column(String(100), nullable=True)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)

    user: Mapped["User"] = relationship("User", back_populates="profile")
