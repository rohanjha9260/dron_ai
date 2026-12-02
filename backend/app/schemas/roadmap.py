"""Pydantic v2 schemas for skill-gap analysis, personalized roadmaps, and tasks."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SkillGapItem(BaseModel):
    """Single skill deficiency entry."""

    skill: str
    current: float
    required: float
    gap: float
    gap_pct: float


class RoadmapGenerateRequest(BaseModel):
    """Target role and phase cap for personalized roadmap generation."""

    target_career: str = Field(min_length=1, max_length=200)
    max_phases: int = Field(default=5, ge=1, le=10)


class RoadmapTaskUpdateRequest(BaseModel):
    """Toggle task completion status."""

    is_completed: bool


class RoadmapTaskRead(BaseModel):
    """Serialized actionable milestone task."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    roadmap_id: uuid.UUID
    phase_number: int
    phase_title: str
    title: str
    description: str | None = None
    priority: str
    estimated_hours: float | None = None
    is_completed: bool
    completed_at: datetime | None = None


class RoadmapRead(BaseModel):
    """Serialized learning roadmap with skill gaps, phases, and child tasks."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    student_id: uuid.UUID
    target_career_path: str
    skill_gaps_json: list[dict[str, Any]] | dict[str, Any] | None = None
    phases_json: list[dict[str, Any]] | dict[str, Any] | None = None
    is_active: bool
    tasks: list[RoadmapTaskRead]
    created_at: datetime
    updated_at: datetime


class RoadmapResponse(BaseModel):
    """Single roadmap envelope."""

    success: bool = True
    roadmap: RoadmapRead


class RoadmapListResponse(BaseModel):
    """Student roadmaps collection envelope."""

    success: bool = True
    roadmaps: list[RoadmapRead]


class RoadmapTaskResponse(BaseModel):
    """Single updated task envelope."""

    success: bool = True
    task: RoadmapTaskRead
