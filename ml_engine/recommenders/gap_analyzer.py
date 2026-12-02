"""Skill-Gap Analyzer computing positive deltas between target career and student skill vectors."""

from typing import Any

import numpy as np

from ml_engine.preprocessing import FEATURE_NAMES, SKILL_FEATURE_NAMES


def _format_vector(vec: np.ndarray | list[Any] | Any) -> np.ndarray:
    """Format and sanitize input vector to a 1D float64 numpy array."""
    if isinstance(vec, list):
        arr = np.array(vec, dtype=np.float64)
    elif isinstance(vec, np.ndarray):
        arr = vec.astype(np.float64)
    else:
        arr = np.asarray(vec, dtype=np.float64)

    if arr.ndim == 2:
        if arr.shape[0] == 1 or arr.shape[1] == 1:
            arr = arr.flatten()
        else:
            raise ValueError(f"Expected 1D vector or single-row 2D array, got shape {arr.shape}")
    elif arr.ndim != 1:
        raise ValueError(f"Expected 1D vector, got ndim={arr.ndim}")

    return np.nan_to_num(arr, nan=0.0, posinf=0.0, neginf=0.0)


def analyze_gaps(
    student_vector: np.ndarray | list[Any],
    career_vector: np.ndarray | list[Any],
) -> list[dict[str, Any]]:
    """Calculate positive skill deficiencies sorted descending by severity."""
    s_vec = _format_vector(student_vector)
    c_vec = _format_vector(career_vector)

    if s_vec.shape[0] == 13 and c_vec.shape[0] == 10:
        s_vec = s_vec[3:]
        feature_labels = list(SKILL_FEATURE_NAMES)
    elif s_vec.shape[0] == 10 and c_vec.shape[0] == 13:
        c_vec = c_vec[3:]
        feature_labels = list(SKILL_FEATURE_NAMES)
    elif s_vec.shape[0] == 10 and c_vec.shape[0] == 10:
        feature_labels = list(SKILL_FEATURE_NAMES)
    elif s_vec.shape[0] == 13 and c_vec.shape[0] == 13:
        feature_labels = list(FEATURE_NAMES)
    else:
        raise ValueError(
            f"Incompatible vector dimensions: student_vector ({s_vec.shape[0]}) vs "
            f"career_vector ({c_vec.shape[0]}). Expected either 10 or 13 dimensions."
        )

    gaps: list[dict[str, Any]] = []
    for skill_name, current_val, req_val in zip(feature_labels, s_vec, c_vec):
        is_lower_better = skill_name == "active_backlogs"
        delta = (current_val - req_val) if is_lower_better else (req_val - current_val)
        if delta > 0:
            if is_lower_better:
                denom = max(1.0, float(req_val) if req_val > 0 else float(current_val))
                gap_pct = round(min(100.0, (delta / denom) * 100.0), 1)
            else:
                gap_pct = round((delta / req_val) * 100.0, 1) if req_val > 0 else 0.0
            gaps.append(
                {
                    "skill": skill_name,
                    "current": round(float(current_val), 1),
                    "required": round(float(req_val), 1),
                    "gap": round(float(delta), 1),
                    "gap_pct": gap_pct,
                }
            )

    gaps.sort(key=lambda item: float(item["gap"]), reverse=True)
    return gaps
