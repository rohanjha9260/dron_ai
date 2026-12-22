"""Pydantic v2 schemas for Cosine Similarity career paths and recommendations."""

import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class CareerPathRead(BaseModel):
    """Canonical career path catalog entry."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slug: str
    title: str
    description: str | None = None
    ideal_vector_json: dict[str, Any] | list[float]
    is_active: bool


class CareerPathListResponse(BaseModel):
    """Available career benchmark catalog response."""

    success: bool = True
    paths: list[CareerPathRead]


class CareerRecommendRequest(BaseModel):
    """Career matching parameters."""

    top_k: int = Field(default=5, ge=1, le=20)


class CareerMatchItem(BaseModel):
    """Ranked career recommendation with cosine match percentage."""

    career: str
    match_pct: float
    description: str
    rank: int
    career_path_id: uuid.UUID | None = None


class CareerRecommendResponse(BaseModel):
    """Career recommendations envelope."""

    success: bool = True
    recommendations: list[CareerMatchItem]
