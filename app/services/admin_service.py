"""
Admin Service

Provides database-backed business logic for the Admin Dashboard:
    - Platform overview KPIs & summary metrics
    - Student user management (search, filter, CRUD, profile inspection)
    - Academic, technical skills, certifications, and GitHub/LeetCode management
    - Career prediction records, skill gaps, improvement suggestions, and history
    - Cohort & student analytics (CGPA trends, branch comparisons, skills distribution)
    - Platform settings and admin account management
"""

import json
import logging
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import selectinload

from app.extensions import db
from app.models import (
    AcademicHistory,
    MLPrediction,
    PlatformLink,
    PlatformSetting,
    SkillVector,
    User,
)
from app.services import auth_service, profile_service
from app.services.prediction_service import (
    _build_improvement_suggestions,
    get_readiness_tier,
)
from ml_engine import gap_analyzer, roadmap_generator
from ml_engine.model_loader import get_career_recommender, get_placement_model
from ml_engine.preprocessing import build_feature_vector

logger = logging.getLogger(__name__)


DEFAULT_PLATFORM_SETTINGS = {
    "institution_name": ("Dron-AI Career Intelligence Cell", "Display name of the institution or placement cell"),
    "academic_year": ("2025-2026", "Active academic & placement cycle"),
    "min_cgpa_eligibility": ("6.5", "Minimum CGPA threshold for Tier-1 placement eligibility"),
    "placement_readiness_threshold": ("70", "Target placement readiness percentage (%)"),
    "max_allowed_backlogs": ("0", "Maximum active backlogs allowed for placement drives"),
    "auto_sync_platforms": ("true", "Allow automatic GitHub & LeetCode telemetry sync"),
    "allow_guest_mode": ("true", "Enable guest exploration mode on the public portal"),
}


def ensure_default_settings() -> None:
    """Seed default platform settings into SQLite if missing."""
    changed = False
    for key, (default_val, desc) in DEFAULT_PLATFORM_SETTINGS.items():
        existing = db.session.get(PlatformSetting, key)
        if not existing:
            db.session.add(
                PlatformSetting(
                    setting_key=key,
                    setting_value=default_val,
                    description=desc,
                )
            )
            changed = True
    if changed:
        db.session.commit()


def _student_latest_snapshot(student: User) -> Dict[str, Any]:
    """Build a consolidated summary dict for a single student from DB relationships."""
    academics = sorted(
        student.academic_records or [],
        key=lambda r: (r.semester or 0),
    )
    latest_acad = academics[-1] if academics else None

    skills = student.skill_vector
    links = student.platform_link

    preds = sorted(
        student.predictions or [],
        key=lambda p: (
            p.created_at or datetime.min.replace(tzinfo=timezone.utc),
            p.prediction_id or 0,
        ),
        reverse=True,
    )

    latest_placement = next(
        (p for p in preds if p.placement_probability is not None),
        None,
    )
    latest_career = next(
        (p for p in preds if p.career_matches_json or p.target_career_path),
        None,
    )

    top_career = None
    top_career_match = None
    if latest_career:
        matches = latest_career.career_matches or []
        if matches and isinstance(matches, list):
            top_career = matches[0].get("career")
            top_career_match = matches[0].get("match_pct")
        if not top_career:
            top_career = latest_career.target_career_path

    prob = (
        round(float(latest_placement.placement_probability) * 100.0, 1)
        if latest_placement and latest_placement.placement_probability is not None
        else None
    )

    return {
        "student_id": student.student_id,
        "full_name": student.full_name,
        "email": student.email,
        "role": student.role or "student",
        "is_active": bool(student.is_active) if student.is_active is not None else True,
        "cohort_year": student.cohort_year,
        "academic_branch": student.academic_branch or "Unassigned",
        "created_at": student.created_at.isoformat() if student.created_at else None,
        "updated_at": student.updated_at.isoformat() if student.updated_at else None,
        "last_login_at": student.last_login_at.isoformat() if student.last_login_at else None,
        "latest_semester": latest_acad.semester if latest_acad else None,
        "latest_cgpa": round(float(latest_acad.cgpa), 2) if latest_acad and latest_acad.cgpa is not None else None,
        "latest_sgpa": round(float(latest_acad.sgpa), 2) if latest_acad and latest_acad.sgpa is not None else None,
        "latest_marks_pct": round(float(latest_acad.marks_pct), 1) if latest_acad and latest_acad.marks_pct is not None else None,
        "attendance_pct": round(float(latest_acad.attendance_pct), 1) if latest_acad and latest_acad.attendance_pct is not None else None,
        "active_backlogs": int(latest_acad.active_backlogs) if latest_acad and latest_acad.active_backlogs is not None else 0,
        "semesters_recorded": len(academics),
        "dsa_score": round(float(skills.dsa_score), 1) if skills and skills.dsa_score is not None else 0.0,
        "total_commits": int(skills.total_commits) if skills and skills.total_commits is not None else 0,
        "problems_solved": int(skills.problems_solved) if skills and skills.problems_solved is not None else 0,
        "contest_rating": round(float(skills.contest_rating), 1) if skills and skills.contest_rating is not None else 0.0,
        "certifications_count": (skills.certifications_count or len(skills.certifications)) if skills else 0,
        "technical_skills": skills.technical_skills if skills else [],
        "github_username": links.github_username if links else None,
        "leetcode_username": links.leetcode_username if links else None,
        "placement_probability": prob,
        "readiness_tier": latest_placement.readiness_tier if latest_placement else "Not Assessed",
        "top_career": top_career,
        "top_career_match": top_career_match,
        "assessments_count": len(preds),
        "last_assessment_at": preds[0].created_at.isoformat() if preds and preds[0].created_at else None,
    }


