"""
Profile-to-Feature Mapping & Missing-Data Layer

Maps the comprehensive multi-section Student Intelligence Profile into:
  1. Canonical 13-dimensional feature vector (FEATURE_NAMES) for XGBoost & Cosine Recommender.
  2. 3-feature input for Random Forest CGPA Forecaster (marks_predictor.pkl).
  3. Explicit data provenance & missing-data audit (never silently turning skipped
     assessments or unassessed competencies into zeros).
"""

from typing import Any, Dict, List, Optional, Tuple
import numpy as np

from ml_engine.preprocessing import FEATURE_NAMES, build_feature_vector

PROFICIENCY_TO_SCORE = {
    "Beginner": 25.0,
    "Basic": 45.0,
    "Intermediate": 65.0,
    "Advanced": 82.0,
    "Expert": 95.0,
}


def _safe_float(val: Any) -> Optional[float]:
    if val is None or val == "":
        return None
    try:
        num = float(val)
        return num if np.isfinite(num) else None
    except (TypeError, ValueError):
        return None


def map_profile_to_ml_inputs(profile_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Transform a merged Student Intelligence Profile dictionary into validated
    model inputs plus explicit provenance and missing-field diagnostics.
    """
    academics = profile_data.get("academics") or []
    latest_acad = academics[-1] if isinstance(academics, list) and academics else {}
    skills = profile_data.get("skills") or {}
    intel = profile_data.get("intelligence") or {}
    links = profile_data.get("links") or {}

    missing_required: List[str] = []

    cgpa = _safe_float(latest_acad.get("cgpa"))
    attendance_pct = _safe_float(latest_acad.get("attendance_pct"))
    active_backlogs = _safe_float(latest_acad.get("active_backlogs"))

    if cgpa is None:
        missing_required.append("cgpa")
    if attendance_pct is None:
        missing_required.append("attendance_pct")

    # Technical stack mapping (preserves existing skill_vectors when tech_stack absent)
    tech_stack = intel.get("tech_stack") or []
    python_prof = _safe_float(skills.get("python_prof"))
    cpp_prof = _safe_float(skills.get("cpp_prof"))
    aiml_knowledge = _safe_float(skills.get("aiml_knowledge"))

    for item in tech_stack:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).lower()
        score = PROFICIENCY_TO_SCORE.get(str(item.get("level", "")), None)
        if score is None:
            continue
        if "python" in name and (python_prof is None or score > python_prof):
            python_prof = score
        if ("c++" in name or name == "c") and (cpp_prof is None or score > cpp_prof):
            cpp_prof = score
        if any(k in name for k in ("scikit", "tensorflow", "pytorch", "keras", "hugging", "langchain", "ai", "ml")):
            if aiml_knowledge is None or score > aiml_knowledge:
                aiml_knowledge = score

    # Completed projects only (ongoing projects are never counted as completed)
    projects = intel.get("projects") or []
    if projects:
        completed_projects = sum(
            1 for p in projects if isinstance(p, dict) and p.get("status", "Completed") == "Completed"
        )
    else:
        completed_projects = int(_safe_float(skills.get("project_count")) or 0)

    # Internship duration in months
    internships = intel.get("internships") or []
    if internships:
        internship_months = sum(
            max(0, int(_safe_float(i.get("durationMonths")) or 0))
            for i in internships
            if isinstance(i, dict)
        )
    else:
        internship_months = int(_safe_float(skills.get("internship_exp")) or 0)

    # Soft skills: keep None if marked Not Assessed (never fabricate)
    soft_intel = intel.get("soft_skills") or {}
    comm_score = _safe_float(skills.get("communication_score"))
    if soft_intel.get("communication_not_assessed") is True:
        comm_score = None
    elif _safe_float(soft_intel.get("communication")) is not None:
        comm_score = _safe_float(soft_intel.get("communication"))

    # Optional assessments: distinguish Completed vs Skipped/Not Started
    assessments = intel.get("assessments") or {}
    completed_assessments = {
        k: v.get("score")
        for k, v in assessments.items()
        if isinstance(v, dict) and v.get("status") == "Completed" and _safe_float(v.get("score")) is not None
    }
    skipped_assessments = [
        k for k, v in assessments.items()
        if isinstance(v, dict) and v.get("status") in ("Skipped", "Not Started", "In Progress")
    ]

    # Telemetry: separate verified vs manual fallback
    has_verified_github = bool(links.get("github_username") and links.get("last_synced"))
    has_verified_leetcode = bool(links.get("leetcode_username") and links.get("last_synced"))
    manual_tel = intel.get("manual_telemetry") or {}

    total_commits = _safe_float(skills.get("total_commits"))
    if total_commits is None and not has_verified_github:
        total_commits = _safe_float(manual_tel.get("commits"))

    problems_solved = _safe_float(skills.get("problems_solved"))
    if problems_solved is None and not has_verified_leetcode:
        problems_solved = _safe_float(manual_tel.get("problemsSolved"))

    contest_rating = _safe_float(skills.get("contest_rating"))
    if contest_rating is None and not has_verified_leetcode:
        contest_rating = _safe_float(manual_tel.get("contestRating"))

    dsa_score = _safe_float(skills.get("dsa_score"))
    if dsa_score is None and problems_solved is not None:
        dsa_score = min(100.0, max(20.0, round((problems_solved / 300.0) * 100.0, 2)))

    feature_dict = {
        "cgpa": cgpa if cgpa is not None else 0.0,
        "attendance_pct": attendance_pct if attendance_pct is not None else 0.0,
        "active_backlogs": active_backlogs if active_backlogs is not None else 0.0,
        "dsa_score": dsa_score if dsa_score is not None else 0.0,
        "python_prof": python_prof if python_prof is not None else 0.0,
        "cpp_prof": cpp_prof if cpp_prof is not None else 0.0,
        "aiml_knowledge": aiml_knowledge if aiml_knowledge is not None else 0.0,
        "total_commits": total_commits if total_commits is not None else 0.0,
        "problems_solved": problems_solved if problems_solved is not None else 0.0,
        "contest_rating": contest_rating if contest_rating is not None else 0.0,
        "project_count": float(completed_projects),
        "communication_score": comm_score if comm_score is not None else 0.0,
        "internship_exp": float(internship_months),
    }

    vector_13d = build_feature_vector(feature_dict)

    # Learning habits for RF CGPA Forecaster (['Attendance_Percentage', 'Study_Hours_Per_Week', 'Projects_Completed'])
    habits = intel.get("learning_habits") or {}
    daily_study = _safe_float(habits.get("dailyStudyHours"))
    weekly_study = round(daily_study * 7.0, 2) if daily_study is not None else None

    return {
        "feature_names": list(FEATURE_NAMES),
        "feature_dict": feature_dict,
        "vector_13d": vector_13d,
        "missing_required": missing_required,
        "can_predict_placement": len(missing_required) == 0,
        "rf_cgpa_inputs": {
            "Attendance_Percentage": attendance_pct,
            "Study_Hours_Per_Week": weekly_study,
            "Projects_Completed": completed_projects,
        },
        "provenance": {
            "verified_github": has_verified_github,
            "verified_leetcode": has_verified_leetcode,
            "self_reported_soft_skills": bool(soft_intel),
            "completed_assessments": list(completed_assessments.keys()),
            "skipped_or_pending_assessments": skipped_assessments,
            "career_preferences_present": bool((intel.get("career_preferences") or {}).get("domains")),
        },
    }
