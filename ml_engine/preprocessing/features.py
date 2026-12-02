"""
Data Preprocessing & Feature Engineering

Handles:
    - Data cleaning (NaN handling, outlier clipping, deduplication)
    - Feature engineering (canonical 13-D student feature vectors)
    - Normalization and scaling (StandardScaler fit, transform, serialization, integrity checks)
"""

import logging
import math
import os
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler

from ml_engine.artifacts.integrity import (
    compute_sha256,
    verify_file_integrity,
    write_sha256_sidecar,
)

logger = logging.getLogger(__name__)

# Ordered feature names matching the XGBoost and Cosine Recommender training schema
FEATURE_NAMES = [
    "cgpa",
    "attendance_pct",
    "active_backlogs",
    "dsa_score",
    "python_prof",
    "cpp_prof",
    "aiml_knowledge",
    "total_commits",
    "problems_solved",
    "contest_rating",
    "project_count",
    "communication_score",
    "internship_exp",
]

SKILL_FEATURE_NAMES = FEATURE_NAMES[3:]

# Value bounds for clamping/clipping features
FEATURE_BOUNDS = {
    "cgpa": (0.0, 10.0),
    "attendance_pct": (0.0, 100.0),
    "Attendance_Percentage": (0.0, 100.0),
    "active_backlogs": (0, None),
    "dsa_score": (0.0, 100.0),
    "python_prof": (0.0, 100.0),
    "cpp_prof": (0.0, 100.0),
    "aiml_knowledge": (0.0, 100.0),
    "total_commits": (0, None),
    "problems_solved": (0, None),
    "contest_rating": (0.0, None),
    "project_count": (0, None),
    "Projects_Completed": (0, None),
    "communication_score": (0.0, 100.0),
    "Communication_Skills": (0.0, 10.0),
    "internship_exp": (0, None),
    "Internships": (0, None),
}

_compute_sha256 = compute_sha256


def clean_data(df: pd.DataFrame) -> pd.DataFrame:
    """Clean raw student DataFrame by deduplicating, imputing NaNs, and clipping bounds."""
    if df is None:
        return pd.DataFrame()
    if df.empty:
        return df.copy()

    cleaned_df = df.copy()

    if "Student_ID" in cleaned_df.columns:
        cleaned_df = cleaned_df.drop_duplicates(subset=["Student_ID"])
    else:
        cleaned_df = cleaned_df.drop_duplicates()

    for col in cleaned_df.columns:
        if pd.api.types.is_numeric_dtype(cleaned_df[col]):
            cleaned_df[col] = cleaned_df[col].replace([np.inf, -np.inf], 0.0)
            median_val = cleaned_df[col].median()
            if pd.isna(median_val):
                median_val = 0.0
            cleaned_df[col] = cleaned_df[col].fillna(median_val)
        else:
            mode_series = cleaned_df[col].mode(dropna=True)
            mode_val = mode_series.iloc[0] if not mode_series.empty else "Unknown"
            cleaned_df[col] = cleaned_df[col].fillna(mode_val)

    for col, (min_val, max_val) in FEATURE_BOUNDS.items():
        if col in cleaned_df.columns and pd.api.types.is_numeric_dtype(cleaned_df[col]):
            cleaned_df[col] = cleaned_df[col].clip(lower=min_val, upper=max_val)

    return cleaned_df


def build_feature_vector(
    academic_data: dict[str, Any] | None = None,
    skill_data: dict[str, Any] | None = None,
) -> np.ndarray:
    """Construct canonical 13-D float64 vector in FEATURE_NAMES order."""
    merged: dict[str, Any] = {}
    if skill_data:
        merged.update(skill_data)
    if academic_data:
        merged.update(academic_data)

    vector: list[float] = []
    for feature_name in FEATURE_NAMES:
        val = merged.get(feature_name, 0.0)
        try:
            val_float = float(val) if val is not None else 0.0
        except (ValueError, TypeError):
            val_float = 0.0

        if not math.isfinite(val_float):
            val_float = 0.0

        if feature_name in FEATURE_BOUNDS:
            min_val, max_val = FEATURE_BOUNDS[feature_name]
            if min_val is not None and val_float < min_val:
                val_float = float(min_val)
            if max_val is not None and val_float > max_val:
                val_float = float(max_val)

        vector.append(val_float)

    return np.array(vector, dtype=np.float64)


