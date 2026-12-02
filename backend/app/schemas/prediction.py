"""Pydantic v2 schemas for XGBoost placement predictions and SHAP explanations."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class PlacementPredictRequest(BaseModel):
    """Options for running placement readiness prediction."""

    include_shap: bool = True


class PredictionExplanationRead(BaseModel):
    """SHAP values and ranked drivers linked to a prediction."""

    model_config = ConfigDict(from_attributes=True)

    method: str
    base_value: float | None = None
    shap_values_json: dict[str, float] | None = None
    top_factors_json: list[Any] | dict[str, Any] | None = None


class PredictionRead(BaseModel):
    """Persisted ML prediction record with optional explanation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    student_id: uuid.UUID
    model_version: str
    placement_probability: float | None = None
    readiness_tier: str | None = None
    predicted_next_cgpa: float | None = None
    feature_vector_json: dict[str, Any] | list[Any] | None = None
    explanation: PredictionExplanationRead | None = None
    created_at: datetime


class PlacementPredictResponse(BaseModel):
    """Placement prediction output including probability, tier, importances, and SHAP."""

    success: bool = True
    prediction_id: uuid.UUID
    model_version: str
    placement_probability: float
    readiness_tier: str
    feature_importance: dict[str, float]
    top_factors: list[str]
    shap_values: dict[str, float] | None = None
    base_value: float | None = None
    top_drivers: list[dict[str, Any]] | None = None
    created_at: datetime


class PredictionHistoryResponse(BaseModel):
    """Paginated student prediction history."""

    success: bool = True
    total: int
    items: list[PredictionRead]
