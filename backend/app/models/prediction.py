"""ML prediction audit log and structured SHAP explanation models."""

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import Float, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin, JSONBType, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.career import CareerMatch
    from app.models.user import User


class Prediction(Base, UUIDPrimaryKeyMixin, CreatedAtMixin):
    """Placement readiness prediction output and captured feature snapshot."""

    __tablename__ = "predictions"

    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    legacy_prediction_id: Mapped[int | None] = mapped_column(Integer, unique=True, nullable=True)
    model_version: Mapped[str] = mapped_column(String(64), default="xgboost-v1", nullable=False)
    placement_probability: Mapped[float | None] = mapped_column(Float, nullable=True)
    readiness_tier: Mapped[str | None] = mapped_column(String(64), nullable=True)
    predicted_next_cgpa: Mapped[float | None] = mapped_column(Float, nullable=True)
    feature_vector_json: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(
        JSONBType, nullable=True
    )

    student: Mapped["User"] = relationship("User", back_populates="predictions")
    explanation: Mapped["PredictionExplanation | None"] = relationship(
        "PredictionExplanation",
        back_populates="prediction",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    career_matches: Mapped[list["CareerMatch"]] = relationship(
        "CareerMatch",
        back_populates="prediction",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class PredictionExplanation(Base, UUIDPrimaryKeyMixin, CreatedAtMixin):
    """Structured SHAP / feature importance attribution linked to a prediction."""

    __tablename__ = "prediction_explanations"

    prediction_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("predictions.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    method: Mapped[str] = mapped_column(String(32), default="shap", nullable=False)
    base_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    shap_values_json: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)
    top_factors_json: Mapped[list[Any] | dict[str, Any] | None] = mapped_column(
        JSONBType, nullable=True
    )

    prediction: Mapped["Prediction"] = relationship("Prediction", back_populates="explanation")
