"""
Admin Blueprint

Protected administrative REST API endpoints for the Dron-AI Admin Dashboard.
Every endpoint (except /auth/login) enforces @admin_required authorization.
"""

import logging
import requests
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity

from app.extensions import db
from app.models.user import User
from app.services import admin_service, auth_service, metrics_service
from app.utils.auth_decorators import admin_required

logger = logging.getLogger(__name__)

admin_bp = Blueprint("admin", __name__)


def _current_admin():
    admin_id = int(get_jwt_identity())
    return db.session.get(User, admin_id)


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
    user = _current_admin()
    if not user:
        return jsonify({"error": "Admin user not found"}), 404
    return jsonify(user.to_dict()), 200


@admin_bp.route("/auth/password", methods=["PUT"])
@admin_required
def update_admin_password():
    """Allow the authenticated admin to change their password."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be valid JSON"}), 400

    current_pw = data.get("current_password")
    new_pw = data.get("new_password")
    if not current_pw or not new_pw:
        return jsonify({"error": "current_password and new_password are required"}), 400
    if len(new_pw) < 8:
        return jsonify({"error": "New password must be at least 8 characters"}), 400

    user = _current_admin()
    if not user or not auth_service.verify_password(current_pw, user.password_hash):
        return jsonify({"error": "Current password is incorrect"}), 401

    user.password_hash = auth_service.hash_password(new_pw)
    db.session.commit()
    admin_service.log_admin_action(user.student_id, user.email, "UPDATE_PASSWORD", target_type="admin", target_id=user.student_id)
    return jsonify({"message": "Password updated successfully"}), 200


# ── Dashboard Overview & Analytics ────────────────────────────────────────────

@admin_bp.route("/overview", methods=["GET"])
@admin_required
def get_overview():
    """Return high-level KPIs, recent registrations, intervention alerts, and overview charts."""
    return jsonify(admin_service.get_overview_metrics()), 200


@admin_bp.route("/analytics", methods=["GET"])
@admin_required
def get_analytics():
    """Return cohort-wide CGPA, branch, skills, and readiness analytics."""
    filters = {
        "branch": request.args.get("branch", ""),
        "cohort_year": request.args.get("cohort_year", ""),
    }
    return jsonify(admin_service.get_analytics_data(filters)), 200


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
    return jsonify(admin_service.list_students(filters)), 200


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

    admin = _current_admin()
    if admin:
        admin_service.log_admin_action(
            admin.student_id,
            admin.email,
            "CREATE_STUDENT",
            target_type="student",
            target_id=detail["user"]["student_id"],
            details=detail["user"]["email"],
        )
    return jsonify({"message": "Student created successfully", "student": detail}), 201


@admin_bp.route("/students/<int:student_id>", methods=["GET"])
@admin_required
def get_student(student_id: int):
    """Fetch complete student profile, academics, skills, links, notes, and predictions."""
    detail = admin_service.get_student_detail(student_id)
    if not detail:
        return jsonify({"error": "Student not found"}), 404
    return jsonify(detail), 200


@admin_bp.route("/students/<int:student_id>", methods=["PUT"])
@admin_required
def update_student(student_id: int):
    """Update student account metadata (name, email, branch, cohort, active status, placement status)."""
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

    admin = _current_admin()
    if admin:
        admin_service.log_admin_action(
            admin.student_id,
            admin.email,
            "UPDATE_STUDENT",
            target_type="student",
            target_id=student_id,
            details=detail["user"].get("placement_status"),
        )
    return jsonify({"message": "Student updated successfully", "student": detail}), 200


@admin_bp.route("/students/<int:student_id>", methods=["DELETE"])
@admin_required
def delete_student(student_id: int):
    """Delete a student account and all linked records."""
    admin = _current_admin()
    try:
        admin_service.delete_student(student_id, admin.student_id)
    except ValueError as exc:
        msg = str(exc)
        if msg == "Student not found":
            return jsonify({"error": msg}), 404
        return jsonify({"error": msg}), 400

    admin_service.log_admin_action(
        admin.student_id,
        admin.email,
        "DELETE_STUDENT",
        target_type="student",
        target_id=student_id,
    )
    return jsonify({"message": "Student deleted successfully"}), 200


# ── Bulk Operations & Placement Shortlister ──────────────────────────────────

@admin_bp.route("/students/bulk-import", methods=["POST"])
@admin_required
def bulk_import_students():
    """Bulk import students from JSON array."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("students"), list):
        return jsonify({"error": "Request body must contain a 'students' list"}), 400

    result = admin_service.bulk_import_students(data["students"])
    admin = _current_admin()
    if admin:
        admin_service.log_admin_action(
            admin.student_id,
            admin.email,
            "BULK_IMPORT_STUDENTS",
            target_type="student",
            details=f"created={result['created_count']}, skipped={result['skipped_count']}",
        )
    return jsonify(result), 200


@admin_bp.route("/predictions/bulk-run", methods=["POST"])
@admin_required
def bulk_run_predictions():
    """Run ML assessments for multiple or all active students."""
    data = request.get_json(silent=True) or {}
    student_ids = data.get("student_ids")
    if student_ids is not None and not isinstance(student_ids, list):
        return jsonify({"error": "student_ids must be a list"}), 400

    result = admin_service.bulk_run_assessments(student_ids)
    admin = _current_admin()
    if admin:
        admin_service.log_admin_action(
            admin.student_id,
            admin.email,
            "BULK_RUN_ASSESSMENTS",
            target_type="prediction",
            details=f"processed={result['processed_count']}, failed={result['failed_count']}",
        )
    return jsonify(result), 200


