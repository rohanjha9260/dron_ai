"""RandomForest academic marks / CGPA predictor and semester trajectory regression."""

import logging
import math
from typing import Any

import joblib
import numpy as np
from sklearn.ensemble import RandomForestRegressor

from ml_engine.artifacts.integrity import verify_file_integrity

logger = logging.getLogger(__name__)


class AcademicMarksPredictor:
    """Predict expected next-semester marks/CGPA using ``marks_predictor.pkl``."""

    model_version: str = "rf-marks-v1"
    default_feature_names: tuple[str, ...] = (
        "Attendance_Percentage",
        "Study_Hours_Per_Week",
        "Projects_Completed",
    )

    def __init__(self) -> None:
        self.model: RandomForestRegressor | None = None
        self.feature_names: list[str] = list(self.default_feature_names)
        self.is_loaded: bool = False

    def load(
        self,
        model_path: str,
        *,
        allowed_dir: str | None = None,
        expected_hash: str | None = None,
    ) -> None:
        """Load RandomForest academic predictor after fail-closed SHA-256 verification."""
        resolved_path = verify_file_integrity(
            model_path, allowed_dir=allowed_dir, expected_hash=expected_hash
        )
        loaded_obj = joblib.load(resolved_path)
        supported = set(self.default_feature_names)
        if isinstance(loaded_obj, dict):
            model = loaded_obj.get("model")
            feats = loaded_obj.get("feature_names")
            if not isinstance(model, RandomForestRegressor):
                raise TypeError(
                    f"Payload does not contain a valid RandomForestRegressor: {type(model)}"
                )
            if feats is not None:
                if not isinstance(feats, list) or not all(
                    isinstance(f, str) and f in supported for f in feats
                ) or len(feats) != len(self.default_feature_names):
                    raise ValueError(f"Unsupported academic model feature schema: {feats}")
                parsed_feats = list(feats)
            else:
                parsed_feats = list(self.default_feature_names)
            self.model = model
            self.feature_names = parsed_feats
        elif isinstance(loaded_obj, RandomForestRegressor):
            self.model = loaded_obj
            self.feature_names = list(self.default_feature_names)
        else:
            raise TypeError(
                f"Loaded artifact is not a valid RandomForestRegressor payload: {type(loaded_obj)}"
            )

        if hasattr(self.model, "set_params"):
            try:
                self.model.set_params(n_jobs=1)
            except Exception:
                pass
        self.is_loaded = True
        logger.info("Loaded RandomForest academic marks model from: %s", resolved_path)

    def predict(
        self,
        *,
        attendance_pct: float,
        study_hours_per_week: float = 15.0,
        projects_completed: int = 2,
    ) -> dict[str, Any]:
        """Run RandomForest marks prediction and normalize to 10-point CGPA & percentage."""
        if self.model is None:
            raise RuntimeError("Academic marks model is not loaded")

        att_raw = float(attendance_pct)
        hours_raw = float(study_hours_per_week)
        att = float(min(100.0, max(0.0, att_raw if math.isfinite(att_raw) else 0.0)))
        hours = float(min(168.0, max(0.0, hours_raw if math.isfinite(hours_raw) else 0.0)))
        projects = float(max(0, projects_completed))

        feature_values = {
            "Attendance_Percentage": att,
            "Study_Hours_Per_Week": hours,
            "Projects_Completed": projects,
        }
        row = [feature_values[name] for name in self.feature_names]

        # Fitted without column names -> pass pure float64 2D numpy array
        feat_arr = np.array([row], dtype=np.float64)
        raw_score = float(self.model.predict(feat_arr)[0])

        # Preserve Kaggle 4.0-scale CGPA alignment (* 2.5 -> 10.0 scale)
        if raw_score <= 4.5:
            cgpa_10 = round(min(10.0, max(0.0, raw_score * 2.5)), 2)
        elif raw_score <= 10.0:
            cgpa_10 = round(min(10.0, max(0.0, raw_score)), 2)
        else:
            cgpa_10 = round(min(10.0, max(0.0, raw_score / 10.0)), 2)

        marks_pct = round(min(100.0, max(0.0, cgpa_10 * 10.0)), 2)
        return {
            "predicted_marks_pct": marks_pct,
            "predicted_next_cgpa": cgpa_10,
            "raw_model_output": round(raw_score, 4),
            "model_version": self.model_version,
            "feature_names": list(self.feature_names),
        }


def forecast_cgpa_trajectory(
    semesters: list[int], cgpas: list[float]
) -> dict[str, Any]:
    """Fit least-squares linear trend over semester CGPAs and project next semester."""
    if not semesters or not cgpas or len(semesters) != len(cgpas):
        return {"trend_slope": 0.0, "trajectory_next_cgpa": None, "next_semester": 1}

    max_sem = max(semesters)
    if max_sem >= 12:
        slope = (
            float(np.polyfit(np.asarray(semesters, dtype=np.float64), np.asarray(cgpas, dtype=np.float64), 1)[0])
            if len(semesters) >= 2
            else 0.0
        )
        return {
            "trend_slope": round(slope, 4),
            "trajectory_next_cgpa": None,
            "next_semester": None,
        }

    next_sem = max_sem + 1
    if len(semesters) == 1:
        val = round(min(10.0, max(0.0, float(cgpas[0]))), 2)
        return {"trend_slope": 0.0, "trajectory_next_cgpa": val, "next_semester": next_sem}

    x_arr = np.asarray(semesters, dtype=np.float64)
    y_arr = np.asarray(cgpas, dtype=np.float64)
    slope, intercept = np.polyfit(x_arr, y_arr, 1)
    projected = float(slope * next_sem + intercept)
    return {
        "trend_slope": round(float(slope), 4),
        "trajectory_next_cgpa": round(min(10.0, max(0.0, projected)), 2),
        "next_semester": next_sem,
    }
