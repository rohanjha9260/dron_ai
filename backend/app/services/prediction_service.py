"""Placement readiness prediction and SHAP explainability service."""

import uuid
from typing import Any

from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.core.logging import request_id_ctx
from app.core.ml import ensure_ml_engine_on_path, get_placement_predictor
from app.models.prediction import Prediction
from app.repositories.academic_repository import AcademicRepository
from app.repositories.auth_repository import AuthRepository
from app.repositories.metrics_repository import MetricsRepository
from app.repositories.prediction_repository import PredictionRepository
from app.repositories.user_repository import UserRepository


def get_readiness_tier(probability: float) -> str:
    """Map placement probability [0.0, 1.0] to canonical readiness tier label."""
    if probability >= 0.80:
        return "Highly Prepared"
    if probability >= 0.60:
        return "Prepared"
    if probability >= 0.40:
        return "Needs Improvement"
    return "High Risk / Action Required"


class PredictionService:
    """Service executing XGBoost placement inference and SHAP persistence."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.users = UserRepository(db)
        self.academics = AcademicRepository(db)
        self.metrics = MetricsRepository(db)
        self.predictions = PredictionRepository(db)
        self.auth = AuthRepository(db)

    async def predict_placement(
        self,
        student_id: uuid.UUID,
        *,
        include_shap: bool = True,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> dict[str, Any]:
        """Run XGBoost inference with optional SHAP explanations and persist Prediction row."""
        user = await self.users.get_by_id(student_id)
        if user is None:
            raise AppError(status_code=status.HTTP_404_NOT_FOUND, message="Student not found")

        latest_academic = await self.academics.get_latest(student_id)
        skills = await self.metrics.get_skill_assessment(student_id)

        missing: list[str] = []
        if latest_academic is None:
            missing.append("academic records")
        if skills is None:
            missing.append("skill assessment")
        if missing:
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                message=f"Incomplete profile — cannot predict. Missing: {', '.join(missing)}.",
            )
        assert latest_academic is not None and skills is not None

        model = get_placement_predictor()
        if model is None:
            raise AppError(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                message="ML model not available. Please contact an administrator.",
            )

        ensure_ml_engine_on_path()
        from ml_engine.preprocessing import FEATURE_NAMES, build_feature_vector

        academic_data = {
            "cgpa": latest_academic.cgpa,
            "attendance_pct": latest_academic.attendance_pct,
            "active_backlogs": latest_academic.active_backlogs,
        }
        skill_data = {
            "dsa_score": skills.dsa_score,
            "python_prof": skills.python_prof,
            "cpp_prof": skills.cpp_prof,
            "aiml_knowledge": skills.aiml_knowledge,
            "total_commits": skills.total_commits,
            "problems_solved": skills.problems_solved,
            "contest_rating": skills.contest_rating,
            "project_count": skills.project_count,
            "communication_score": skills.communication_score,
            "internship_exp": skills.internship_exp,
        }
        features = build_feature_vector(academic_data=academic_data, skill_data=skill_data)
        inference_result = model.predict(features, include_shap=include_shap)

        probability = float(inference_result["placement_probability"])
        tier = get_readiness_tier(probability)
        feature_importance = dict(inference_result.get("feature_importance", {}))
        top_factors = list(inference_result.get("top_factors", []))
        shap_values = inference_result.get("shap_values")
        base_value = inference_result.get("base_value")
        top_drivers = inference_result.get("top_drivers")

        saved = await self.predictions.create_prediction(
            student_id=student_id,
            model_version=getattr(model, "model_version", "xgboost-v1"),
            placement_probability=probability,
            readiness_tier=tier,
            feature_vector_json={
                name: float(val) for name, val in zip(FEATURE_NAMES, features, strict=True)
            },
            method="shap" if shap_values is not None else "feature_importance",
            base_value=float(base_value) if base_value is not None else None,
            shap_values_json=shap_values if shap_values is not None else feature_importance,
            top_factors_json=top_drivers if top_drivers is not None else top_factors,
        )

        await self.auth.record_audit(
            action="prediction.placement",
            actor_user_id=student_id,
            college_id=user.college_id,
            resource_type="prediction",
            resource_id=str(saved.id),
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id_ctx.get(),
            metadata={"probability": probability, "tier": tier},
        )
        await self.db.commit()

        return {
            "prediction_id": saved.id,
            "model_version": saved.model_version,
            "placement_probability": probability,
            "readiness_tier": tier,
            "feature_importance": feature_importance,
            "top_factors": top_factors,
            "shap_values": shap_values,
            "base_value": base_value,
            "top_drivers": top_drivers,
            "created_at": saved.created_at,
        }

    async def list_predictions(
        self, student_id: uuid.UUID, *, limit: int = 20, offset: int = 0
    ) -> tuple[list[Prediction], int]:
        """List historical placement predictions for ``student_id``."""
        return await self.predictions.list_by_student(student_id, limit=limit, offset=offset)

    async def get_prediction(self, student_id: uuid.UUID, prediction_id: uuid.UUID) -> Prediction:
        """Fetch a single prediction owned by ``student_id`` or raise 404."""
        pred = await self.predictions.get_by_id_for_student(prediction_id, student_id)
        if pred is None:
            raise AppError(status_code=status.HTTP_404_NOT_FOUND, message="Prediction not found")
        return pred
