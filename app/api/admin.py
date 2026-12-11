"""
Admin Blueprint

Protected administrative REST API endpoints for the Dron-AI Admin Dashboard.
Every endpoint (except /auth/login) enforces @admin_required authorization.
"""

import hmac
import logging
import os
import requests
from dotenv import dotenv_values
from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import get_jwt_identity

from app.extensions import db
from app.models.user import User
from app.services import admin_service, auth_service, metrics_service
from app.utils.auth_decorators import admin_required

logger = logging.getLogger(__name__)

admin_bp = Blueprint("admin", __name__)


# ── Admin Authentication ──────────────────────────────────────────────────────

@admin_bp.route("/auth/login", methods=["POST"])
def admin_login():
    """Authenticate an administrator and issue a role-scoped JWT token."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be valid JSON"}), 400

    email = data.get("email")
    password = data.get("password")
    if not email or not password:
        return jsonify({"error": "email and password are required"}), 400

    if not current_app.config.get("TESTING"):
        env_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), ".env")
        if os.path.isfile(env_path):
            env_vars = dotenv_values(env_path)
            env_email = (env_vars.get("ADMIN_EMAIL") or "").strip().lower()
            env_password = env_vars.get("ADMIN_PASSWORD") or ""
        else:
            env_email = os.getenv("ADMIN_EMAIL", "").strip().lower()
            env_password = os.getenv("ADMIN_PASSWORD", "")

        if not env_email or not env_password:
            return jsonify({"error": "Access denied: admin credentials are not configured in .env"}), 403

        if email.strip().lower() != env_email or not hmac.compare_digest(password, env_password):
            return jsonify({"error": "Access denied: invalid admin credentials"}), 403

        admin_user = User.query.filter_by(email=env_email).first()
        if not admin_user:
            admin_user = User(
                full_name=os.getenv("ADMIN_NAME", "System Administrator").strip(),
                email=env_email,
                password_hash=auth_service.hash_password(env_password),
                role="admin",
                is_active=True,
                academic_branch="Administration",
            )
            db.session.add(admin_user)
            db.session.commit()
        elif admin_user.role == "admin" and not auth_service.verify_password(env_password, admin_user.password_hash):
            admin_user.password_hash = auth_service.hash_password(env_password)
            db.session.commit()

    try:
        result = auth_service.authenticate_student(email, password, require_admin=True)
    except PermissionError as exc:
        if str(exc) == "account_deactivated":
            return jsonify({"error": "Administrator account is deactivated"}), 403
        return jsonify({"error": "Admin privileges required"}), 403
    except ValueError:
        return jsonify({"error": "Invalid credentials"}), 401

    return jsonify(result), 200


@admin_bp.route("/auth/me", methods=["GET"])
@admin_required
def admin_me():
    """Return the currently authenticated admin user's safe profile."""
    admin_id = int(get_jwt_identity())
    user = db.session.get(User, admin_id)
    if not user:
        return jsonify({"error": "Admin user not found"}), 404
    return jsonify(user.to_dict()), 200


@admin_bp.route("/auth/password", methods=["PUT"])
@admin_required
def update_admin_password():
    """Allow the authenticated admin to change their password."""
    admin_id = int(get_jwt_identity())
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be valid JSON"}), 400

    current_pw = data.get("current_password")
    new_pw = data.get("new_password")
    if not current_pw or not new_pw:
        return jsonify({"error": "current_password and new_password are required"}), 400
    try:
        auth_service.validate_password_strength(new_pw)
    except ValueError:
        return jsonify({"error": f"New password must be at least {auth_service.MIN_PASSWORD_LENGTH} characters"}), 400

    user = db.session.get(User, admin_id)
    if not user or not auth_service.verify_password(current_pw, user.password_hash):
        return jsonify({"error": "Current password is incorrect"}), 401

    user.password_hash = auth_service.hash_password(new_pw)
    db.session.commit()
    return jsonify({"message": "Password updated successfully"}), 200


# ── Dashboard Overview & Analytics ────────────────────────────────────────────

@admin_bp.route("/overview", methods=["GET"])
@admin_required
def get_overview():
    """Return high-level KPIs, recent registrations, and overview chart datasets."""
    data = admin_service.get_overview_metrics()
    return jsonify(data), 200


@admin_bp.route("/analytics", methods=["GET"])
@admin_required
def get_analytics():
    """Return cohort-wide CGPA, branch, skills, and readiness analytics."""
    filters = {
        "branch": request.args.get("branch", ""),
        "cohort_year": request.args.get("cohort_year", ""),
    }
    data = admin_service.get_analytics_data(filters)
    return jsonify(data), 200


# ── Student User Management ───────────────────────────────────────────────────