def normalize_features(
    features: np.ndarray, scaler: StandardScaler | None = None
) -> tuple[np.ndarray, StandardScaler]:
    """Normalize feature vectors using a pre-fitted or newly fitted StandardScaler."""
    features_arr = np.asarray(features, dtype=np.float64)
    is_1d = features_arr.ndim == 1
    features_2d = np.atleast_2d(features_arr)

    if scaler is None:
        scaler = StandardScaler()
        scaled_2d = scaler.fit_transform(features_2d)
    else:
        scaled_2d = scaler.transform(features_2d)

    scaled_features = scaled_2d.ravel() if is_1d else scaled_2d
    return scaled_features, scaler


def save_scaler(scaler: StandardScaler, save_path: str) -> str:
    """Serialize a fitted StandardScaler to disk with SHA-256 integrity sidecar."""
    abs_path = os.path.abspath(save_path)
    os.makedirs(os.path.dirname(abs_path), exist_ok=True)
    joblib.dump(scaler, abs_path)
    sha256_hash = write_sha256_sidecar(abs_path)
    logger.info("Saved StandardScaler to: %s (SHA-256: %s)", abs_path, sha256_hash)
    return abs_path


def load_scaler(
    scaler_path: str,
    allowed_dir: str | None = None,
    expected_hash: str | None = None,
) -> StandardScaler:
    """Deserialize an integrity-checked StandardScaler from disk (fail-closed)."""
    try:
        resolved_path = verify_file_integrity(
            scaler_path,
            allowed_dir=allowed_dir,
            expected_hash=expected_hash,
            require_sidecar=True,
        )
    except FileNotFoundError as exc:
        if isinstance(exc, ValueError):
            raise FileNotFoundError(str(exc)) from exc
        raise FileNotFoundError(f"Scaler file not found at: {scaler_path}") from exc

    scaler = joblib.load(resolved_path)
    if not isinstance(scaler, StandardScaler):
        raise TypeError(f"Loaded artifact is not a valid StandardScaler instance: {type(scaler)}")

    logger.info("Loaded StandardScaler from: %s", scaler_path)
    return scaler


def _get_column_series(
    df: pd.DataFrame,
    primary_col: str,
    alt_col: str | None = None,
    default_val: float = 0.0,
) -> pd.Series:
    """Return column series indexed by ``df.index`` with alternate/default fallback."""
    if primary_col in df.columns:
        return df[primary_col]
    if alt_col and alt_col in df.columns:
        return df[alt_col]
    return pd.Series(default_val, index=df.index, dtype=np.float64)


