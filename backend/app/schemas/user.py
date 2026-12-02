"""Pydantic v2 schemas for student profile, platform links, and skill assessments."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import AliasChoices, BaseModel, ConfigDict, Field

from app.schemas.auth import UserRead


class AcademicRecordInput(BaseModel):
    """Single semester academic performance upsert payload."""

    semester: int = Field(ge=1, le=12)
    cgpa: float = Field(ge=0.0, le=10.0)
    attendance_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    active_backlogs: int = Field(default=0, ge=0)
    source: str = Field(default="manual", min_length=1, max_length=32)


class AcademicRecordRead(BaseModel):
    """Serialized semester academic record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    student_id: uuid.UUID
    semester: int
    cgpa: float
    attendance_pct: float
    active_backlogs: int
    source: str
    created_at: datetime
    updated_at: datetime


class PlatformLinksUpdate(BaseModel):
    """External platform handles associated with a student account."""

    github_username: str | None = Field(
        default=None,
        validation_alias=AliasChoices("github_username", "github_handle"),
        max_length=255,
    )
    leetcode_username: str | None = Field(default=None, max_length=255)
    linkedin_url: str | None = Field(default=None, max_length=500)


class PlatformAccountRead(BaseModel):
    """Serialized student external platform account links and sync status."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    student_id: uuid.UUID
    github_username: str | None
    leetcode_username: str | None
    linkedin_url: str | None
    github_status: str
    leetcode_status: str
    last_synced_at: datetime | None


class SkillAssessmentUpdate(BaseModel):
    """Partial update payload for student 10-D skill assessment values."""

    dsa_score: float | None = Field(default=None, ge=0.0, le=100.0)
    python_prof: float | None = Field(default=None, ge=0.0, le=100.0)
    cpp_prof: float | None = Field(default=None, ge=0.0, le=100.0)
    aiml_knowledge: float | None = Field(default=None, ge=0.0, le=100.0)
    communication_score: float | None = Field(default=None, ge=0.0, le=100.0)
    total_commits: int | None = Field(default=None, ge=0)
    problems_solved: int | None = Field(default=None, ge=0)
    contest_rating: float | None = Field(default=None, ge=0.0)
    project_count: int | None = Field(default=None, ge=0)
    internship_exp: int | None = Field(default=None, ge=0)
    extra_skills_json: dict[str, Any] | None = None


class SkillAssessmentRead(BaseModel):
    """Serialized student 10-D skill assessment record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    student_id: uuid.UUID
    dsa_score: float
    python_prof: float
    cpp_prof: float
    aiml_knowledge: float
    total_commits: int
    problems_solved: int
    contest_rating: float
    project_count: int
    communication_score: float
    internship_exp: int
    extra_skills_json: dict[str, Any] | None = None
    updated_at: datetime


class ProfileUpdateRequest(BaseModel):
    """Consolidated profile update request matching legacy and Next.js forms."""

    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    cohort_year: int | None = Field(default=None, ge=1900, le=2100)
    academic_branch: str | None = Field(default=None, max_length=100)
    target_career_slug: str | None = Field(default=None, max_length=100)
    bio: str | None = Field(default=None, max_length=2000)
    academics: list[AcademicRecordInput] | None = None
    platform_links: PlatformLinksUpdate | None = Field(
        default=None,
        validation_alias=AliasChoices("platform_links", "links"),
    )
    skills: SkillAssessmentUpdate | None = None


class StudentFullProfileResponse(BaseModel):
    """Aggregated student profile envelope."""

    success: bool = True
    message: str | None = None
    user: UserRead
    academics: list[AcademicRecordRead]
    platform_links: PlatformAccountRead
    skills: SkillAssessmentRead