@admin_bp.route("/students", methods=["GET"])
@admin_required
def list_students():
    """List registered students with search, filtering, sorting, and pagination."""
    filters = {
        "search": request.args.get("search", ""),
        "branch": request.args.get("branch", ""),
        "cohort_year": request.args.get("cohort_year", ""),
        "status": request.args.get("status", ""),
        "readiness_tier": request.args.get("readiness_tier", ""),
        "has_backlogs": request.args.get("has_backlogs", ""),
        "min_cgpa": request.args.get("min_cgpa", ""),
        "max_cgpa": request.args.get("max_cgpa", ""),
        "sort_by": request.args.get("sort_by", "created_at"),
        "sort_order": request.args.get("sort_order", "desc"),
        "page": request.args.get("page", 1),
        "per_page": request.args.get("per_page", 25),
    }
    result = admin_service.list_students(filters)
    return jsonify(result), 200


@admin_bp.route("/students", methods=["POST"])
@admin_required
def create_student():
    """Create a new student account from the Admin Dashboard."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400

    try:
        detail = admin_service.create_student(data)
    except ValueError as exc:
        msg = str(exc)
        if msg == "email_taken":
            return jsonify({"error": "Email already registered"}), 409
        if msg == "missing_fields":
            return jsonify({"error": "full_name, email, and password are required"}), 400
        return jsonify({"error": msg}), 400

    return jsonify({"message": "Student created successfully", "student": detail}), 201


@admin_bp.route("/students/<int:student_id>", methods=["GET"])
@admin_required
def get_student(student_id: int):
    """Fetch complete student profile, academics, skills, links, and predictions."""
    detail = admin_service.get_student_detail(student_id)
    if not detail:
        return jsonify({"error": "Student not found"}), 404
    return jsonify(detail), 200


@admin_bp.route("/students/<int:student_id>", methods=["PUT"])
@admin_required
def update_student(student_id: int):
    """Update student account metadata (name, email, branch, cohort, active status)."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400

    try:
        detail = admin_service.update_student_info(student_id, data)
    except ValueError as exc:
        msg = str(exc)
        if msg == "Student not found":
            return jsonify({"error": msg}), 404
        if "already in use" in msg:
            return jsonify({"error": msg}), 409
        return jsonify({"error": msg}), 400

    return jsonify({"message": "Student updated successfully", "student": detail}), 200


@admin_bp.route("/students/<int:student_id>", methods=["DELETE"])
@admin_required
def delete_student(student_id: int):
    """Delete a student account and all linked records."""
    admin_id = int(get_jwt_identity())
    try:
        admin_service.delete_student(student_id, admin_id)
    except ValueError as exc:
        msg = str(exc)
        if msg == "Student not found":
            return jsonify({"error": msg}), 404
        return jsonify({"error": msg}), 400

    return jsonify({"message": "Student deleted successfully"}), 200


# ── Academic Data, Skills, Certifications & Platform Progress ─────────────────

@admin_bp.route("/academics", methods=["GET"])
@admin_required
def list_academics():
    """List semester-wise academic records across students."""
    filters = {
        "search": request.args.get("search", ""),
        "student_id": request.args.get("student_id", ""),
        "semester": request.args.get("semester", ""),
        "branch": request.args.get("branch", ""),
        "has_backlogs": request.args.get("has_backlogs", ""),
    }
    return jsonify(admin_service.list_academics(filters)), 200


@admin_bp.route("/students/<int:student_id>/academics", methods=["PUT", "POST"])
@admin_required
def upsert_student_academics(student_id: int):
    """Save or update CGPA, semester-wise marks, backlogs, and academic history."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400

    try:
        detail = admin_service.upsert_student_academics(student_id, data)
    except ValueError as exc:
        msg = str(exc)
        if msg == "Student not found":
            return jsonify({"error": msg}), 404
        return jsonify({"error": msg}), 400

    return jsonify({"message": "Academic records saved successfully", "student": detail}), 200


@admin_bp.route("/students/<int:student_id>/academics/<int:record_id>", methods=["DELETE"])
@admin_required
def delete_student_academic_record(student_id: int, record_id: int):
    """Delete a specific semester academic record."""
    try:
        detail = admin_service.delete_academic_record(student_id, record_id)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 404
    return jsonify({"message": "Academic record deleted", "student": detail}), 200


@admin_bp.route("/students/<int:student_id>/skills", methods=["PUT"])
@admin_required
def update_student_skills(student_id: int):
    """Save technical skills, certifications, and GitHub/LeetCode progress."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400

    try:
        detail = admin_service.update_student_skills_and_platforms(student_id, data)
    except ValueError as exc:
        msg = str(exc)
        if msg == "Student not found":
            return jsonify({"error": msg}), 404
        return jsonify({"error": msg}), 400

    return jsonify({"message": "Skills & platform progress saved", "student": detail}), 200