def prepare_dataset_features(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """Map raw student career dataset columns into standardized 13-D features and target."""
    cleaned = clean_data(df)

    if cleaned.empty:
        return pd.DataFrame(columns=FEATURE_NAMES, dtype=np.float64), pd.Series(dtype=int)

    mapped_df = pd.DataFrame(index=cleaned.index)

    # CGPA: Apply 4.0 -> 10.0 conversion only for raw 4-point Kaggle "CGPA" column
    if "CGPA" in cleaned.columns:
        cgpa_numeric = pd.to_numeric(cleaned["CGPA"], errors="coerce").fillna(0.0)
        mapped_df["cgpa"] = (cgpa_numeric * 2.5).clip(0.0, 10.0)
    else:
        raw_cgpa = _get_column_series(cleaned, "cgpa", default_val=0.0)
        mapped_df["cgpa"] = pd.to_numeric(raw_cgpa, errors="coerce").fillna(0.0).clip(0.0, 10.0)

    raw_att = _get_column_series(cleaned, "Attendance_Percentage", "attendance_pct", default_val=75.0)
    mapped_df["attendance_pct"] = (
        pd.to_numeric(raw_att, errors="coerce").fillna(75.0).clip(0.0, 100.0)
    )

    raw_backlogs = _get_column_series(cleaned, "active_backlogs", default_val=0.0)
    mapped_df["active_backlogs"] = (
        pd.to_numeric(raw_backlogs, errors="coerce").fillna(0.0).clip(lower=0.0)
    )

    prog_skill = _get_column_series(cleaned, "Programming_Skill", "python_prof", default_val=5.0)
    prob_solve = _get_column_series(cleaned, "Problem_Solving", "dsa_score", default_val=5.0)
    prog_num = pd.to_numeric(prog_skill, errors="coerce").fillna(5.0)
    prob_num = pd.to_numeric(prob_solve, errors="coerce").fillna(5.0)

    if "Programming_Skill" in cleaned.columns:
        mapped_df["python_prof"] = (prog_num * 10.0).clip(0.0, 100.0)
        mapped_df["cpp_prof"] = (prog_num * 8.0).clip(0.0, 100.0)
    else:
        mapped_df["python_prof"] = prog_num.clip(0.0, 100.0)
        cpp_raw = _get_column_series(cleaned, "cpp_prof", default_val=0.0)
        mapped_df["cpp_prof"] = pd.to_numeric(cpp_raw, errors="coerce").fillna(0.0).clip(0.0, 100.0)

    if "Problem_Solving" in cleaned.columns:
        mapped_df["dsa_score"] = (prob_num * 10.0).clip(0.0, 100.0)
        mapped_df["problems_solved"] = (prob_num * 35.0).clip(lower=0.0)
    else:
        mapped_df["dsa_score"] = prob_num.clip(0.0, 100.0)
        solved_raw = _get_column_series(cleaned, "problems_solved", default_val=0.0)
        mapped_df["problems_solved"] = (
            pd.to_numeric(solved_raw, errors="coerce").fillna(0.0).clip(lower=0.0)
        )

    if "Major" in cleaned.columns:
        mapped_df["aiml_knowledge"] = cleaned["Major"].apply(
            lambda m: 85.0 if ("Artificial Intelligence" in str(m) or "Data" in str(m)) else 45.0
        )
    elif "aiml_knowledge" in cleaned.columns:
        mapped_df["aiml_knowledge"] = (
            pd.to_numeric(cleaned["aiml_knowledge"], errors="coerce")
            .fillna(50.0)
            .clip(0.0, 100.0)
        )
    else:
        mapped_df["aiml_knowledge"] = pd.Series(50.0, index=cleaned.index, dtype=np.float64)

    if "GitHub_Profile" in cleaned.columns:
        mapped_df["total_commits"] = cleaned["GitHub_Profile"].apply(
            lambda g: 80.0 if str(g).strip().lower() == "yes" else 15.0
        )
    elif "total_commits" in cleaned.columns:
        mapped_df["total_commits"] = (
            pd.to_numeric(cleaned["total_commits"], errors="coerce").fillna(30.0).clip(lower=0.0)
        )
    else:
        mapped_df["total_commits"] = pd.Series(30.0, index=cleaned.index, dtype=np.float64)

    if "Hackathons" in cleaned.columns:
        hackathons = pd.to_numeric(cleaned["Hackathons"], errors="coerce").fillna(0.0)
        mapped_df["contest_rating"] = (hackathons * 150.0 + 1000.0).clip(lower=0.0)
    elif "contest_rating" in cleaned.columns:
        mapped_df["contest_rating"] = (
            pd.to_numeric(cleaned["contest_rating"], errors="coerce").fillna(1200.0).clip(lower=0.0)
        )
    else:
        mapped_df["contest_rating"] = pd.Series(1200.0, index=cleaned.index, dtype=np.float64)

    raw_proj = _get_column_series(cleaned, "Projects_Completed", "project_count", default_val=2.0)
    mapped_df["project_count"] = pd.to_numeric(raw_proj, errors="coerce").fillna(2.0).clip(lower=0.0)

    if "Communication_Skills" in cleaned.columns:
        comm_skill = pd.to_numeric(cleaned["Communication_Skills"], errors="coerce").fillna(5.0)
        mapped_df["communication_score"] = (comm_skill * 10.0).clip(0.0, 100.0)
    elif "communication_score" in cleaned.columns:
        mapped_df["communication_score"] = (
            pd.to_numeric(cleaned["communication_score"], errors="coerce")
            .fillna(50.0)
            .clip(0.0, 100.0)
        )
    else:
        mapped_df["communication_score"] = pd.Series(50.0, index=cleaned.index, dtype=np.float64)

    raw_intern = _get_column_series(cleaned, "Internships", "internship_exp", default_val=0.0)
    mapped_df["internship_exp"] = (
        pd.to_numeric(raw_intern, errors="coerce").fillna(0.0).clip(lower=0.0)
    )

    for col in FEATURE_NAMES:
        if col in FEATURE_BOUNDS:
            min_val, max_val = FEATURE_BOUNDS[col]
            mapped_df[col] = mapped_df[col].clip(lower=min_val, upper=max_val)

    x_out = mapped_df[FEATURE_NAMES].astype(np.float64)

    if "Placement_Status" in cleaned.columns:
        y_out = (
            cleaned["Placement_Status"].astype(str).str.strip().str.lower() == "placed"
        ).astype(int)
    else:
        y_out = pd.Series(0, index=cleaned.index, dtype=int)

    return x_out, y_out
