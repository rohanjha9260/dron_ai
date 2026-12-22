"""Thread-safe double-checked singleton model loader for FastAPI and legacy callers."""

import logging
import os
import sys
import threading
from pathlib import Path
from typing import Any

from ml_engine.inference.academic import AcademicMarksPredictor
from ml_engine.inference.placement import PlacementPredictor
from ml_engine.recommenders.career import CareerRecommender

logger = logging.getLogger(__name__)

_placement_model: PlacementPredictor | None = None
_career_recommender: CareerRecommender | None = None
_academic_predictor: AcademicMarksPredictor | None = None
_configured_model_dir: str | None = None
_configured_career_vectors_path: str | None = None
_lock = threading.Lock()


def _default_model_dir() -> str:
    env_dir = os.environ.get("ML_MODEL_DIR")
    if env_dir:
        return env_dir
    return str(Path(__file__).resolve().parents[1] / "saved_models")


def _resolve_config_paths(app: Any = None) -> tuple[str, str | None]:
    """Resolve model paths honoring any test patches on ``ml_engine.model_loader``."""
    shim = sys.modules.get("ml_engine.model_loader")
    shim_fn = getattr(shim, "_get_config_paths", None) if shim is not None else None
    if shim_fn is not None and shim_fn is not _get_config_paths:
        return tuple(shim_fn(app))  # type: ignore[return-value]
    return _get_config_paths(app)


def _get_config_paths(app: Any = None) -> tuple[str, str | None]:
    """Resolve model directory and career vectors path from env or app configuration."""
    default_model_dir = _configured_model_dir or _default_model_dir()
    env_career_vectors = (
        _configured_career_vectors_path
        if _configured_career_vectors_path is not None
        else os.environ.get("CAREER_VECTORS_PATH")
    )

    if app is not None and hasattr(app, "config"):
        if isinstance(app.config, dict):
            model_dir = app.config.get("ML_MODEL_DIR") or default_model_dir
            career_vectors_path = app.config.get("CAREER_VECTORS_PATH", env_career_vectors)
        else:
            getter = getattr(app.config, "get", lambda _k, d=None: d)
            model_dir = getter("ML_MODEL_DIR", default_model_dir) or default_model_dir
            career_vectors_path = getter("CAREER_VECTORS_PATH", env_career_vectors)
        return str(model_dir), str(career_vectors_path) if career_vectors_path else None

    return default_model_dir, env_career_vectors


def _load_placement_model_locked(model_dir: str | None = None) -> None:
    """Load placement model while holding ``_lock`` without replacing live singleton."""
    global _placement_model
    if _placement_model is not None:
        return

    resolved_dir = model_dir or _resolve_config_paths()[0]
    xgb_path = os.path.join(resolved_dir, "xgboost_placement.pkl")
    if not os.path.exists(xgb_path):
        _placement_model = None
        logger.warning(
            "XGBoost model not found at: %s -- predictions will fail until model is trained",
            xgb_path,
        )
        return

    predictor = PlacementPredictor()
    try:
        predictor.load(xgb_path, allowed_dir=resolved_dir)
        _placement_model = predictor
        logger.info("Loaded XGBoost model from: %s", xgb_path)
    except FileNotFoundError as exc:
        _placement_model = None
        if isinstance(exc, ValueError):
            raise
        logger.warning("XGBoost model file not found at: %s", xgb_path)
    except ValueError:
        _placement_model = None
        raise
    except Exception as exc:
        _placement_model = None
        logger.error("Failed to load XGBoost model from %s: %s", xgb_path, exc)


def _load_academic_model_locked(model_dir: str | None = None) -> None:
    """Load RandomForest academic predictor while holding ``_lock``."""
    global _academic_predictor
    if _academic_predictor is not None:
        return

    resolved_dir = model_dir or _resolve_config_paths()[0]
    marks_path = os.path.join(resolved_dir, "marks_predictor.pkl")
    if not os.path.exists(marks_path):
        _academic_predictor = None
        logger.warning("Academic marks model not found at: %s", marks_path)
        return

    predictor = AcademicMarksPredictor()
    try:
        predictor.load(marks_path, allowed_dir=resolved_dir)
        _academic_predictor = predictor
        logger.info("Loaded AcademicMarksPredictor from: %s", marks_path)
    except FileNotFoundError as exc:
        _academic_predictor = None
        if isinstance(exc, ValueError):
            raise
        logger.warning("Academic marks file not found at: %s", marks_path)
    except ValueError:
        _academic_predictor = None
        raise
    except Exception as exc:
        _academic_predictor = None
        logger.error("Failed to load AcademicMarksPredictor from %s: %s", marks_path, exc)


def _load_career_recommender_locked(career_vectors_path: str | None = None) -> None:
    """Load career recommender while holding ``_lock`` without replacing live singleton."""
    global _career_recommender
    if _career_recommender is not None:
        return

    vectors_path = (
        career_vectors_path if career_vectors_path is not None else _resolve_config_paths()[1]
    )
    recommender = CareerRecommender(path=vectors_path)
    try:
        if not recommender.career_names:
            recommender.load_career_vectors(vectors_path)
        _career_recommender = recommender
        logger.info("Loaded career vectors for Cosine Similarity recommender")
    except Exception as exc:
        _career_recommender = None
        logger.error("Failed to load career vectors: %s", exc)


def load_models(app: Any = None) -> None:
    """Initialize all ML singletons once at application startup."""
    global _configured_model_dir, _configured_career_vectors_path
    model_dir, career_vectors_path = _resolve_config_paths(app)
    with _lock:
        if app is not None:
            _configured_model_dir = model_dir
            _configured_career_vectors_path = career_vectors_path
        if _placement_model is None:
            _load_placement_model_locked(model_dir)
        if _academic_predictor is None:
            _load_academic_model_locked(model_dir)
        if _career_recommender is None:
            _load_career_recommender_locked(career_vectors_path)


def get_placement_model() -> PlacementPredictor | None:
    """Return cached PlacementPredictor singleton via double-checked locking."""
    if _placement_model is None:
        with _lock:
            if _placement_model is None:
                _load_placement_model_locked()
    return _placement_model


def get_academic_predictor() -> AcademicMarksPredictor | None:
    """Return cached AcademicMarksPredictor singleton via double-checked locking."""
    if _academic_predictor is None:
        with _lock:
            if _academic_predictor is None:
                _load_academic_model_locked()
    return _academic_predictor


def get_career_recommender() -> CareerRecommender | None:
    """Return cached CareerRecommender singleton via double-checked locking."""
    if _career_recommender is None:
        with _lock:
            if _career_recommender is None:
                _load_career_recommender_locked()
    return _career_recommender


def reset_models() -> None:
    """Clear all singleton model caches (used in isolated tests)."""
    global _placement_model, _career_recommender, _academic_predictor
    global _configured_model_dir, _configured_career_vectors_path
    with _lock:
        _placement_model = None
        _career_recommender = None
        _academic_predictor = None
        _configured_model_dir = None
        _configured_career_vectors_path = None
