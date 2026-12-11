"""
Predictions Blueprint

Endpoints:
    POST /api/predictions/placement  — Calculate placement probability & readiness tier
"""

import logging
from flask import Blueprint, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity

from app.services import prediction_service

logger = logging.getLogger(__name__)

predictions_bp = Blueprint("predictions", __name__)


@predictions_bp.route("/placement", methods=["POST"])
@jwt_required()
def predict_placement():
    """
    Run XGBoost inference to predict placement readiness.

    Uses the student's latest academic record and skill vector to generate
    a placement probability score (0.0–1.0) and a human-readable readiness
    tier. The result is also persisted to the ml_predictions audit table.

    No request body is required — all data is fetched from the student's
    existing profile using the JWT identity.

    Returns:
        200: {
            "prediction_id":         int,
            "placement_probability": float,   // 0.0 – 1.0
            "readiness_tier":        str,     // "Highly Prepared" | "Prepared" |
                                              // "Needs Improvement" |
                                              // "High Risk / Action Required"
            "feature_importance":    dict,    // feature name → relative weight
            "top_factors":           list     // top 3 contributing feature names
        }
        400: { "error": "Incomplete profile — cannot predict. Missing: ..." }
        503: { "error": "ML model not available. Please contact an administrator." }
        500: { "error": "Internal server error" }
    """
    try:
        student_id = int(get_jwt_identity())
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid token identity"}), 422

    try:
        result = prediction_service.predict_placement(student_id=student_id)

    except ValueError as exc:
        err_msg = str(exc)
        if "Student not found" in err_msg:
            return jsonify({"error": "Student not found"}), 404
        # Incomplete profile — missing academic records or skill vector
        return jsonify({"error": err_msg}), 400

    except RuntimeError as exc:
        # XGBoost singleton not loaded (model file missing / not trained yet)
        logger.error("ML model unavailable for student %s: %s", student_id, exc)
        return jsonify(
            {"error": "ML model not available. Please contact an administrator."}
        ), 503

    except Exception:
        logger.exception(
            "Unexpected error during placement prediction for student %s", student_id
        )
        return jsonify({"error": "Internal server error"}), 500

    return jsonify(result), 200


@predictions_bp.route("/history", methods=["GET"])
@jwt_required()
def get_my_prediction_history():
    """Return prediction history strictly for the authenticated student."""
    from app.models import MLPrediction

    try:
        student_id = int(get_jwt_identity())
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid token identity"}), 422

    rows = (
        MLPrediction.query
        .filter_by(student_id=student_id)
        .order_by(MLPrediction.created_at.desc(), MLPrediction.prediction_id.desc())
        .limit(50)
        .all()
    )
    return jsonify({"predictions": [r.to_dict() for r in rows]}), 200


@predictions_bp.route("/cgpa-forecast", methods=["GET"])
@jwt_required()
def forecast_cgpa():
    """
    Forecast next-semester CGPA (0-10 scale) using the Random Forest regressor
    (marks_predictor.pkl trained on Attendance_Percentage, Study_Hours_Per_Week,
    Projects_Completed) and return explicit provenance & missing-input checks.
    """
    import os
    import joblib
    import numpy as np
    from flask import current_app
    from app.services import profile_service
    from ml_engine.feature_mapper import map_profile_to_ml_inputs

    try:
        student_id = int(get_jwt_identity())
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid token identity"}), 422

    try:
        merged = profile_service.get_intelligence_profile(student_id)
    except ValueError:
        return jsonify({"error": "Student profile not found"}), 404

    mapped = map_profile_to_ml_inputs(merged)
    rf_in = mapped["rf_cgpa_inputs"]
    if rf_in["Attendance_Percentage"] is None:
        return jsonify({"error": "Incomplete academic profile: attendance_pct is required"}), 400

    model_dir = current_app.config.get("ML_MODEL_DIR", os.path.join("ml_engine", "saved_models"))
    rf_path = os.path.join(model_dir, "marks_predictor.pkl")
    if not os.path.exists(rf_path):
        return jsonify({"error": "CGPA forecast model artifact not available"}), 503

    study_hours = rf_in["Study_Hours_Per_Week"]
    study_hours_imputed = study_hours is None
    if study_hours_imputed:
        study_hours = 14.0  # neutral training median fallback when optional learning habits skipped

    artifact = joblib.load(rf_path)
    rf_model = artifact["model"] if isinstance(artifact, dict) else artifact
    X_rf = np.array([[
        float(rf_in["Attendance_Percentage"]),
        float(study_hours),
        float(rf_in["Projects_Completed"]),
    ]], dtype=np.float64)

    raw_4_scale = float(rf_model.predict(X_rf)[0])
    forecast_10_scale = round(min(10.0, max(0.0, raw_4_scale * 2.5)), 2)

    return jsonify({
        "forecast_cgpa_10": forecast_10_scale,
        "raw_4_scale": round(raw_4_scale, 3),
        "horizon": "Next Semester",
        "study_hours_used": study_hours,
        "study_hours_is_fallback": study_hours_imputed,
        "provenance": mapped["provenance"],
    }), 200
