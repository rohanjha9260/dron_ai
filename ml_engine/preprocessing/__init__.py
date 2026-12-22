"""Preprocessing and feature engineering package (preserving legacy imports)."""

from ml_engine.preprocessing.features import (
    FEATURE_BOUNDS,
    FEATURE_NAMES,
    SKILL_FEATURE_NAMES,
    _compute_sha256,
    _get_column_series,
    build_feature_vector,
    clean_data,
    load_scaler,
    normalize_features,
    prepare_dataset_features,
    save_scaler,
)

__all__ = [
    "FEATURE_BOUNDS",
    "FEATURE_NAMES",
    "SKILL_FEATURE_NAMES",
    "_compute_sha256",
    "_get_column_series",
    "build_feature_vector",
    "clean_data",
    "load_scaler",
    "normalize_features",
    "prepare_dataset_features",
    "save_scaler",
]