def get_overview_metrics() -> Dict[str, Any]:
    """Compute real-time Dashboard Overview KPIs, recent registrations, and chart data."""
    students = (
        User.query.options(
            selectinload(User.academic_records),
            selectinload(User.skill_vector),
            selectinload(User.platform_link),
            selectinload(User.predictions),
        )
        .filter_by(role="student")
        .order_by(User.created_at.desc(), User.student_id.desc())
        .all()
    )

    snapshots = [_student_latest_snapshot(s) for s in students]
    total_students = len(snapshots)
    active_users = sum(1 for s in snapshots if s["is_active"])

    cutoff_30d = datetime.now(timezone.utc) - timedelta(days=30)
    recently_active_30d = 0
    for student in students:
        last_seen = student.last_login_at or student.updated_at or student.created_at
        if last_seen:
            if last_seen.tzinfo is None:
                last_seen = last_seen.replace(tzinfo=timezone.utc)
            if last_seen >= cutoff_30d and student.is_active:
                recently_active_30d += 1

    total_assessments = (
        MLPrediction.query.join(User, MLPrediction.student_id == User.student_id)
        .filter(User.role == "student")
        .count()
    )

    cgpas = [s["latest_cgpa"] for s in snapshots if s["latest_cgpa"] is not None]
    average_cgpa = round(sum(cgpas) / len(cgpas), 2) if cgpas else 0.0

    probs = [s["placement_probability"] for s in snapshots if s["placement_probability"] is not None]
    average_readiness = round(sum(probs) / len(probs), 1) if probs else 0.0

    total_backlogs = sum(s["active_backlogs"] for s in snapshots)

    # CGPA distribution buckets
    cgpa_buckets = {
        "9.0 - 10.0": 0,
        "8.0 - 8.99": 0,
        "7.0 - 7.99": 0,
        "6.0 - 6.99": 0,
        "< 6.0": 0,
    }
    for val in cgpas:
        if val >= 9.0:
            cgpa_buckets["9.0 - 10.0"] += 1
        elif val >= 8.0:
            cgpa_buckets["8.0 - 8.99"] += 1
        elif val >= 7.0:
            cgpa_buckets["7.0 - 7.99"] += 1
        elif val >= 6.0:
            cgpa_buckets["6.0 - 6.99"] += 1
        else:
            cgpa_buckets["< 6.0"] += 1

    # Readiness tier distribution
    tier_counts = {
        "Highly Prepared": 0,
        "Prepared": 0,
        "Needs Improvement": 0,
        "High Risk / Action Required": 0,
        "Not Assessed": 0,
    }
    for s in snapshots:
        tier = s["readiness_tier"] or "Not Assessed"
        tier_counts[tier] = tier_counts.get(tier, 0) + 1

    # Branch breakdown
    branch_map = defaultdict(lambda: {"count": 0, "cgpas": [], "probs": []})
    for s in snapshots:
        b = s["academic_branch"] or "Unassigned"
        branch_map[b]["count"] += 1
        if s["latest_cgpa"] is not None:
            branch_map[b]["cgpas"].append(s["latest_cgpa"])
        if s["placement_probability"] is not None:
            branch_map[b]["probs"].append(s["placement_probability"])

    branch_breakdown = []
    for branch_name, stats in sorted(branch_map.items(), key=lambda item: item[1]["count"], reverse=True):
        branch_breakdown.append({
            "branch": branch_name,
            "count": stats["count"],
            "avg_cgpa": round(sum(stats["cgpas"]) / len(stats["cgpas"]), 2) if stats["cgpas"] else 0.0,
            "avg_readiness": round(sum(stats["probs"]) / len(stats["probs"]), 1) if stats["probs"] else 0.0,
        })

    # Registration trend by date
    reg_dates = Counter()
    for s in students:
        if s.created_at:
            reg_dates[s.created_at.strftime("%Y-%m-%d")] += 1
    registration_trend = [
        {"date": d, "count": reg_dates[d]}
        for d in sorted(reg_dates.keys())[-14:]
    ]

    # Recent predictions
    recent_pred_rows = (
        MLPrediction.query.join(User, MLPrediction.student_id == User.student_id)
        .filter(User.role == "student")
        .order_by(MLPrediction.created_at.desc(), MLPrediction.prediction_id.desc())
        .limit(8)
        .all()
    )
    recent_predictions = []
    for pred in recent_pred_rows:
        d = pred.to_dict()
        d["student_name"] = pred.student.full_name if pred.student else "Unknown"
        d["student_email"] = pred.student.email if pred.student else ""
        recent_predictions.append(d)

    return {
        "kpis": {
            "total_students": total_students,
            "active_users": active_users,
            "recently_active_30d": recently_active_30d,
            "total_assessments": total_assessments,
            "average_cgpa": average_cgpa,
            "average_readiness": average_readiness,
            "total_active_backlogs": total_backlogs,
        },
        "recent_registrations": snapshots[:8],
        "cgpa_distribution": cgpa_buckets,
        "readiness_distribution": tier_counts,
        "branch_breakdown": branch_breakdown,
        "registration_trend": registration_trend,
        "recent_predictions": recent_predictions,
    }


