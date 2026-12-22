"""Dron-AI Machine Learning Engine package."""

from ml_engine.inference.academic import AcademicMarksPredictor, forecast_cgpa_trajectory
from ml_engine.inference.loader import (
    get_academic_predictor,
    get_career_recommender,
    get_placement_model,
    load_models,
    reset_models,
)
from ml_engine.inference.placement import ChecksumNotFoundError, PlacementPredictor
from ml_engine.preprocessing import FEATURE_NAMES, SKILL_FEATURE_NAMES, build_feature_vector
from ml_engine.recommenders import CareerRecommender, analyze_gaps, generate_plan

__all__ = [
    "AcademicMarksPredictor",
    "CareerRecommender",
    "ChecksumNotFoundError",
    "FEATURE_NAMES",
    "PlacementPredictor",
    "SKILL_FEATURE_NAMES",
    "analyze_gaps",
    "build_feature_vector",
    "forecast_cgpa_trajectory",
    "generate_plan",
    "get_academic_predictor",
    "get_career_recommender",
    "get_placement_model",
    "load_models",
    "reset_models",
]
