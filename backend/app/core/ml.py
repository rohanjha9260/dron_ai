"""FastAPI-to-ML-Engine integration bridge, path bootstrap, and singleton helpers."""

import logging
import os
import sys
from typing import Any, cast

from app.core.config import ROOT_DIR, get_settings

logger = logging.getLogger(__name__)


def ensure_ml_engine_on_path() -> None:
    """Ensure the repository root containing ``ml_engine`` is importable without shadowing app/."""
    root_str = str(ROOT_DIR)
    if root_str not in sys.path:
        sys.path.append(root_str)


def _configure_ml_env() -> None:
    """Propagate Settings ML paths once so individual getters respect backend configuration."""
    settings = get_settings()
    os.environ.setdefault("ML_MODEL_DIR", settings.ML_MODEL_DIR)
    os.environ.setdefault("CAREER_VECTORS_PATH", settings.CAREER_VECTORS_PATH)


class _SettingsConfigProxy:
    """Adapter exposing Settings paths via ``.config`` for ml_engine.inference.loader."""

    def __init__(self, model_dir: str, career_vectors_path: str) -> None:
        self.config = {
            "ML_MODEL_DIR": model_dir,
            "CAREER_VECTORS_PATH": career_vectors_path,
        }


def initialize_ml_models() -> None:
    """Preload XGBoost placement, RandomForest marks, and Cosine career singletons."""
    ensure_ml_engine_on_path()
    _configure_ml_env()
    from ml_engine.inference.loader import load_models

    settings = get_settings()
    load_models(
        _SettingsConfigProxy(
            model_dir=settings.ML_MODEL_DIR,
            career_vectors_path=settings.CAREER_VECTORS_PATH,
        )
    )


def get_placement_predictor() -> Any:
    """Return cached PlacementPredictor singleton without retrying unrelated models."""
    ensure_ml_engine_on_path()
    _configure_ml_env()
    from ml_engine.inference.loader import get_placement_model

    return get_placement_model()


def get_academic_predictor() -> Any:
    """Return cached AcademicMarksPredictor singleton without retrying unrelated models."""
    ensure_ml_engine_on_path()
    _configure_ml_env()
    from ml_engine.inference.loader import get_academic_predictor as _get_academic

    return _get_academic()


def get_career_recommender_instance() -> Any:
    """Return cached CareerRecommender singleton without retrying unrelated models."""
    ensure_ml_engine_on_path()
    _configure_ml_env()
    from ml_engine.inference.loader import get_career_recommender

    return get_career_recommender()


def get_ml_manifest() -> dict[str, dict[str, Any]]:
    """Inspect serialized model artifacts and SHA-256 status."""
    ensure_ml_engine_on_path()
    from ml_engine.versioning.registry import get_model_manifest

    return cast(dict[str, dict[str, Any]], get_model_manifest(get_settings().ML_MODEL_DIR))


def skill_assessment_to_10d(skills: Any) -> list[float]:
    """Convert SkillAssessment ORM fields into the canonical 10-D ML skill vector."""
    return [
        float(skills.dsa_score),
        float(skills.python_prof),
        float(skills.cpp_prof),
        float(skills.aiml_knowledge),
        float(skills.total_commits),
        float(skills.problems_solved),
        float(skills.contest_rating),
        float(skills.project_count),
        float(skills.communication_score),
        float(skills.internship_exp),
    ]
