"""Pydantic v2 schemas for semester academic CRUD and RandomForest marks/CGPA prediction."""

from typing import Any

from pydantic import BaseModel, Field

from app.schemas.user import AcademicRecordInput, AcademicRecordRead


class AcademicListResponse(BaseModel):
    """Chronological list of semester academic records."""

    success: bool = True
    records: list[AcademicRecordRead]


class AcademicBatchUpsertRequest(BaseModel):
    """Upsert one or more semester academic records cleanly."""

    records: list[AcademicRecordInput] = Field(min_length=1, max_length=12)


class AcademicPredictRequest(BaseModel):
    """Inputs for RandomForest academic performance & trajectory forecast."""

    attendance_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    study_hours_per_week: float = Field(default=15.0, ge=0.0, le=168.0)
    projects_completed: int | None = Field(default=None, ge=0)


class AcademicTrajectoryPoint(BaseModel):
    """Single historical or projected CGPA semester point."""

    semester: int
    cgpa: float
    is_projected: bool = False


class AcademicPredictResponse(BaseModel):
    """Academic marks prediction + semester trajectory response."""

    success: bool = True
    predicted_marks_pct: float
    predicted_next_cgpa: float
    trend_slope: float
    trajectory_next_cgpa: float | None
    model_version: str
    inputs_used: dict[str, Any]
    trajectory: list[AcademicTrajectoryPoint]