def list_students(filters: Dict[str, Any]) -> Dict[str, Any]:
    """List registered students with search, filtering, sorting, and pagination."""
    students = (
        User.query.options(
            selectinload(User.academic_records),
            selectinload(User.skill_vector),
            selectinload(User.platform_link),
            selectinload(User.predictions),
        )
        .filter_by(role="student")
        .all()
    )
    snapshots = [_student_latest_snapshot(s) for s in students]

    all_branches = sorted({s["academic_branch"] for s in snapshots if s["academic_branch"]})
    all_cohorts = sorted({s["cohort_year"] for s in snapshots if s["cohort_year"] is not None})

    search = (filters.get("search") or "").strip().lower()
    branch = (filters.get("branch") or "").strip()
    cohort_year = filters.get("cohort_year")
    status = (filters.get("status") or "").strip().lower()
    readiness_tier = (filters.get("readiness_tier") or "").strip()
    has_backlogs = (filters.get("has_backlogs") or "").strip().lower()
    min_cgpa = filters.get("min_cgpa")
    max_cgpa = filters.get("max_cgpa")

    filtered = []
    for item in snapshots:
        if search:
            haystack = f"{item['full_name']} {item['email']} {item['academic_branch']} {item['student_id']}".lower()
            if search not in haystack:
                continue
        if branch and item["academic_branch"] != branch:
            continue
        if cohort_year not in (None, ""):
            try:
                if item["cohort_year"] != int(cohort_year):
                    continue
            except (TypeError, ValueError):
                pass
        if status == "active" and not item["is_active"]:
            continue
        if status == "inactive" and item["is_active"]:
            continue
        if readiness_tier and item["readiness_tier"] != readiness_tier:
            continue
        if has_backlogs == "true" and item["active_backlogs"] <= 0:
            continue
        if has_backlogs == "false" and item["active_backlogs"] > 0:
            continue
        if min_cgpa not in (None, ""):
            try:
                if item["latest_cgpa"] is None or item["latest_cgpa"] < float(min_cgpa):
                    continue
            except (TypeError, ValueError):
                pass
        if max_cgpa not in (None, ""):
            try:
                if item["latest_cgpa"] is None or item["latest_cgpa"] > float(max_cgpa):
                    continue
            except (TypeError, ValueError):
                pass
        filtered.append(item)

    sort_by = filters.get("sort_by") or "created_at"
    allowed_sort_fields = {
        "student_id",
        "full_name",
        "email",
        "cohort_year",
        "academic_branch",
        "latest_cgpa",
        "placement_probability",
        "created_at",
    }
    if sort_by not in allowed_sort_fields:
        sort_by = "created_at"
    sort_order = (filters.get("sort_order") or "desc").lower()
    reverse = sort_order != "asc"

    def sort_key(row):
        val = row.get(sort_by)
        if val is None:
            return (1, 0.0, "") if not reverse else (0, 0.0, "")
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            return (0, float(val), "")
        return (0, 0.0, str(val).lower())

    filtered.sort(key=sort_key, reverse=reverse)

    try:
        page = max(1, int(filters.get("page", 1)))
    except (TypeError, ValueError):
        page = 1
    try:
        per_page = min(100, max(1, int(filters.get("per_page", 25))))
    except (TypeError, ValueError):
        per_page = 25

    total = len(filtered)
    start = (page - 1) * per_page
    end = start + per_page

    return {
        "students": filtered[start:end],
        "pagination": {
            "total": total,
            "page": page,
            "per_page": per_page,
            "total_pages": max(1, (total + per_page - 1) // per_page),
        },
        "filters": {
            "branches": all_branches,
            "cohort_years": all_cohorts,
        },
    }


def get_student_detail(student_id: int) -> Optional[Dict[str, Any]]:
    """Fetch complete profile, academics, skills, links, and prediction history for a student."""
    user = db.session.get(User, student_id)
    if not user or (user.role or "student").lower() != "student":
        return None

    profile = profile_service.get_student_profile(student_id)
    predictions = (
        MLPrediction.query.filter_by(student_id=student_id)
        .order_by(MLPrediction.created_at.desc(), MLPrediction.prediction_id.desc())
        .all()
    )

    return {
        **profile,
        "summary": _student_latest_snapshot(user),
        "predictions": [p.to_dict() for p in predictions],
    }


def create_student(data: Dict[str, Any]) -> Dict[str, Any]:
    """Create a new student account and optionally populate initial academic/skill records."""
    reg_result = auth_service.register_student(data)
    student_id = reg_result["student_id"]

    profile_patch = {}
    for key in ("academics", "platform_links", "links", "skills"):
        if key in data and data[key] is not None:
            profile_patch[key] = data[key]

    if profile_patch:
        profile_service.update_student_profile(student_id, profile_patch)

    return get_student_detail(student_id)


def update_student_info(student_id: int, data: Dict[str, Any]) -> Dict[str, Any]:
    """Update student account metadata (name, email, branch, cohort, active status)."""
    user = db.session.get(User, student_id)
    if not user or (user.role or "student").lower() != "student":
        raise ValueError("Student not found")

    if "full_name" in data:
        name = data["full_name"]
        if not isinstance(name, str) or not name.strip():
            raise ValueError("full_name must be a non-empty string")
        user.full_name = name.strip()

    if "email" in data and data["email"] is not None:
        email = str(data["email"]).strip().lower()
        if not email or "@" not in email:
            raise ValueError("Valid email is required")
        existing = User.query.filter(User.email == email, User.student_id != student_id).first()
        if existing:
            raise ValueError("Email is already in use by another account")
        user.email = email

    if "cohort_year" in data:
        cohort = data["cohort_year"]
        if cohort in (None, ""):
            user.cohort_year = None
        else:
            try:
                cohort_int = int(cohort)
            except (TypeError, ValueError):
                raise ValueError("cohort_year must be an integer")
            if cohort_int < 1900 or cohort_int > 2100:
                raise ValueError("cohort_year must be between 1900 and 2100")
            user.cohort_year = cohort_int

    if "academic_branch" in data:
        branch = data["academic_branch"]
        user.academic_branch = str(branch).strip() if branch else None

    if "is_active" in data and data["is_active"] is not None:
        if not isinstance(data["is_active"], bool):
            raise ValueError("is_active must be a boolean")
        user.is_active = data["is_active"]

    db.session.commit()
    return get_student_detail(student_id)


def delete_student(student_id: int, acting_admin_id: int) -> None:
    """Delete a student account (cascades to academics, links, skills, predictions)."""
    if student_id == acting_admin_id:
        raise ValueError("Cannot delete your own active account")

    user = db.session.get(User, student_id)
    if not user:
        raise ValueError("Student not found")
    if (user.role or "student").lower() == "admin":
        raise ValueError("Cannot delete an administrator account from student management")

    db.session.delete(user)
    db.session.commit()


def list_academics(filters: Dict[str, Any]) -> Dict[str, Any]:
    """List academic records across all students with filtering."""
    query = AcademicHistory.query.join(User, AcademicHistory.student_id == User.student_id).filter(
        User.role == "student"
    )

    if filters.get("student_id"):
        try:
            query = query.filter(AcademicHistory.student_id == int(filters["student_id"]))
        except (TypeError, ValueError):
            pass

    if filters.get("semester"):
        try:
            query = query.filter(AcademicHistory.semester == int(filters["semester"]))
        except (TypeError, ValueError):
            pass

    if filters.get("branch"):
        query = query.filter(User.academic_branch == filters["branch"])

    if (filters.get("has_backlogs") or "").lower() == "true":
        query = query.filter(AcademicHistory.active_backlogs > 0)

    records = query.order_by(AcademicHistory.student_id.asc(), AcademicHistory.semester.asc()).all()
    search = (filters.get("search") or "").strip().lower()

    results = []
    for rec in records:
        student = rec.student
        if search:
            haystack = f"{student.full_name} {student.email} {student.academic_branch or ''}".lower()
            if search not in haystack:
                continue
        row = rec.to_dict()
        row["student_name"] = student.full_name
        row["student_email"] = student.email
        row["academic_branch"] = student.academic_branch
        row["cohort_year"] = student.cohort_year
        results.append(row)

    return {"records": results, "total": len(results)}


def upsert_student_academics(student_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Save or update semester-wise academic records for a specific student."""
    user = db.session.get(User, student_id)
    if not user or (user.role or "student").lower() != "student":
        raise ValueError("Student not found")

    if "academics" in payload and isinstance(payload["academics"], list):
        records = payload["academics"]
    else:
        records = [payload]

    profile_service.update_student_profile(student_id, {"academics": records})
    return get_student_detail(student_id)


def delete_academic_record(student_id: int, record_id: int) -> Dict[str, Any]:
    """Delete a specific semester academic record for a student."""
    rec = AcademicHistory.query.filter_by(student_id=student_id, record_id=record_id).first()
    if not rec:
        raise ValueError("Academic record not found")
    db.session.delete(rec)
    db.session.commit()
    return get_student_detail(student_id)


def update_student_skills_and_platforms(student_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Save technical skills, certifications, and GitHub/LeetCode progress for a student."""
    user = db.session.get(User, student_id)
    if not user or (user.role or "student").lower() != "student":
        raise ValueError("Student not found")

    update_payload: Dict[str, Any] = {}
    if "skills" in payload and isinstance(payload["skills"], dict):
        update_payload["skills"] = payload["skills"]
    else:
        # Allow flat payload containing skill / certification fields
        skill_keys = {
            "dsa_score",
            "python_prof",
            "cpp_prof",
            "aiml_knowledge",
            "communication_score",
            "total_commits",
            "github_repos",
            "problems_solved",
            "leetcode_easy",
            "leetcode_medium",
            "leetcode_hard",
            "contest_rating",
            "project_count",
            "internship_exp",
            "technical_skills",
            "certifications",
            "certifications_count",
        }
        flat_skills = {k: payload[k] for k in skill_keys if k in payload}
        if flat_skills:
            update_payload["skills"] = flat_skills

    if "platform_links" in payload or "links" in payload:
        update_payload["platform_links"] = payload.get("platform_links") or payload.get("links")
    else:
        link_keys = {"github_username", "github_handle", "leetcode_username", "linkedin_url"}
        flat_links = {k: payload[k] for k in link_keys if k in payload}
        if flat_links:
            update_payload["platform_links"] = flat_links

    if not update_payload:
        raise ValueError("No valid skill or platform fields provided")

    profile_service.update_student_profile(student_id, update_payload)
    return get_student_detail(student_id)


def list_predictions(filters: Dict[str, Any]) -> Dict[str, Any]:
    """List all career prediction records with search and filtering."""
    query = MLPrediction.query.join(User, MLPrediction.student_id == User.student_id).filter(
        User.role == "student"
    )

    if filters.get("student_id"):
        try:
            query = query.filter(MLPrediction.student_id == int(filters["student_id"]))
        except (TypeError, ValueError):
            pass

    if filters.get("readiness_tier"):
        query = query.filter(MLPrediction.readiness_tier == filters["readiness_tier"])

    rows = query.order_by(MLPrediction.created_at.desc(), MLPrediction.prediction_id.desc()).all()
    search = (filters.get("search") or "").strip().lower()
    target_career = (filters.get("target_career") or "").strip().lower()

    results = []
    for pred in rows:
        student = pred.student
        d = pred.to_dict()
        d["student_name"] = student.full_name if student else "Unknown"
        d["student_email"] = student.email if student else ""
        d["academic_branch"] = student.academic_branch if student else ""

        if search:
            roles_str = " ".join(m.get("career", "") for m in (d.get("career_matches") or []))
            haystack = f"{d['student_name']} {d['student_email']} {d.get('target_career_path') or ''} {roles_str}".lower()
            if search not in haystack:
                continue

        if target_career:
            roles_str = " ".join(m.get("career", "") for m in (d.get("career_matches") or []))
            if target_career not in f"{d.get('target_career_path') or ''} {roles_str}".lower():
                continue

        results.append(d)

    try:
        page = max(1, int(filters.get("page", 1)))
    except (TypeError, ValueError):
        page = 1
    try:
        per_page = min(100, max(1, int(filters.get("per_page", 25))))
    except (TypeError, ValueError):
        per_page = 25

    total = len(results)
    start = (page - 1) * per_page
    end = start + per_page

    return {
        "predictions": results[start:end],
        "pagination": {
            "total": total,
            "page": page,
            "per_page": per_page,
            "total_pages": max(1, (total + per_page - 1) // per_page),
        },
    }


def run_student_assessment(student_id: int, target_career: Optional[str] = None) -> Dict[str, Any]:
    """
    Execute a unified ML assessment (XGBoost placement readiness + Cosine career
    matching + skill-gap analysis + improvement suggestions + roadmap) for a student
    and persist it as one complete audit record in ml_predictions.
    """
    user = db.session.get(User, student_id)
    if not user or (user.role or "student").lower() != "student":
        raise ValueError("Student not found")

    latest_academic = (
        AcademicHistory.query.filter_by(student_id=student_id)
        .order_by(AcademicHistory.semester.desc())
        .first()
    )
    skill_vector = SkillVector.query.filter_by(student_id=student_id).first()

    if not latest_academic:
        raise ValueError("Student has no academic records yet. Add at least one semester record first.")
    if not skill_vector:
        raise ValueError("Student has no skill vector record yet.")

    academic_data = {
        "cgpa": latest_academic.cgpa,
        "attendance_pct": latest_academic.attendance_pct,
        "active_backlogs": latest_academic.active_backlogs,
    }
    skill_data = {
        "dsa_score": skill_vector.dsa_score,
        "python_prof": skill_vector.python_prof,
        "cpp_prof": skill_vector.cpp_prof,
        "aiml_knowledge": skill_vector.aiml_knowledge,
        "total_commits": skill_vector.total_commits,
        "problems_solved": skill_vector.problems_solved,
        "contest_rating": skill_vector.contest_rating,
        "project_count": skill_vector.project_count,
        "communication_score": skill_vector.communication_score,
        "internship_exp": skill_vector.internship_exp,
    }

    placement_model = get_placement_model()
    recommender = get_career_recommender()
    if placement_model is None or recommender is None:
        raise RuntimeError("ML models are not loaded.")

    features = build_feature_vector(academic_data=academic_data, skill_data=skill_data)
    placement_out = placement_model.predict(features)
    placement_prob = float(placement_out["placement_probability"])
    readiness_tier = get_readiness_tier(placement_prob)
    feature_importance = placement_out.get("feature_importance", {})

    student_vec = skill_vector.to_feature_vector()
    recommendations = recommender.recommend(student_vec, top_k=5)

    chosen_career = (target_career or "").strip()
    if not chosen_career and recommendations:
        chosen_career = recommendations[0]["career"]

    skill_gaps = []
    roadmap = []
    if chosen_career:
        career_vec = recommender.get_career_vector(chosen_career)
        skill_gaps = gap_analyzer.analyze_gaps(student_vector=student_vec, career_vector=career_vec)
        roadmap = roadmap_generator.generate_plan(skill_gaps=skill_gaps, max_phases=5)

    suggestions = _build_improvement_suggestions(academic_data, skill_data)
    for phase in roadmap:
        title = phase.get("title")
        milestone = phase.get("milestone")
        if title and milestone:
            suggestions.append(f"{title}: {milestone}")

    # Deduplicate preserving order
    seen = set()
    unique_suggestions = []
    for s in suggestions:
        if s not in seen:
            seen.add(s)
            unique_suggestions.append(s)

    pred_row = MLPrediction(
        student_id=student_id,
        placement_probability=placement_prob,
        readiness_tier=readiness_tier,
        feature_importance=json.dumps(feature_importance),
        career_matches_json=json.dumps(recommendations),
        target_career_path=chosen_career or None,
        skill_gaps_json=json.dumps(skill_gaps),
        improvement_suggestions_json=json.dumps(unique_suggestions),
        roadmap_json=json.dumps(roadmap),
    )
    db.session.add(pred_row)
    db.session.commit()

    out = pred_row.to_dict()
    out["student_name"] = user.full_name
    out["student_email"] = user.email
    return out


def create_manual_prediction(student_id: int, data: Dict[str, Any]) -> Dict[str, Any]:
    """Save an advisor/admin career prediction record for a student."""
    user = db.session.get(User, student_id)
    if not user or (user.role or "student").lower() != "student":
        raise ValueError("Student not found")

    prob = data.get("placement_probability")
    if prob is not None:
        if isinstance(prob, bool):
            raise ValueError("placement_probability must be a valid number")
        try:
            prob = float(prob)
        except (TypeError, ValueError):
            raise ValueError("placement_probability must be a valid number")
        if prob > 1.0:
            prob = prob / 100.0
        prob = max(0.0, min(1.0, prob))

    tier = data.get("readiness_tier")
    if not tier and prob is not None:
        tier = get_readiness_tier(prob)

    career_matches = data.get("career_matches")
    skill_gaps = data.get("skill_gaps")
    suggestions = data.get("improvement_suggestions")
    target_career = (data.get("target_career_path") or "").strip() or None

    row = MLPrediction(
        student_id=student_id,
        placement_probability=prob,
        readiness_tier=tier,
        target_career_path=target_career,
        career_matches_json=json.dumps(career_matches) if career_matches is not None else None,
        skill_gaps_json=json.dumps(skill_gaps) if skill_gaps is not None else None,
        improvement_suggestions_json=json.dumps(suggestions) if suggestions is not None else None,
    )
    db.session.add(row)
    db.session.commit()

    out = row.to_dict()
    out["student_name"] = user.full_name
    out["student_email"] = user.email
    return out


def delete_prediction(prediction_id: int) -> None:
    """Delete a prediction record by primary key."""
    pred = db.session.get(MLPrediction, prediction_id)
    if not pred:
        raise ValueError("Prediction record not found")
    db.session.delete(pred)
    db.session.commit()


def get_analytics_data(filters: Dict[str, Any]) -> Dict[str, Any]:
    """Compute cohort-wide student analytics directly from the database."""
    branch_filter = (filters.get("branch") or "").strip()
    cohort_filter = filters.get("cohort_year")

    students_q = User.query.filter_by(role="student")
    if branch_filter:
        students_q = students_q.filter(User.academic_branch == branch_filter)
    if cohort_filter not in (None, ""):
        try:
            students_q = students_q.filter(User.cohort_year == int(cohort_filter))
        except (TypeError, ValueError):
            pass

    students = students_q.all()
    student_ids = {s.student_id for s in students}
    snapshots = [_student_latest_snapshot(s) for s in students]

    # 1. CGPA Performance across Semesters 1..8
    sem_stats = defaultdict(list)
    if student_ids:
        acad_rows = AcademicHistory.query.filter(AcademicHistory.student_id.in_(student_ids)).all()
        for row in acad_rows:
            if row.cgpa is not None:
                sem_stats[row.semester].append(float(row.cgpa))

    cgpa_by_semester = []
    for sem in sorted(sem_stats.keys()):
        vals = sem_stats[sem]
        cgpa_by_semester.append({
            "semester": f"Sem {sem}",
            "semester_num": sem,
            "avg_cgpa": round(sum(vals) / len(vals), 2),
            "min_cgpa": round(min(vals), 2),
            "max_cgpa": round(max(vals), 2),
            "count": len(vals),
        })

    # 2. Academic Performance Comparisons by Branch
    branch_groups = defaultdict(lambda: {"cgpas": [], "attendance": [], "backlogs": [], "readiness": [], "count": 0})
    for snap in snapshots:
        b = snap["academic_branch"] or "Unassigned"
        branch_groups[b]["count"] += 1
        if snap["latest_cgpa"] is not None:
            branch_groups[b]["cgpas"].append(snap["latest_cgpa"])
        if snap["attendance_pct"] is not None:
            branch_groups[b]["attendance"].append(snap["attendance_pct"])
        branch_groups[b]["backlogs"].append(snap["active_backlogs"])
        if snap["placement_probability"] is not None:
            branch_groups[b]["readiness"].append(snap["placement_probability"])

    branch_comparison = []
    for branch_name, g in sorted(branch_groups.items()):
        branch_comparison.append({
            "branch": branch_name,
            "students": g["count"],
            "avg_cgpa": round(sum(g["cgpas"]) / len(g["cgpas"]), 2) if g["cgpas"] else 0.0,
            "avg_attendance": round(sum(g["attendance"]) / len(g["attendance"]), 1) if g["attendance"] else 0.0,
            "total_backlogs": sum(g["backlogs"]),
            "avg_readiness": round(sum(g["readiness"]) / len(g["readiness"]), 1) if g["readiness"] else 0.0,
        })

    # 3. Skills Distribution
    skill_vectors = (
        SkillVector.query.filter(SkillVector.student_id.in_(student_ids)).all()
        if student_ids
        else []
    )
    n_sv = len(skill_vectors)
    avg_skills = {
        "DSA": round(sum(sv.dsa_score or 0 for sv in skill_vectors) / n_sv, 1) if n_sv else 0.0,
        "Python": round(sum(sv.python_prof or 0 for sv in skill_vectors) / n_sv, 1) if n_sv else 0.0,
        "C++": round(sum(sv.cpp_prof or 0 for sv in skill_vectors) / n_sv, 1) if n_sv else 0.0,
        "AI / ML": round(sum(sv.aiml_knowledge or 0 for sv in skill_vectors) / n_sv, 1) if n_sv else 0.0,
        "Communication": round(sum(sv.communication_score or 0 for sv in skill_vectors) / n_sv, 1) if n_sv else 0.0,
    }

    tech_tag_counts = Counter()
    for sv in skill_vectors:
        for tag in sv.technical_skills:
            tech_tag_counts[tag] += 1

    coding_averages = {
        "avg_commits": round(sum(sv.total_commits or 0 for sv in skill_vectors) / n_sv, 1) if n_sv else 0.0,
        "avg_problems_solved": round(sum(sv.problems_solved or 0 for sv in skill_vectors) / n_sv, 1) if n_sv else 0.0,
        "avg_contest_rating": round(sum(sv.contest_rating or 0 for sv in skill_vectors) / n_sv, 1) if n_sv else 0.0,
        "avg_projects": round(sum(sv.project_count or 0 for sv in skill_vectors) / n_sv, 1) if n_sv else 0.0,
        "total_certifications": sum((sv.certifications_count or len(sv.certifications)) for sv in skill_vectors),
    }

    # 4. Student Progress & Readiness Analytics
    tier_counts = Counter(s["readiness_tier"] or "Not Assessed" for s in snapshots)
    cgpa_vs_readiness = [
        {
            "student_id": s["student_id"],
            "name": s["full_name"],
            "branch": s["academic_branch"],
            "cgpa": s["latest_cgpa"] or 0.0,
            "placement_probability": s["placement_probability"] or 0.0,
            "problems_solved": s["problems_solved"],
            "total_commits": s["total_commits"],
            "readiness_tier": s["readiness_tier"],
        }
        for s in snapshots
    ]

    top_performers = sorted(
        snapshots,
        key=lambda s: ((s["placement_probability"] or 0.0), (s["latest_cgpa"] or 0.0)),
        reverse=True,
    )[:5]

    attention_needed = [
        s for s in snapshots
        if s["active_backlogs"] > 0
        or (s["latest_cgpa"] is not None and s["latest_cgpa"] < 6.5)
        or (s["placement_probability"] is not None and s["placement_probability"] < 50.0)
    ]

    # Top recommended careers frequency
    career_counts = Counter(s["top_career"] for s in snapshots if s["top_career"])

    all_branches = sorted({u.academic_branch or "Unassigned" for u in User.query.filter_by(role="student").all()})
    all_cohorts = sorted({u.cohort_year for u in User.query.filter_by(role="student").all() if u.cohort_year is not None})

    return {
        "cgpa_by_semester": cgpa_by_semester,
        "branch_comparison": branch_comparison,
        "skills_distribution": {
            "average_proficiency": avg_skills,
            "technical_tags": [
                {"skill": k, "count": v}
                for k, v in tech_tag_counts.most_common(12)
            ],
            "coding_averages": coding_averages,
        },
        "progress_analytics": {
            "readiness_tiers": dict(tier_counts),
            "career_demand": [
                {"career": k, "count": v}
                for k, v in career_counts.most_common(8)
            ],
            "student_matrix": cgpa_vs_readiness,
            "top_performers": top_performers,
            "attention_needed": attention_needed,
        },
        "filters": {
            "branches": all_branches,
            "cohort_years": all_cohorts,
        },
    }


def get_admin_settings() -> Dict[str, Any]:
    """Return persisted platform settings and list of admin users (without passwords)."""
    ensure_default_settings()
    settings_rows = PlatformSetting.query.order_by(PlatformSetting.setting_key.asc()).all()
    settings_map = {row.setting_key: row.setting_value for row in settings_rows}
    admins = User.query.filter_by(role="admin").order_by(User.student_id.asc()).all()
    return {
        "settings": settings_map,
        "settings_list": [row.to_dict() for row in settings_rows],
        "admins": [a.to_dict() for a in admins],
    }


def update_admin_settings(data: Dict[str, Any]) -> Dict[str, Any]:
    """Persist platform settings updates to SQLite."""
    ensure_default_settings()
    settings_payload = data.get("settings") if isinstance(data.get("settings"), dict) else data
    if not isinstance(settings_payload, dict) or not settings_payload:
        raise ValueError("Settings object is required")

    for key, val in settings_payload.items():
        if key not in DEFAULT_PLATFORM_SETTINGS:
            raise ValueError(f"Unsupported setting key: {key}")
        if not isinstance(val, (str, int, float, bool)):
            raise ValueError(f"Invalid value type for setting '{key}'")
        clean_key = str(key).strip()[:100]
        clean_val = str(val).strip()
        row = db.session.get(PlatformSetting, clean_key)
        if row:
            row.setting_value = clean_val
        else:
            db.session.add(
                PlatformSetting(
                    setting_key=clean_key,
                    setting_value=clean_val,
                    description="Custom platform configuration",
                )
            )
    db.session.commit()
    return get_admin_settings()
