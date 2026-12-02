"""Model inference singletons and predictors (XGBoost placement, RandomForest academics)."""

from ml_engine.inference.academic import AcademicMarksPredictor, forecast_cgpa_trajectory
from ml_engine.inference.loader import (
    get_academic_predictor,
    get_career_recommender,
    get_placement_model,
    load_models,
    reset_models,
)
from ml_engine.inference.placement import ChecksumNotFoundError, PlacementPredictor

__all__ = [
    "AcademicMarksPredictor",
    "ChecksumNotFoundError",
    "PlacementPredictor",
    "forecast_cgpa_trajectory",
    "get_academic_predictor",
    "get_career_recommender",
    "get_placement_model",
    "load_models",
    "reset_models",
]