@admin_bp.route("/shortlist", methods=["POST"])
@admin_required
def shortlist_students():
    """Filter eligible students for a company placement drive."""
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400
    try:
        result = admin_service.shortlist_students(data)
    except (TypeError, ValueError) as exc:
        return jsonify({"error": f"Invalid criteria: {exc}"}), 400
    return jsonify(result), 200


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

    admin = _current_admin()
    if admin:
        admin_service.log_admin_action(
            admin.student_id,
            admin.email,
            "UPDATE_ACADEMICS",
            target_type="student",
            target_id=student_id,
            details=f"semester={data.get('semester', 'batch')}",
        )
    return jsonify({"message": "Academic records saved successfully", "student": detail}), 200


@admin_bp.route("/students/<int:student_id>/academics/<int:record_id>", methods=["DELETE"])
@admin_required
def delete_student_academic_record(student_id: int, record_id: int):
    """Delete a specific semester academic record."""
    try:
        detail = admin_service.delete_academic_record(student_id, record_id)
    except ValueError as exc:
        return jsonify({"error": "Resource not found"}), 404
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

    admin = _current_admin()
    if admin:
        admin_service.log_admin_action(
            admin.student_id,
            admin.email,
            "UPDATE_SKILLS",
            target_type="student",
            target_id=student_id,
        )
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
    except RuntimeError as exc:
        logger.error("ML engine unavailable: %s", exc)
        return jsonify({"error": "ML models are not available"}), 503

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
        return jsonify({"error": "Resource not found"}), 404
    return jsonify({"message": "Prediction record deleted"}), 200


# ── Mentor Notes ──────────────────────────────────────────────────────────────

@admin_bp.route("/students/<int:student_id>/notes", methods=["GET"])
@admin_required
def get_student_notes(student_id: int):
    return jsonify({"notes": admin_service.list_mentor_notes(student_id)}), 200


@admin_bp.route("/students/<int:student_id>/notes", methods=["POST"])
@admin_required
def add_student_note(student_id: int):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400
    admin = _current_admin()
    try:
        note = admin_service.add_mentor_note(student_id, admin, data)
    except ValueError as exc:
        msg = str(exc)
        return jsonify({"error": msg}), (404 if msg == "Student not found" else 400)

    admin_service.log_admin_action(
        admin.student_id,
        admin.email,
        "ADD_MENTOR_NOTE",
        target_type="student",
        target_id=student_id,
        details=note.get("category"),
    )
    return jsonify({"message": "Mentor note added", "note": note}), 201


@admin_bp.route("/notes/<int:note_id>", methods=["DELETE"])
@admin_required
def remove_mentor_note(note_id: int):
    try:
        admin_service.delete_mentor_note(note_id)
    except ValueError as exc:
        return jsonify({"error": "Resource not found"}), 404
    return jsonify({"message": "Mentor note deleted"}), 200


# ── Audit Logs & Announcements ────────────────────────────────────────────────

@admin_bp.route("/audit-logs", methods=["GET"])
@admin_required
def get_audit_logs():
    limit = request.args.get("limit", 50, type=int)
    return jsonify({"logs": admin_service.list_audit_logs(limit=limit)}), 200


@admin_bp.route("/announcements", methods=["GET"])
@admin_required
def get_announcements():
    return jsonify({"announcements": admin_service.list_announcements()}), 200


@admin_bp.route("/announcements", methods=["POST"])
@admin_required
def post_announcement():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400
    admin = _current_admin()
    try:
        ann = admin_service.create_announcement(admin.student_id, data)
    except ValueError as exc:
        return jsonify({"error": "Invalid request payload"}), 400

    admin_service.log_admin_action(
        admin.student_id,
        admin.email,
        "PUBLISH_ANNOUNCEMENT",
        target_type="announcement",
        target_id=ann["announcement_id"],
        details=ann["title"],
    )
    return jsonify({"message": "Announcement published", "announcement": ann}), 201


@admin_bp.route("/announcements/<int:announcement_id>", methods=["DELETE"])
@admin_required
def remove_announcement(announcement_id: int):
    try:
        admin_service.delete_announcement(announcement_id)
    except ValueError as exc:
        return jsonify({"error": "Resource not found"}), 404
    return jsonify({"message": "Announcement deleted"}), 200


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
        return jsonify({"error": "Invalid request payload"}), 400

    admin = _current_admin()
    if admin:
        admin_service.log_admin_action(admin.student_id, admin.email, "UPDATE_SETTINGS", target_type="settings")
    return jsonify({"message": "Platform settings saved", **updated}), 200


@admin_bp.route("/admins", methods=["POST"])
@admin_required
def create_admin():
    """Create a new administrator account."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400

    if data.get("password") and len(data["password"]) < 8:
        return jsonify({"error": "Password must be at least 8 characters"}), 400

    try:
        admin_user = auth_service.create_admin_user(data)
    except ValueError as exc:
        msg = str(exc)
        if msg == "email_taken":
            return jsonify({"error": "Email already registered"}), 409
        return jsonify({"error": "full_name, email, and password are required"}), 400

    admin = _current_admin()
    if admin:
        admin_service.log_admin_action(
            admin.student_id,
            admin.email,
            "CREATE_ADMIN",
            target_type="admin",
            target_id=admin_user["student_id"],
            details=admin_user["email"],
        )
    return jsonify({"message": "Administrator created successfully", "admin": admin_user}), 201
