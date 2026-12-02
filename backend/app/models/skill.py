"""Student skill assessment vector model matching the canonical 13D ML inputs."""

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import CheckConstraint, Float, ForeignKey, Integer, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, JSONBType, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.user import User


class SkillAssessment(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Normalized skill scores, counts, and soft-skill dimensions per student."""

    __tablename__ = "skill_assessments"
    __table_args__ = (
        CheckConstraint("dsa_score >= 0.0 AND dsa_score <= 100.0", name="ck_skill_dsa_range"),
        CheckConstraint(
            "python_prof >= 0.0 AND python_prof <= 100.0",
            name="ck_skill_python_range",
        ),
        CheckConstraint("cpp_prof >= 0.0 AND cpp_prof <= 100.0", name="ck_skill_cpp_range"),
        CheckConstraint(
            "aiml_knowledge >= 0.0 AND aiml_knowledge <= 100.0",
            name="ck_skill_aiml_range",
        ),
        CheckConstraint(
            "communication_score >= 0.0 AND communication_score <= 100.0",
            name="ck_skill_comm_range",
        ),
        CheckConstraint("total_commits >= 0", name="ck_skill_commits_nonnegative"),
        CheckConstraint("problems_solved >= 0", name="ck_skill_problems_nonnegative"),
        CheckConstraint("contest_rating >= 0.0", name="ck_skill_rating_nonnegative"),
        CheckConstraint("project_count >= 0", name="ck_skill_projects_nonnegative"),
        CheckConstraint("internship_exp >= 0", name="ck_skill_internship_nonnegative"),
    )

    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    dsa_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    python_prof: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    cpp_prof: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    aiml_knowledge: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    total_commits: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    problems_solved: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    contest_rating: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    project_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    communication_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    internship_exp: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    extra_skills_json: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)

    student: Mapped["User"] = relationship("User", back_populates="skill_assessment")
