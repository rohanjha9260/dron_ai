"""Backward-compatible shim exporting Cosine Similarity CareerRecommender."""

from ml_engine.preprocessing import SKILL_FEATURE_NAMES
from ml_engine.recommenders.career import CAREER_VECTORS_PATH, CareerRecommender

__all__ = ["CAREER_VECTORS_PATH", "CareerRecommender", "SKILL_FEATURE_NAMES"]
