"""Repository for persisted ML predictions and SHAP explanations."""

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.prediction import Prediction, PredictionExplanation


class PredictionRepository:
    """Async repository managing Prediction and PredictionExplanation records."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create_prediction(
        self,
        *,
        student_id: uuid.UUID,
        model_version: str,
        placement_probability: float | None = None,
        readiness_tier: str | None = None,
        predicted_next_cgpa: float | None = None,
        feature_vector_json: dict[str, Any] | list[Any] | None = None,
        method: str = "shap",
        base_value: float | None = None,
        shap_values_json: dict[str, Any] | None = None,
        top_factors_json: list[Any] | dict[str, Any] | None = None,
    ) -> Prediction:
        """Persist a placement/academic prediction alongside optional SHAP attributions."""
        prediction = Prediction(
            student_id=student_id,
            model_version=model_version,
            placement_probability=placement_probability,
            readiness_tier=readiness_tier,
            predicted_next_cgpa=predicted_next_cgpa,
            feature_vector_json=feature_vector_json,
        )
        self.db.add(prediction)
        await self.db.flush()

        if shap_values_json is not None or top_factors_json is not None:
            explanation = PredictionExplanation(
                prediction_id=prediction.id,
                method=method,
                base_value=base_value,
                shap_values_json=shap_values_json,
                top_factors_json=top_factors_json,
            )
            self.db.add(explanation)
            await self.db.flush()

        loaded = await self.get_by_id_for_student(prediction.id, student_id)
        assert loaded is not None
        return loaded

    async def get_by_id_for_student(
        self, prediction_id: uuid.UUID, student_id: uuid.UUID
    ) -> Prediction | None:
        """Fetch a single prediction owned by ``student_id`` with its explanation."""
        stmt = (
            select(Prediction)
            .where(Prediction.id == prediction_id, Prediction.student_id == student_id)
            .options(selectinload(Prediction.explanation))
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def list_by_student(
        self, student_id: uuid.UUID, *, limit: int = 20, offset: int = 0
    ) -> tuple[list[Prediction], int]:
        """List predictions for ``student_id`` newest-first with total count."""
        count_stmt = select(func.count(Prediction.id)).where(
            Prediction.student_id == student_id
        )
        total = int((await self.db.execute(count_stmt)).scalar_one() or 0)

        stmt = (
            select(Prediction)
            .where(Prediction.student_id == student_id)
            .options(selectinload(Prediction.explanation))
            .order_by(Prediction.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        rows = list((await self.db.execute(stmt)).scalars().all())
        return rows, total