@admin_bp.route("/students/<int:student_id>/sync-platforms", methods=["POST"])
@admin_required
def sync_student_platforms(student_id: int):
    """Fetch live GitHub and LeetCode metrics for a student."""
    data = request.get_json(silent=True) or {}
    github_handle = data.get("github_handle") or data.get("github_username")
    leetcode_username = data.get("leetcode_username")

    try:
        results = metrics_service.fetch_and_update_metrics(
            student_id=student_id,
            github_handle=github_handle,
            leetcode_username=leetcode_username,
        )
    except ValueError as exc:
        msg = str(exc)
        if msg == "Student not found":
            return jsonify({"error": msg}), 404
        return jsonify({"error": msg}), 400
    except (requests.RequestException, ConnectionError):
        return jsonify({"error": "Failed to fetch from external API"}), 502

    return jsonify({"message": "Platform metrics synced", "metrics": results}), 200


# ── Career Prediction Records ─────────────────────────────────────────────────

@admin_bp.route("/predictions", methods=["GET"])
@admin_required
def list_predictions():
    """List career prediction records across all students."""
    filters = {
        "search": request.args.get("search", ""),
        "student_id": request.args.get("student_id", ""),
        "readiness_tier": request.args.get("readiness_tier", ""),
        "target_career": request.args.get("target_career", ""),
        "page": request.args.get("page", 1),
        "per_page": request.args.get("per_page", 25),
    }
    return jsonify(admin_service.list_predictions(filters)), 200


@admin_bp.route("/students/<int:student_id>/predictions", methods=["GET"])
@admin_required
def get_student_predictions(student_id: int):
    """Get full career prediction history for a specific student."""
    detail = admin_service.get_student_detail(student_id)
    if not detail:
        return jsonify({"error": "Student not found"}), 404
    return jsonify({"predictions": detail["predictions"]}), 200


@admin_bp.route("/students/<int:student_id>/predictions/run", methods=["POST"])
@admin_required
def run_student_prediction(student_id: int):
    """Run ML placement + career + skill-gap + roadmap assessment for a student and save it."""
    data = request.get_json(silent=True) or {}
    target_career = data.get("target_career")

    try:
        prediction = admin_service.run_student_assessment(
            student_id=student_id,
            target_career=target_career,
        )
    except ValueError as exc:
        msg = str(exc)
        if msg == "Student not found":
            return jsonify({"error": msg}), 404
        return jsonify({"error": msg}), 400
    except (RuntimeError, FileNotFoundError) as exc:
        logger.error("ML engine unavailable: %s", exc)
        return jsonify({"error": "ML models are not available"}), 503
    except Exception as exc:
        logger.error("Prediction assessment failed: %s", exc)
        return jsonify({"error": "Failed to generate assessment"}), 500

    return jsonify({"message": "Assessment generated and saved", "prediction": prediction}), 201


@admin_bp.route("/students/<int:student_id>/predictions", methods=["POST"])
@admin_required
def save_manual_prediction(student_id: int):
    """Save a custom career prediction record for a student."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400

    try:
        prediction = admin_service.create_manual_prediction(student_id, data)
    except ValueError as exc:
        msg = str(exc)
        if msg == "Student not found":
            return jsonify({"error": msg}), 404
        return jsonify({"error": msg}), 400

    return jsonify({"message": "Prediction saved", "prediction": prediction}), 201


@admin_bp.route("/predictions/<int:prediction_id>", methods=["DELETE"])
@admin_required
def remove_prediction(prediction_id: int):
    """Delete a prediction record."""
    try:
        admin_service.delete_prediction(prediction_id)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 404
    return jsonify({"message": "Prediction record deleted"}), 200


# ── Settings & Admin Accounts ─────────────────────────────────────────────────

@admin_bp.route("/settings", methods=["GET"])
@admin_required
def get_settings():
    """Return platform settings and admin account list."""
    return jsonify(admin_service.get_admin_settings()), 200


@admin_bp.route("/settings", methods=["PUT"])
@admin_required
def update_settings():
    """Persist platform settings to the database."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400

    try:
        updated = admin_service.update_admin_settings(data)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify({"message": "Platform settings saved", **updated}), 200


@admin_bp.route("/admins", methods=["POST"])
@admin_required
def create_admin():
    """Create a new administrator account."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400

    try:
        admin_user = auth_service.create_admin_user(data)
    except ValueError as exc:
        msg = str(exc)
        if msg == "email_taken":
            return jsonify({"error": "Email already registered"}), 409
        if msg.startswith("password_too_short:"):
            return jsonify({"error": f"Password must be at least {auth_service.MIN_PASSWORD_LENGTH} characters"}), 400
        return jsonify({"error": "full_name, email, and password are required"}), 400

    return jsonify({"message": "Administrator created successfully", "admin": admin_user}), 201
