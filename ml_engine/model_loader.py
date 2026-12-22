"""Backward-compatible shim forwarding singleton model accessors to ml_engine.inference.loader."""

from typing import Any

import ml_engine.inference.loader as _loader
from ml_engine.inference.loader import (
    _get_config_paths,
    _load_academic_model_locked,
    _load_career_recommender_locked,
    _load_placement_model_locked,
    _lock,
    get_academic_predictor,
    get_career_recommender,
    get_placement_model,
    load_models,
    reset_models,
)


def __getattr__(name: str) -> Any:
    """Delegate dynamic singleton attributes (`_placement_model`, etc.) to loader module."""
    return getattr(_loader, name)


__all__ = [
    "_get_config_paths",
    "_load_academic_model_locked",
    "_load_career_recommender_locked",
    "_load_placement_model_locked",
    "_lock",
    "get_academic_predictor",
    "get_career_recommender",
    "get_placement_model",
    "load_models",
    "reset_models",
]
